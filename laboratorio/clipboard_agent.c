/* Opt-in monitor. The private parent reads JSON lines for text and a
 * length-prefixed binary payload for images. Nothing reaches a log, a
 * filename or a command line. Ignore the selection present at startup,
 * every primary selection and all items marked sensitive. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <locale.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
#include <wchar.h>
#include <wayland-client.h>
#include "ext-data-control-v1-client-protocol.h"

enum { TEXT_LIMIT = 64 * 1024, IMAGE_LIMIT = 16 * 1024 * 1024, TIMEOUT = 2500 };
struct offer { char mime[80]; int rank; bool sensitive; };
static struct wl_seat *seat;
static struct ext_data_control_manager_v1 *manager;
static bool ready, finished, images;
static const char *image_type;
static int input = -1;
static unsigned char payload[IMAGE_LIMIT + 1];
static size_t used;
static long long deadline;

static long long now_ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (long long)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

static void reset(void) {
    if (input >= 0) close(input);
    input = -1;
    explicit_bzero(payload, used);
    image_type = NULL;
    used = 0;
}

static bool valid_text(void) {
    mbstate_t state = {0};
    for (size_t i = 0; i < used;) {
        wchar_t wc;
        size_t length = mbrtowc(&wc, (const char *)payload + i, used - i, &state);
        if (!length || length > used - i || wc < 0 || wc > 0x10ffff ||
            (wc >= 0xd800 && wc <= 0xdfff)) return false;
        i += length;
    }
    return used > 0;
}

static void emit_text(void) {
    if (!valid_text()) return;
    fputs("{\"event\":\"text\",\"text\":\"", stdout);
    for (size_t i = 0; i < used; ++i) {
        unsigned char c = payload[i];
        if (c < 32) printf("\\u%04x", (unsigned int)c);
        else {
            if (c == '"' || c == '\\') putchar('\\');
            putchar(c);
        }
    }
    puts("\"}");
    if (fflush(stdout) != 0) finished = true;
}

static void emit_image(void) {
    if (!used) return;
    if (printf("{\"event\":\"image\",\"mime\":\"%s\",\"size\":%zu}\n", image_type, used) < 0 ||
        fwrite(payload, 1, used, stdout) != used || fflush(stdout) != 0) finished = true;
}

static void receive(void) {
    size_t limit = image_type ? IMAGE_LIMIT : TEXT_LIMIT;
    while (input >= 0) {
        ssize_t n = read(input, payload + used, limit + 1 - used);
        if (n > 0) {
            used += (size_t)n;
            if (used > limit) {
                if (image_type) {
                    puts("{\"event\":\"too-large\"}");
                    if (fflush(stdout) != 0) finished = true;
                }
                reset(); /* never keep a truncated selection */
            }
        } else if (n < 0 && errno == EINTR) continue;
        else if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) break;
        else {
            if (n == 0 && image_type) emit_image();
            else if (n == 0) emit_text();
            reset();
        }
    }
}

static void mime(void *data, struct ext_data_control_offer_v1 *object, const char *type) {
    (void)object;
    struct offer *info = data;
    if (strcasestr(type, "password") || strcasestr(type, "secret") ||
        strcasestr(type, "keepass") || strcasestr(type, "sensitive") ||
        strcasestr(type, "excludeclipboard") || strcasestr(type, "onlyreplaceempty") ||
        strcasestr(type, "concealed") || strcasestr(type, "private-mode"))
        info->sensitive = true;
    int rank = 0;
    if (images && !strcasecmp(type, "image/png")) rank = 6;
    else if (images && !strcasecmp(type, "image/jpeg")) rank = 5;
    else if (images && !strcasecmp(type, "image/webp")) rank = 4;
    else if (!strcasecmp(type, "text/plain;charset=utf-8") ||
        !strcasecmp(type, "text/plain; charset=utf-8")) rank = 3;
    else if (!strcasecmp(type, "UTF8_STRING")) rank = 2;
    else if (!strcasecmp(type, "text/plain")) rank = 1;
    if (rank > info->rank) {
        info->rank = rank;
        snprintf(info->mime, sizeof(info->mime), "%s", type);
    }
}

static const struct ext_data_control_offer_v1_listener formats = { .offer = mime };
static void offer(void *data, struct ext_data_control_device_v1 *device,
                  struct ext_data_control_offer_v1 *object) {
    (void)data; (void)device;
    struct offer *info = calloc(1, sizeof(*info));
    if (!info) { finished = true; return; }
    ext_data_control_offer_v1_add_listener(object, &formats, info);
}
static void discard(void *data, struct ext_data_control_device_v1 *device,
                    struct ext_data_control_offer_v1 *object) {
    (void)data; (void)device;
    if (!object) return;
    free(ext_data_control_offer_v1_get_user_data(object));
    ext_data_control_offer_v1_destroy(object);
}
static void select_item(void *data, struct ext_data_control_device_v1 *device,
                        struct ext_data_control_offer_v1 *object) {
    reset();
    if (!object) return;
    struct offer *info = ext_data_control_offer_v1_get_user_data(object);
    int pipefd[2];
    if (ready && info && info->rank && !info->sensitive && !pipe2(pipefd, O_CLOEXEC)) {
        if (!fcntl(pipefd[0], F_SETFL, O_NONBLOCK)) {
            input = pipefd[0];
            if (info->rank > 3) image_type = info->rank == 6 ? "image/png" :
                                               info->rank == 5 ? "image/jpeg" : "image/webp";
            deadline = now_ms() + TIMEOUT;
            ext_data_control_offer_v1_receive(object, info->mime, pipefd[1]);
        } else close(pipefd[0]);
        close(pipefd[1]);
    }
    discard(data, device, object);
}
static void stopped(void *data, struct ext_data_control_device_v1 *device) {
    (void)data; (void)device;
    finished = true;
}
static const struct ext_data_control_device_v1_listener selections = {
    .data_offer = offer, .selection = select_item, .finished = stopped, .primary_selection = discard,
};
/* The holder can outlive the shell while updating. Its separate connection
 * subscribes only to hyprland-lock-notify-v1, never to data control. */
static bool watch_lock, locked;
static struct wl_proxy *notify;
static const struct wl_message events[] = {{"locked", "", NULL}, {"unlocked", "", NULL}};
static const struct wl_interface notification = {
    "hyprland_lock_notification_v1", 1, 0, NULL, 2, events
};
static const struct wl_interface *notification_args[] = {&notification};
static const struct wl_message requests[] = {
    {"destroy", "", NULL}, {"get_lock_notification", "n", notification_args}
};
static const struct wl_interface notifier = {
    "hyprland_lock_notifier_v1", 1, 2, requests, 0, NULL
};
static int lock_event(const void *impl, void *object, uint32_t opcode,
                      const struct wl_message *message, union wl_argument *args) {
    (void)impl; (void)object; (void)message; (void)args;
    locked = opcode == 0;
    if (ready && write(STDOUT_FILENO, locked ? "L" : "U", 1) != 1) finished = true;
    return 0;
}
static void global(void *data, struct wl_registry *registry, uint32_t name,
                   const char *interface, uint32_t version) {
    (void)data; (void)version;
    if (watch_lock) {
        if (!notify && !strcmp(interface, notifier.name)) {
            struct wl_proxy *source = wl_registry_bind(registry, name, &notifier, 1);
            notify = wl_proxy_marshal_flags(source, 1, &notification, 1, 0, NULL);
            wl_proxy_add_dispatcher(notify, lock_event, NULL, NULL);
            wl_proxy_marshal_flags(source, 0, NULL, 1, WL_MARSHAL_FLAG_DESTROY);
        }
        return;
    }
    if (!seat && !strcmp(interface, wl_seat_interface.name))
        seat = wl_registry_bind(registry, name, &wl_seat_interface, 1);
    if (!manager && !strcmp(interface, ext_data_control_manager_v1_interface.name))
        manager = wl_registry_bind(registry, name, &ext_data_control_manager_v1_interface, 1);
}
static void remove_global(void *data, struct wl_registry *registry, uint32_t name) {
    (void)data; (void)registry; (void)name;
}
static const struct wl_registry_listener registry_events = { global, remove_global };

static pid_t peer;
static bool matches(const char *name, const char *value) {
    const char *actual = getenv(name);
    return actual && !strcmp(actual, value);
}

static bool permitted(void) {
    const char *session = getenv("JAY_SHELL_SESSION"), *file = getenv("ANANTA_CLIPBOARD_HELPER");
    char path[PATH_MAX], exe[PATH_MAX];
    if (getenv("WAYLAND_SOCKET") || !file || file[0] != '/' ||
        !realpath(file, path) || !realpath("/proc/self/exe", exe) || strcmp(path, exe)) return false;
    if (session && !strcmp(session, "1"))
        return !getenv("ANANTA_SESSION_BACKEND") || matches("ANANTA_SESSION_BACKEND", "jay");
    if (session || getenv("MAFU_NESTED") || !matches("ANANTA_DESKTOP","1") ||
        !matches("ANANTA_SESSION_ROLE","attached") || !matches("ANANTA_SESSION_BACKEND","hyprland")) return false;
    const char *owner = getenv("ANANTA_SESSION_PID");
    if (!owner || !*owner || strspn(owner,"0123456789") != strlen(owner)) return false;
    long pid = strtol(owner,NULL,10);
    if (pid <= 1 || pid > INT_MAX) return false;
    peer = (pid_t)pid;
    return true;
}

int main(int argc, char **argv) {
    images = argc == 2 && !strcmp(argv[1], "--images");
    watch_lock = argc == 2 && !strcmp(argv[1], "--watch-lock") && matches("ANANTA_SESSION_BACKEND", "hyprland");
    if (argc != 1 && !images && !watch_lock) return 2;
    if (!permitted() || !setlocale(LC_CTYPE, "C.UTF-8")) return 2;
    if (prctl(PR_SET_PDEATHSIG, SIGTERM) || getppid() == 1) return 2;
    struct wl_display *display = wl_display_connect(NULL);
    if (!display) return 1;
    if (peer) {
        struct ucred cred;
        socklen_t size = sizeof(cred);
        if (getsockopt(wl_display_get_fd(display), SOL_SOCKET, SO_PEERCRED, &cred, &size) ||
            size != sizeof(cred) || cred.pid != peer || cred.uid != getuid()) return 1;
    }
    struct wl_registry *registry = wl_display_get_registry(display);
    wl_registry_add_listener(registry, &registry_events, NULL);
    if (wl_display_roundtrip(display) < 0) return 1;
    if (watch_lock) {
        if (!notify) return write(STDOUT_FILENO, "N", 1) == 1 ? 0 : 1;
        if (wl_display_roundtrip(display) < 0) return 1;
        ready = true;
        if (write(STDOUT_FILENO, locked ? "L" : "U", 1) != 1) return 1;
        while (!finished && wl_display_dispatch(display) >= 0) {}
        return 0;
    }
    if (!seat || !manager) return 1;
    /* Jay resolves /proc/<pid>/exe at connect time to grant the exact
     * tag+binary rule. Restrict dumps after identity verification and
     * before creating a device or receiving any contents. */
    prctl(PR_SET_DUMPABLE, 0);
    struct ext_data_control_device_v1 *device =
        ext_data_control_manager_v1_get_data_device(manager, seat);
    ext_data_control_device_v1_add_listener(device, &selections, NULL);
    if (wl_display_roundtrip(display) < 0 || finished) return 1;
    ready = true;
    puts("{\"event\":\"ready\"}");
    fflush(stdout);
    while (!finished) {
        if (wl_display_dispatch_pending(display) < 0 || finished) break;
        struct pollfd fds[] = { { wl_display_get_fd(display), POLLIN, 0 }, { input, POLLIN, 0 } };
        if (wl_display_flush(display) < 0) {
            if (errno != EAGAIN) break;
            fds[0].events |= POLLOUT;
        }
        int timeout = -1;
        if (input >= 0 && (timeout = (int)(deadline - now_ms())) <= 0) { reset(); continue; }
        int events = poll(fds, 2, timeout);
        if (events < 0 && errno == EINTR) continue;
        if (events < 0 || (fds[0].revents & (POLLERR | POLLHUP | POLLNVAL))) break;
        if (input >= 0 && fds[1].revents) receive();
        if ((fds[0].revents & POLLIN) && wl_display_dispatch(display) < 0) break;
    }
    reset();
    ext_data_control_device_v1_destroy(device);
    ext_data_control_manager_v1_destroy(manager);
    wl_seat_destroy(seat);
    wl_registry_destroy(registry);
    wl_display_disconnect(display);
    return 1;
}
