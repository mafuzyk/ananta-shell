/* ananta-idle: opt-in Wayland idle monitor using ext_idle_notifier_v1.
 *
 * Contract:
 *   - No arguments. Refuses uid 0, WAYLAND_SOCKET/MAFU_NESTED presence, and
 *     any helper path whose realpath differs from /proc/self/exe.
 *   - Runs only for Jay (JAY_SHELL_SESSION=1, backend absent or "jay") or an
 *     attached Hyprland session (ANANTA_SESSION_BACKEND=hyprland,
 *     ANANTA_SESSION_ROLE=attached, ANANTA_DESKTOP=1, no JAY_SHELL_SESSION).
 *   - Binds only wl_seat (version 1) and ext_idle_notifier_v1 (version 1),
 *     requiring exactly one seat. Notifications always use the standard
 *     get_idle_notification request, which honours idle inhibitors.
 *   - Reads stdin lines: "watch DIM LOCK SLEEP OFF" (each 0 to disable, or
 *     5..86400 seconds) and "quit". Each watch replaces and discards the
 *     previous notifications and emits {"event":"ready","revision":N}.
 *   - Emits only ready, idle, resume and failed JSON lines; never inspects
 *     input devices, user data, captures, or performs actions.
 *   - EOF, quit and SIGTERM/SIGINT/SIGHUP finish quietly. Failures emit
 *     {"event":"failed","reason":"input|unsupported|ambiguous|disconnected|protocol"}
 *     and exit 1. Handshake is bounded to 3 seconds.
 *
 * Optional output power (compiled with -DANANTA_IDLE_POWER and only when the
 * environment contains ANANTA_IDLE_DPMS=1):
 *   - Binds wl_output globals and zwlr_output_power_manager_v1 before the
 *     watch protocol starts. Nothing is bound, and no extra line is emitted,
 *     unless both the build flag and the environment opt in.
 *   - Only an idle of the OFF kind whose watch value is non-zero drives
 *     outputs, always through the inhibitor aware notification. Outputs that
 *     were reported ON and that this helper switched off are marked; those
 *     and only those are switched ON again on the OFF resume, on every watch
 *     replacement, on quit, EOF, SIGTERM/SIGINT/SIGHUP and on failures.
 *   - Outputs removed by the compositor are forgotten. A power object failure
 *     clears its mark and is reported. This never fails the idle watch.
 *   - Extra lines {"event":"power","state":"off|on|unsupported|failed",
 *     "revision":N} report the action; unsupported is reported at most once
 *     per revision.
 */
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif

#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include <wayland-client.h>
#include "ext-idle-notify-v1-client-protocol.h"
#ifdef ANANTA_IDLE_POWER
#include "wlr-output-power-management-unstable-v1-client-protocol.h"
#endif

enum {
    HANDSHAKE_TIMEOUT_MS = 3000,
    STDOUT_TIMEOUT_MS = 500,
    CLEANUP_FLUSH_MS = 100,
    MAX_GLOBALS = 32,
    MAX_LINE = 96,
    KIND_COUNT = 4,
    MIN_SECONDS = 5,
    MAX_SECONDS = 86400
};

static const char *const KIND_NAMES[KIND_COUNT] = { "dim", "lock", "sleep", "off" };

static volatile sig_atomic_t g_stop;

static void on_stop_signal(int sig)
{
    (void)sig;
    g_stop = 1;
}

static uint64_t now_ms(void)
{
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) {
        return 0;
    }
    return (uint64_t)ts.tv_sec * 1000u + (uint64_t)ts.tv_nsec / 1000000u;
}

struct app;

struct notif {
    struct app *app;
    struct ext_idle_notification_v1 *proxy;
    unsigned kind;
    unsigned revision;
    bool active;
    bool idle;
    struct notif *next;
};

struct global_ref {
    uint32_t name;
    uint32_t version;
};

#ifdef ANANTA_IDLE_POWER
struct output_global_ref {
    uint32_t name;
    uint32_t version;
};

/* One compositor output; power is only present while the manager is usable. */
struct output {
    struct app *app;
    uint32_t name;
    struct wl_output *wl;
    struct zwlr_output_power_v1 *power;
    bool ready;
    bool mode_on;
    bool we_off;
    struct output *next;
};
#endif

struct app {
    struct wl_display *display;
    struct wl_registry *registry;
    struct ext_idle_notifier_v1 *manager;
    struct wl_seat *seat;
    struct wl_callback *sync_cb;
    bool globals_done;
    bool handshake_done;
    bool need_flush;
    uint64_t deadline_ms;

    struct global_ref seats[MAX_GLOBALS];
    size_t seat_count;
    bool seat_overflow;
    struct global_ref managers[MAX_GLOBALS];
    size_t manager_count;
    bool manager_overflow;

#ifdef ANANTA_IDLE_POWER
    struct output_global_ref output_globals[MAX_GLOBALS];
    size_t output_global_count;
    bool output_overflow;
    size_t power_manager_count;
    uint32_t power_manager_name;
    bool power_manager_overflow;
    struct zwlr_output_power_manager_v1 *power_manager;
    struct output *outputs;
    bool power_enabled;
    unsigned power_unsupported_revision;
#endif

    uint32_t seat_name;
    uint32_t manager_name;
    unsigned revision;
    struct notif *active[KIND_COUNT];
    struct notif *notifs;

    char line[MAX_LINE];
    size_t line_len;
    bool want_quit;
    bool finished;
    int exit_code;
    const char *failure;
};

static void fail_app(struct app *a, const char *reason)
{
    if (a->finished || a->failure != NULL) {
        return;
    }
    a->failure = reason;
    a->exit_code = 1;
    a->finished = true;
}

static bool write_json_line(const char *data, size_t len)
{
    size_t off = 0;
    uint64_t deadline = now_ms() + STDOUT_TIMEOUT_MS;
    while (off < len) {
        uint64_t now = now_ms();
        if (now >= deadline) {
            return false;
        }
        int wait_ms = (int)(deadline - now);
        struct pollfd pfd = { .fd = STDOUT_FILENO, .events = POLLOUT, .revents = 0 };
        int r = poll(&pfd, 1, wait_ms);
        if (r < 0) {
            if (errno == EINTR) {
                if (g_stop) {
                    return false;
                }
                continue;
            }
            return false;
        }
        if (r == 0 || (pfd.revents & (POLLERR | POLLHUP | POLLNVAL))) {
            return false;
        }
        ssize_t n = write(STDOUT_FILENO, data + off, len - off);
        if (n > 0) {
            off += (size_t)n;
            continue;
        }
        if (n < 0 && errno == EINTR) {
            continue;
        }
        if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) {
            continue;
        }
        return false;
    }
    return true;
}

static void output_or_stop(struct app *a, const char *line, size_t len)
{
    if (a->finished) {
        return;
    }
    if (!write_json_line(line, len)) {
        /* The reader went away; stop without emitting a synthetic failure. */
        a->finished = true;
        a->exit_code = 0;
        a->failure = NULL;
    }
}

static void emit_ready(struct app *a, unsigned revision)
{
    char buf[64];
    int n = snprintf(buf, sizeof buf, "{\"event\":\"ready\",\"revision\":%u}\n", revision);
    if (n > 0 && (size_t)n < sizeof buf) {
        output_or_stop(a, buf, (size_t)n);
    }
}

static void emit_state(struct app *a, bool resumed, unsigned kind, unsigned revision)
{
    char buf[128];
    int n = snprintf(buf, sizeof buf, "{\"event\":\"%s\",\"kind\":\"%s\",\"revision\":%u}\n",
                     resumed ? "resume" : "idle", KIND_NAMES[kind], revision);
    if (n > 0 && (size_t)n < sizeof buf) {
        output_or_stop(a, buf, (size_t)n);
    }
}

static void emit_failure(struct app *a)
{
    if (a->failure == NULL) {
        return;
    }
    char buf[96];
    int n = snprintf(buf, sizeof buf, "{\"event\":\"failed\",\"reason\":\"%s\"}\n", a->failure);
    if (n > 0 && (size_t)n < sizeof buf) {
        (void)write_json_line(buf, (size_t)n);
    }
}

#ifdef ANANTA_IDLE_POWER
static void emit_power(struct app *a, const char *state)
{
    char buf[80];
    int n = snprintf(buf, sizeof buf, "{\"event\":\"power\",\"state\":\"%s\",\"revision\":%u}\n",
                     state, a->revision);
    if (n > 0 && (size_t)n < sizeof buf) {
        output_or_stop(a, buf, (size_t)n);
    }
}

static void attach_output(struct app *a, uint32_t name, uint32_t version);
static void detach_output(struct app *a, struct output *o);
static void detach_output_by_name(struct app *a, uint32_t name);
static void power_off(struct app *a);
static void power_restore(struct app *a, bool report);
static void power_watch_started(struct app *a, uint32_t off_seconds);
#endif

/* ---------- opt-in session gate ---------- */

static bool env_equals(const char *name, const char *expected)
{
    const char *value = getenv(name);
    return value != NULL && strcmp(value, expected) == 0;
}

static bool gate_ok(void)
{
    if (getuid() == 0) {
        return false;
    }
    if (getenv("WAYLAND_SOCKET") != NULL || getenv("MAFU_NESTED") != NULL) {
        return false;
    }
    const char *configured = getenv("ANANTA_IDLE_HELPER");
    if (configured == NULL || configured[0] != '/' || configured[1] == '\0') {
        return false;
    }
    char self[PATH_MAX];
    char resolved[PATH_MAX];
    if (realpath("/proc/self/exe", self) == NULL || realpath(configured, resolved) == NULL) {
        return false;
    }
    if (strcmp(self, resolved) != 0) {
        return false;
    }

    const char *jay = getenv("JAY_SHELL_SESSION");
    const char *backend = getenv("ANANTA_SESSION_BACKEND");
    bool jay_ok = jay != NULL && strcmp(jay, "1") == 0 &&
                  (backend == NULL || strcmp(backend, "jay") == 0);
    bool hypr_ok = backend != NULL && strcmp(backend, "hyprland") == 0 &&
                   getenv("JAY_SHELL_SESSION") == NULL &&
                   env_equals("ANANTA_SESSION_ROLE", "attached") &&
                   env_equals("ANANTA_DESKTOP", "1");
    return jay_ok || hypr_ok;
}

/* ---------- Wayland listeners ---------- */

static const char *display_failure(struct app *a)
{
    if (a->display != NULL) {
        const struct wl_interface *interface = NULL;
        uint32_t id = 0;
        (void)wl_display_get_protocol_error(a->display, &interface, &id);
        if (interface != NULL || id != 0) {
            return "protocol";
        }
    }
    return "disconnected";
}

static int flush_display(struct app *a)
{
    if (a->display == NULL) {
        return 0;
    }
    for (;;) {
        if (wl_display_flush(a->display) >= 0) {
            return 0;
        }
        if (errno == EINTR) {
            continue;
        }
        if (errno == EAGAIN || errno == EWOULDBLOCK) {
            return 1;
        }
        return -1;
    }
}

static void sync_done(void *data, struct wl_callback *callback, uint32_t serial)
{
    (void)serial;
    struct app *a = data;
    if (a->sync_cb == callback) {
        a->sync_cb = NULL;
    }
    a->globals_done = true;
    wl_callback_destroy(callback);
}

static const struct wl_callback_listener SYNC_LISTENER = {
    .done = sync_done,
};

static void on_global(void *data, struct wl_registry *registry, uint32_t name,
                      const char *interface, uint32_t version)
{
    (void)registry;
    struct app *a = data;
    if (strcmp(interface, wl_seat_interface.name) == 0) {
        if (a->handshake_done) {
            fail_app(a, "ambiguous");
            return;
        }
        if (a->seat_count < MAX_GLOBALS) {
            a->seats[a->seat_count].name = name;
            a->seats[a->seat_count].version = version;
            a->seat_count++;
        } else {
            a->seat_overflow = true;
        }
    } else if (strcmp(interface, ext_idle_notifier_v1_interface.name) == 0) {
        if (a->handshake_done) {
            fail_app(a, "ambiguous");
            return;
        }
        if (a->manager_count < MAX_GLOBALS) {
            a->managers[a->manager_count].name = name;
            a->managers[a->manager_count].version = version;
            a->manager_count++;
        } else {
            a->manager_overflow = true;
        }
    }
#ifdef ANANTA_IDLE_POWER
    else if (a->power_enabled && strcmp(interface, wl_output_interface.name) == 0) {
        if (a->handshake_done) {
            attach_output(a, name, version);
        } else if (a->output_global_count < MAX_GLOBALS) {
            a->output_globals[a->output_global_count].name = name;
            a->output_globals[a->output_global_count].version = version;
            a->output_global_count++;
        } else {
            a->output_overflow = true;
        }
    } else if (a->power_enabled &&
               strcmp(interface, zwlr_output_power_manager_v1_interface.name) == 0) {
        if (!a->handshake_done) {
            if (a->power_manager_count < MAX_GLOBALS) {
                if (a->power_manager_count == 0) {
                    a->power_manager_name = name;
                }
                a->power_manager_count++;
            } else {
                a->power_manager_overflow = true;
            }
        }
    }
#endif
}

static bool remove_global(struct global_ref *list, size_t *count, uint32_t name)
{
    for (size_t i = 0; i < *count; i++) {
        if (list[i].name == name) {
            list[i] = list[*count - 1];
            (*count)--;
            return true;
        }
    }
    return false;
}

static void on_global_remove(void *data, struct wl_registry *registry, uint32_t name)
{
    (void)registry;
    struct app *a = data;
    bool was_seat = remove_global(a->seats, &a->seat_count, name);
    bool was_manager = remove_global(a->managers, &a->manager_count, name);
    if (a->handshake_done) {
        if (was_seat && name == a->seat_name) {
            fail_app(a, "ambiguous");
        }
        if (was_manager && name == a->manager_name) {
            fail_app(a, "disconnected");
        }
    }
#ifdef ANANTA_IDLE_POWER
    if (a->power_enabled && a->handshake_done) {
        detach_output_by_name(a, name);
    }
#endif
}

static const struct wl_registry_listener REGISTRY_LISTENER = {
    .global = on_global,
    .global_remove = on_global_remove,
};

static void seat_capabilities(void *data, struct wl_seat *seat, uint32_t capabilities)
{
    (void)data;
    (void)seat;
    (void)capabilities;
}

static void seat_name(void *data, struct wl_seat *seat, const char *name)
{
    (void)data;
    (void)seat;
    (void)name;
}

static const struct wl_seat_listener SEAT_LISTENER = {
    .capabilities = seat_capabilities,
    .name = seat_name,
};

#ifdef ANANTA_IDLE_POWER
/* ---------- optional output power ---------- */

static void output_geometry(void *data, struct wl_output *output, int32_t x, int32_t y,
                            int32_t physical_width, int32_t physical_height, int32_t subpixel,
                            const char *make, const char *model, int32_t transform)
{
    (void)data;
    (void)output;
    (void)x;
    (void)y;
    (void)physical_width;
    (void)physical_height;
    (void)subpixel;
    (void)make;
    (void)model;
    (void)transform;
}

static void output_mode(void *data, struct wl_output *output, uint32_t flags, int32_t width,
                        int32_t height, int32_t refresh)
{
    (void)data;
    (void)output;
    (void)flags;
    (void)width;
    (void)height;
    (void)refresh;
}

static const struct wl_output_listener OUTPUT_LISTENER = {
    .geometry = output_geometry,
    .mode = output_mode,
};

static void power_mode(void *data, struct zwlr_output_power_v1 *proxy, uint32_t mode)
{
    (void)proxy;
    struct output *o = data;
    o->ready = true;
    o->mode_on = mode != ZWLR_OUTPUT_POWER_V1_MODE_OFF;
    if (o->mode_on) {
        /* Already on, for whatever reason: nothing left for us to restore. */
        o->we_off = false;
    }
}

static void power_failed(void *data, struct zwlr_output_power_v1 *proxy)
{
    struct output *o = data;
    struct app *a = o->app;
    o->ready = false;
    o->we_off = false;
    o->power = NULL;
    zwlr_output_power_v1_destroy(proxy);
    emit_power(a, "failed");
}

static const struct zwlr_output_power_v1_listener POWER_LISTENER = {
    .mode = power_mode,
    .failed = power_failed,
};

static void attach_output(struct app *a, uint32_t name, uint32_t version)
{
    if (a->power_manager == NULL || version < 1) {
        return;
    }
    struct output *o = calloc(1, sizeof *o);
    if (o == NULL) {
        return;
    }
    o->app = a;
    o->name = name;
    o->wl = wl_registry_bind(a->registry, name, &wl_output_interface, 1);
    if (o->wl == NULL) {
        free(o);
        return;
    }
    (void)wl_output_add_listener(o->wl, &OUTPUT_LISTENER, o);
    o->power = zwlr_output_power_manager_v1_get_output_power(a->power_manager, o->wl);
    if (o->power == NULL) {
        wl_output_destroy(o->wl);
        free(o);
        return;
    }
    (void)zwlr_output_power_v1_add_listener(o->power, &POWER_LISTENER, o);
    o->next = a->outputs;
    a->outputs = o;
}

static void detach_output(struct app *a, struct output *o)
{
    for (struct output **link = &a->outputs; *link != NULL; link = &(*link)->next) {
        if (*link == o) {
            *link = o->next;
            break;
        }
    }
    if (o->power != NULL) {
        zwlr_output_power_v1_destroy(o->power);
        o->power = NULL;
    }
    if (o->wl != NULL) {
        wl_output_destroy(o->wl);
        o->wl = NULL;
    }
    free(o);
}

static void detach_output_by_name(struct app *a, uint32_t name)
{
    struct output *o = a->outputs;
    while (o != NULL) {
        struct output *next = o->next;
        if (o->name == name) {
            detach_output(a, o);
        }
        o = next;
    }
}

static void power_off(struct app *a)
{
    if (!a->power_enabled) {
        return;
    }
    if (a->power_manager == NULL) {
        if (a->power_unsupported_revision != a->revision) {
            a->power_unsupported_revision = a->revision;
            emit_power(a, "unsupported");
        }
        return;
    }
    unsigned switched = 0;
    for (struct output *o = a->outputs; o != NULL; o = o->next) {
        if (o->power == NULL || !o->ready || !o->mode_on || o->we_off) {
            continue;
        }
        zwlr_output_power_v1_set_mode(o->power, ZWLR_OUTPUT_POWER_V1_MODE_OFF);
        o->mode_on = false;
        o->we_off = true;
        switched++;
    }
    if (switched == 0) {
        if (a->outputs == NULL && a->power_unsupported_revision != a->revision) {
            a->power_unsupported_revision = a->revision;
            emit_power(a, "unsupported");
        }
        return;
    }
    int f = flush_display(a);
    if (f < 0) {
        emit_power(a, "failed");
        return;
    }
    a->need_flush = (f == 1);
    emit_power(a, "off");
}

/* Restores only outputs this helper switched off and the compositor kept off. */
static void power_restore(struct app *a, bool report)
{
    if (!a->power_enabled || a->power_manager == NULL) {
        return;
    }
    unsigned restored = 0;
    for (struct output *o = a->outputs; o != NULL; o = o->next) {
        if (o->power == NULL || !o->we_off) {
            continue;
        }
        zwlr_output_power_v1_set_mode(o->power, ZWLR_OUTPUT_POWER_V1_MODE_ON);
        o->we_off = false;
        o->mode_on = true;
        restored++;
    }
    if (restored == 0) {
        return;
    }
    int f = flush_display(a);
    if (f < 0) {
        emit_power(a, "failed");
        return;
    }
    a->need_flush = (f == 1);
    if (report) {
        emit_power(a, "on");
    }
}

static void power_watch_started(struct app *a, uint32_t off_seconds)
{
    if (!a->power_enabled || off_seconds == 0) {
        return;
    }
    bool usable = a->power_manager != NULL && a->outputs != NULL;
    if (!usable && a->power_unsupported_revision != a->revision) {
        a->power_unsupported_revision = a->revision;
        emit_power(a, "unsupported");
    }
}

static void power_cleanup(struct app *a)
{
    bool healthy = wl_display_get_error(a->display) == 0;
    if (healthy && a->power_manager != NULL) {
        for (struct output *o = a->outputs; o != NULL; o = o->next) {
            if (o->power != NULL && o->we_off) {
                zwlr_output_power_v1_set_mode(o->power, ZWLR_OUTPUT_POWER_V1_MODE_ON);
                o->we_off = false;
            }
        }
    }
    while (a->outputs != NULL) {
        detach_output(a, a->outputs);
    }
    if (a->power_manager != NULL) {
        zwlr_output_power_manager_v1_destroy(a->power_manager);
        a->power_manager = NULL;
    }
}
#endif

static void notif_idled(void *data, struct ext_idle_notification_v1 *object)
{
    (void)object;
    struct notif *n = data;
    struct app *a = n->app;
    if (a->finished || !n->active || n->revision != a->revision) {
        return;
    }
    if (n->idle) {
        fail_app(a, "protocol");
        return;
    }
    n->idle = true;
    emit_state(a, false, n->kind, n->revision);
#ifdef ANANTA_IDLE_POWER
    if (n->kind == KIND_COUNT - 1 && !a->finished) {
        power_off(a);
    }
#endif
}

static void notif_resumed(void *data, struct ext_idle_notification_v1 *object)
{
    (void)object;
    struct notif *n = data;
    struct app *a = n->app;
    if (a->finished || !n->active || n->revision != a->revision) {
        return;
    }
    if (!n->idle) {
        fail_app(a, "protocol");
        return;
    }
    n->idle = false;
    emit_state(a, true, n->kind, n->revision);
#ifdef ANANTA_IDLE_POWER
    if (n->kind == KIND_COUNT - 1 && !a->finished) {
        power_restore(a, true);
    }
#endif
}

static const struct ext_idle_notification_v1_listener NOTIF_LISTENER = {
    .idled = notif_idled,
    .resumed = notif_resumed,
};

/* ---------- handshake ---------- */

static bool handshake_loop(struct app *a)
{
    while (!a->finished && !a->globals_done && !g_stop) {
        while (wl_display_prepare_read(a->display) != 0) {
            if (wl_display_dispatch_pending(a->display) < 0) {
                fail_app(a, display_failure(a));
                break;
            }
            if (a->finished || g_stop) {
                break;
            }
        }
        if (a->finished || g_stop) {
            break;
        }
        int f = flush_display(a);
        if (f < 0) {
            wl_display_cancel_read(a->display);
            fail_app(a, display_failure(a));
            break;
        }
        a->need_flush = (f == 1);

        uint64_t now = now_ms();
        if (now >= a->deadline_ms) {
            wl_display_cancel_read(a->display);
            fail_app(a, "disconnected");
            break;
        }
        uint64_t left = a->deadline_ms - now;
        int wait_ms = left > (uint64_t)INT_MAX ? INT_MAX : (int)left;
        struct pollfd pfd = {
            .fd = wl_display_get_fd(a->display),
            .events = (short)(POLLIN | (a->need_flush ? POLLOUT : 0)),
            .revents = 0,
        };
        int r = poll(&pfd, 1, wait_ms);
        if (r < 0) {
            int saved = errno;
            wl_display_cancel_read(a->display);
            if (saved == EINTR) {
                continue;
            }
            fail_app(a, "disconnected");
            break;
        }
        if (r == 0) {
            wl_display_cancel_read(a->display);
            if (now_ms() >= a->deadline_ms) {
                fail_app(a, "disconnected");
                break;
            }
            continue;
        }
        if (pfd.revents & POLLNVAL) {
            wl_display_cancel_read(a->display);
            fail_app(a, "disconnected");
            break;
        }
        if (pfd.revents & (POLLIN | POLLERR | POLLHUP)) {
            if (wl_display_read_events(a->display) < 0) {
                fail_app(a, display_failure(a));
                break;
            }
            if (wl_display_dispatch_pending(a->display) < 0) {
                fail_app(a, display_failure(a));
                break;
            }
        } else {
            wl_display_cancel_read(a->display);
        }
    }
    return a->globals_done && a->failure == NULL && !a->finished && !g_stop;
}

static bool handshake_complete(struct app *a)
{
    size_t seats = a->seat_overflow ? MAX_GLOBALS + 1 : a->seat_count;
    size_t managers = a->manager_overflow ? MAX_GLOBALS + 1 : a->manager_count;
    if (managers == 0) {
        fail_app(a, "unsupported");
        return false;
    }
    if (managers > 1) {
        fail_app(a, "ambiguous");
        return false;
    }
    if (a->managers[0].version < 1) {
        fail_app(a, "unsupported");
        return false;
    }
    if (seats != 1) {
        fail_app(a, "ambiguous");
        return false;
    }
    /* Version 1 deliberately exposes only get_idle_notification (inhibitor aware). */
    a->manager = wl_registry_bind(a->registry, a->managers[0].name,
                                  &ext_idle_notifier_v1_interface, 1);
    if (a->manager == NULL) {
        fail_app(a, display_failure(a));
        return false;
    }
    a->seat = wl_registry_bind(a->registry, a->seats[0].name, &wl_seat_interface, 1);
    if (a->seat == NULL) {
        fail_app(a, display_failure(a));
        return false;
    }
    if (wl_seat_add_listener(a->seat, &SEAT_LISTENER, a) != 0) {
        fail_app(a, "protocol");
        return false;
    }
    a->manager_name = a->managers[0].name;
    a->seat_name = a->seats[0].name;
    a->handshake_done = true;
#ifdef ANANTA_IDLE_POWER
    /* Power is optional: an absent, duplicated or unusable manager never fails
     * the idle watch. It is reported later, when an OFF watch needs it. */
    if (a->power_enabled && !a->power_manager_overflow && a->power_manager_count == 1) {
        a->power_manager = wl_registry_bind(a->registry, a->power_manager_name,
                                           &zwlr_output_power_manager_v1_interface, 1);
        if (a->power_manager != NULL) {
            for (size_t i = 0; i < a->output_global_count; i++) {
                attach_output(a, a->output_globals[i].name, a->output_globals[i].version);
            }
        }
    }
#endif
    return true;
}

/* ---------- line protocol and watch handling ---------- */

static bool parse_seconds(const char **cursor, uint32_t *out, bool last)
{
    const char *p = *cursor;
    if (*p < '0' || *p > '9') {
        return false;
    }
    uint64_t value = 0;
    if (*p == '0') {
        p++;
        if (*p >= '0' && *p <= '9') {
            return false;
        }
    } else {
        while (*p >= '0' && *p <= '9') {
            value = value * 10u + (uint64_t)(*p - '0');
            if (value > MAX_SECONDS) {
                return false;
            }
            p++;
        }
        if (value < MIN_SECONDS) {
            return false;
        }
    }
    if (last) {
        if (*p != '\0') {
            return false;
        }
    } else {
        if (*p != ' ') {
            return false;
        }
        p++;
    }
    *out = (uint32_t)value;
    *cursor = p;
    return true;
}

static void apply_watch(struct app *a, const uint32_t seconds[KIND_COUNT])
{
#ifdef ANANTA_IDLE_POWER
    /* A replaced watch must never leave an output dark: restore first. */
    power_restore(a, true);
#endif
    for (int k = 0; k < KIND_COUNT; k++) {
        struct notif *old = a->active[k];
        if (old == NULL) {
            continue;
        }
        a->active[k] = NULL;
        old->active = false;
        struct ext_idle_notification_v1 *proxy = old->proxy;
        old->proxy = NULL;
        if (proxy != NULL) {
            ext_idle_notification_v1_destroy(proxy);
        }
    }

    a->revision++;
    if (a->revision == 0) {
        a->revision = 1;
    }
    unsigned revision = a->revision;

    for (int k = 0; k < KIND_COUNT; k++) {
        if (seconds[k] == 0) {
            continue;
        }
        struct notif *n = calloc(1, sizeof *n);
        if (n == NULL) {
            fail_app(a, "protocol");
            return;
        }
        n->app = a;
        n->kind = (unsigned)k;
        n->revision = revision;
        n->proxy = ext_idle_notifier_v1_get_idle_notification(a->manager,
                                                              seconds[k] * 1000u, a->seat);
        if (n->proxy == NULL) {
            free(n);
            fail_app(a, display_failure(a));
            return;
        }
        if (ext_idle_notification_v1_add_listener(n->proxy, &NOTIF_LISTENER, n) != 0) {
            ext_idle_notification_v1_destroy(n->proxy);
            free(n);
            fail_app(a, "protocol");
            return;
        }
        n->active = true;
        n->next = a->notifs;
        a->notifs = n;
        a->active[k] = n;
    }

    int f = flush_display(a);
    if (f < 0) {
        fail_app(a, display_failure(a));
        return;
    }
    a->need_flush = (f == 1);
    /* Emitted before any idle/resume of this revision can be dispatched. */
    emit_ready(a, revision);
#ifdef ANANTA_IDLE_POWER
    power_watch_started(a, seconds[KIND_COUNT - 1]);
#endif
}

static void process_line(struct app *a, const char *line)
{
    if (strcmp(line, "quit") == 0) {
        a->want_quit = true;
        return;
    }
    if (strncmp(line, "watch ", 6) != 0) {
        fail_app(a, "input");
        return;
    }
    const char *cursor = line + 6;
    uint32_t seconds[KIND_COUNT];
    for (int k = 0; k < KIND_COUNT; k++) {
        if (!parse_seconds(&cursor, &seconds[k], k == KIND_COUNT - 1)) {
            fail_app(a, "input");
            return;
        }
    }
    apply_watch(a, seconds);
}

static void feed_byte(struct app *a, unsigned char byte)
{
    if (byte == '\0') {
        fail_app(a, "input");
        return;
    }
    if (byte == '\n') {
        a->line[a->line_len] = '\0';
        process_line(a, a->line);
        a->line_len = 0;
        return;
    }
    if (a->line_len + 1 >= sizeof a->line) {
        fail_app(a, "input");
        return;
    }
    a->line[a->line_len++] = (char)byte;
}

static void handle_stdin(struct app *a)
{
    char buf[512];
    for (;;) {
        if (a->finished || a->want_quit) {
            return;
        }
        ssize_t n = read(STDIN_FILENO, buf, sizeof buf);
        if (n > 0) {
            for (ssize_t i = 0; i < n; i++) {
                feed_byte(a, (unsigned char)buf[i]);
                if (a->finished || a->want_quit) {
                    return;
                }
            }
        } else if (n == 0) {
            /* EOF: discard an unterminated trailing line and finish quietly. */
            if (!a->finished) {
                a->finished = true;
                a->exit_code = 0;
            }
            return;
        } else {
            if (errno == EINTR) {
                continue;
            }
            if (errno == EAGAIN || errno == EWOULDBLOCK) {
                return;
            }
            fail_app(a, "input");
            return;
        }
    }
}

/* ---------- event loop & cleanup ---------- */

static void event_loop(struct app *a)
{
    while (!a->finished && !a->want_quit && !g_stop) {
        while (wl_display_prepare_read(a->display) != 0) {
            if (wl_display_dispatch_pending(a->display) < 0) {
                fail_app(a, display_failure(a));
                break;
            }
            if (a->finished || g_stop) {
                break;
            }
        }
        if (a->finished || g_stop) {
            break;
        }
        int f = flush_display(a);
        if (f < 0) {
            wl_display_cancel_read(a->display);
            fail_app(a, display_failure(a));
            break;
        }
        a->need_flush = (f == 1);

        struct pollfd pfds[2] = {
            {
                .fd = wl_display_get_fd(a->display),
                .events = (short)(POLLIN | (a->need_flush ? POLLOUT : 0)),
                .revents = 0,
            },
            { .fd = STDIN_FILENO, .events = POLLIN, .revents = 0 },
        };
        int r = poll(pfds, 2, -1);
        if (r < 0) {
            int saved = errno;
            wl_display_cancel_read(a->display);
            if (saved == EINTR) {
                continue;
            }
            fail_app(a, "disconnected");
            break;
        }
        if (pfds[0].revents & POLLNVAL) {
            wl_display_cancel_read(a->display);
            fail_app(a, "disconnected");
            break;
        }
        if (pfds[1].revents & POLLNVAL) {
            wl_display_cancel_read(a->display);
            fail_app(a, "input");
            break;
        }
        if (pfds[1].revents & (POLLIN | POLLHUP | POLLERR)) {
            /* Apply watch/quit first so stale Wayland events are discarded. */
            wl_display_cancel_read(a->display);
            handle_stdin(a);
            continue;
        }
        if (pfds[0].revents & (POLLIN | POLLERR | POLLHUP)) {
            if (wl_display_read_events(a->display) < 0) {
                fail_app(a, display_failure(a));
                break;
            }
            if (wl_display_dispatch_pending(a->display) < 0) {
                fail_app(a, display_failure(a));
                break;
            }
        } else {
            wl_display_cancel_read(a->display);
        }
    }
    if (a->want_quit && a->failure == NULL) {
        a->finished = true;
        a->exit_code = 0;
    }
}

static void flush_for_cleanup(struct app *a)
{
    uint64_t deadline = now_ms() + CLEANUP_FLUSH_MS;
    for (;;) {
        int f = flush_display(a);
        if (f <= 0) {
            return;
        }
        uint64_t now = now_ms();
        if (now >= deadline) {
            return;
        }
        struct pollfd pfd = {
            .fd = wl_display_get_fd(a->display),
            .events = POLLOUT,
            .revents = 0,
        };
        int r = poll(&pfd, 1, (int)(deadline - now));
        if (r < 0) {
            if (errno == EINTR && !g_stop) {
                continue;
            }
            return;
        }
        if (r == 0 || (pfd.revents & (POLLERR | POLLHUP | POLLNVAL))) {
            return;
        }
    }
}

static void cleanup(struct app *a)
{
    if (a->display != NULL) {
        bool healthy = wl_display_get_error(a->display) == 0;
#ifdef ANANTA_IDLE_POWER
        /* Restore dark outputs before tearing the power objects down. */
        power_cleanup(a);
#endif
        for (struct notif *n = a->notifs; n != NULL; n = n->next) {
            if (n->proxy != NULL) {
                n->active = false;
                struct ext_idle_notification_v1 *proxy = n->proxy;
                n->proxy = NULL;
                ext_idle_notification_v1_destroy(proxy);
            }
        }
        if (a->manager != NULL) {
            ext_idle_notifier_v1_destroy(a->manager);
            a->manager = NULL;
        }
        if (a->seat != NULL) {
            wl_seat_destroy(a->seat);
            a->seat = NULL;
        }
        if (a->sync_cb != NULL) {
            wl_callback_destroy(a->sync_cb);
            a->sync_cb = NULL;
        }
        if (a->registry != NULL) {
            wl_registry_destroy(a->registry);
            a->registry = NULL;
        }
        if (healthy) {
            flush_for_cleanup(a);
        }
        wl_display_disconnect(a->display);
        a->display = NULL;
    }
    while (a->notifs != NULL) {
        struct notif *n = a->notifs;
        a->notifs = n->next;
        free(n);
    }
}

static void install_signals(void)
{
    struct sigaction sa;
    memset(&sa, 0, sizeof sa);
    sa.sa_handler = on_stop_signal;
    sigemptyset(&sa.sa_mask);
    sa.sa_flags = 0;
    (void)sigaction(SIGTERM, &sa, NULL);
    (void)sigaction(SIGINT, &sa, NULL);
    (void)sigaction(SIGHUP, &sa, NULL);
    signal(SIGPIPE, SIG_IGN);
}

int main(int argc, char **argv)
{
    (void)argv;
    install_signals();

    struct app app;
    memset(&app, 0, sizeof app);
    if (argc != 1 || !gate_ok()) {
        fail_app(&app, "input");
        emit_failure(&app);
        return 1;
    }

    int flags = fcntl(STDIN_FILENO, F_GETFL, 0);
    if (flags >= 0) {
        (void)fcntl(STDIN_FILENO, F_SETFL, flags | O_NONBLOCK);
    }

#ifdef ANANTA_IDLE_POWER
    /* Output power stays completely inert unless the caller also opts in. */
    app.power_enabled = env_equals("ANANTA_IDLE_DPMS", "1");
#endif

    app.deadline_ms = now_ms() + HANDSHAKE_TIMEOUT_MS;
    app.display = wl_display_connect(NULL);
    if (app.display == NULL) {
        fail_app(&app, "disconnected");
    } else {
        app.registry = wl_display_get_registry(app.display);
        if (app.registry == NULL) {
            fail_app(&app, display_failure(&app));
        } else {
            wl_registry_add_listener(app.registry, &REGISTRY_LISTENER, &app);
            app.sync_cb = wl_display_sync(app.display);
            if (app.sync_cb == NULL) {
                fail_app(&app, display_failure(&app));
            } else {
                wl_callback_add_listener(app.sync_cb, &SYNC_LISTENER, &app);
            }
        }
        if (app.failure == NULL && !app.finished && handshake_loop(&app)) {
            if (handshake_complete(&app) && !g_stop) {
                event_loop(&app);
            }
        }
    }

    if (g_stop && app.failure == NULL) {
        app.finished = true;
        app.exit_code = 0;
    }
    bool failed = app.failure != NULL;
    if (failed) {
        emit_failure(&app);
    }
    cleanup(&app);
    return failed ? 1 : app.exit_code;
}
