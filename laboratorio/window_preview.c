/* One-shot, opt-in thumbnails of explicitly named Wayland toplevels.
 * No output capture, cursor capture, files, cache, diagnostics or fallback.
 */
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <errno.h>
#include <fcntl.h>
#include <png.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <time.h>
#include <unistd.h>
#include <wayland-client.h>

#include "ext-foreign-toplevel-list-v1.h"
#include "ext-image-capture-source-v1.h"
#include "ext-image-copy-capture-v1.h"

enum {
    MAX_REQUESTS = 8, MAX_WINDOWS = 2048, MAX_LINE = 6144,
    MAX_WIDTH = 292, MAX_HEIGHT = 176, MAX_PNG = 256 * 1024,
    /* Leave 1 MiB of the 36 MiB budget for the thumbnail and encoder. */
    MAX_SHM = 35 * 1024 * 1024,
    WINDOW_MS = 180, CLEANUP_MS = 45, BATCH_MS = 1850
};
enum { FORMAT_XRGB = 1, FORMAT_ARGB = 2 };

struct request {
    unsigned index;
    char line[MAX_LINE + 1];
    const char *app, *title;
    bool ambiguous;
};

struct client;
struct window {
    struct client *client;
    struct ext_foreign_toplevel_handle_v1 *handle;
    uint32_t app_matches, title_matches, matches;
    uint64_t generation;
    bool dirty, closed;
};

struct client {
    struct request requests[MAX_REQUESTS];
    unsigned count, windows_count;
    struct window windows[MAX_WINDOWS];
    struct wl_display *display;
    struct wl_shm *shm;
    struct ext_foreign_toplevel_list_v1 *list;
    struct ext_foreign_toplevel_image_capture_source_manager_v1 *sources;
    struct ext_image_copy_capture_manager_v1 *manager;
    uint32_t shm_name, list_name, sources_name, manager_name;
    bool unavailable;
};

struct capture {
    unsigned pending_formats, formats;
    uint32_t pending_width, pending_height, width, height, transform;
    uint64_t constraints_generation;
    bool stopped, ready, failed, transformed;
};

static bool opted_in(const char *name)
{
    const char *value = getenv(name);
    return value && !strcmp(value, "1");
}

static bool valid_utf8(const char *text)
{
    const unsigned char *p = (const unsigned char *)text;
    while (*p) {
        unsigned c = *p++;
        unsigned min = 0x80, max = 0xbf, n;
        if (c < 0x80) {
            if (c < 0x20 || c == 0x7f)
                return false;
            continue;
        }
        if (c >= 0xc2 && c <= 0xdf) {
            n = 1;
        } else if (c >= 0xe0 && c <= 0xef) {
            n = 2;
            if (c == 0xe0) min = 0xa0;
            if (c == 0xed) max = 0x9f;
        } else if (c >= 0xf0 && c <= 0xf4) {
            n = 3;
            if (c == 0xf0) min = 0x90;
            if (c == 0xf4) max = 0x8f;
        } else {
            return false;
        }
        if (*p < min || *p > max)
            return false;
        ++p;
        while (--n) {
            if (*p < 0x80 || *p > 0xbf)
                return false;
            ++p;
        }
    }
    return true;
}

static bool read_requests(struct client *client)
{
    for (;;) {
        char line[MAX_LINE + 1];
        size_t length = 0;
        int c;
        while ((c = getchar()) != EOF && c != '\n') {
            if (length == MAX_LINE || c == '\0')
                return false;
            line[length++] = (char)c;
        }
        if (ferror(stdin))
            return false;
        if (!length)
            return true;
        if (client->count == MAX_REQUESTS)
            return false;
        line[length] = '\0';
        struct request *r = &client->requests[client->count];
        memcpy(r->line, line, length + 1);
        char *first = strchr(r->line, '\t');
        char *second = first ? strchr(first + 1, '\t') : NULL;
        if (!first || !second || first == r->line || first + 1 == second ||
            strchr(second + 1, '\t'))
            return false;
        *first = *second = '\0';
        if ((size_t)(first - r->line) > 5)
            return false;
        for (const char *p = r->line; *p; ++p) {
            if (*p < '0' || *p > '9')
                return false;
            r->index = 10 * r->index + (unsigned)(*p - '0');
        }
        r->app = first + 1;
        r->title = second + 1;
        if (!valid_utf8(r->app) || !valid_utf8(r->title))
            return false;
        for (unsigned i = 0; i < client->count; ++i) {
            struct request *prior = &client->requests[i];
            if (prior->index == r->index)
                return false;
            if (!strcmp(prior->app, r->app) && !strcmp(prior->title, r->title))
                r->ambiguous = prior->ambiguous = true;
        }
        ++client->count;
        if (c == EOF)
            return true;
    }
}

static uint32_t match_text(struct client *client, const char *value, bool title)
{
    uint32_t matches = 0;
    if (!value)
        return matches;
    for (unsigned i = 0; i < client->count; ++i) {
        const char *expected = title ? client->requests[i].title : client->requests[i].app;
        if (!strcmp(value, expected))
            matches |= UINT32_C(1) << i;
    }
    return matches;
}

static void handle_closed(void *data, struct ext_foreign_toplevel_handle_v1 *handle)
{
    (void)handle;
    struct window *w = data;
    w->closed = true;
    ++w->generation;
}

static void handle_done(void *data, struct ext_foreign_toplevel_handle_v1 *handle)
{
    (void)handle;
    struct window *w = data;
    w->matches = w->app_matches & w->title_matches;
    w->dirty = false;
}

static void handle_title(void *data, struct ext_foreign_toplevel_handle_v1 *handle,
                         const char *title)
{
    (void)handle;
    struct window *w = data;
    w->title_matches = match_text(w->client, title, true);
    w->dirty = true;
    ++w->generation;
}

static void handle_app(void *data, struct ext_foreign_toplevel_handle_v1 *handle,
                       const char *app)
{
    (void)handle;
    struct window *w = data;
    w->app_matches = match_text(w->client, app, false);
    w->dirty = true;
    ++w->generation;
}

static void handle_identifier(void *data, struct ext_foreign_toplevel_handle_v1 *handle,
                              const char *identifier)
{
    (void)data; (void)handle; (void)identifier;
}

static const struct ext_foreign_toplevel_handle_v1_listener handle_listener = {
    .closed = handle_closed, .done = handle_done, .title = handle_title,
    .app_id = handle_app, .identifier = handle_identifier
};

static void list_window(void *data, struct ext_foreign_toplevel_list_v1 *list,
                        struct ext_foreign_toplevel_handle_v1 *handle)
{
    (void)list;
    struct client *client = data;
    if (client->windows_count == MAX_WINDOWS) {
        client->unavailable = true; /* Do not infer uniqueness from a partial list. */
        ext_foreign_toplevel_handle_v1_destroy(handle);
        return;
    }
    struct window *w = &client->windows[client->windows_count++];
    w->client = client;
    w->handle = handle;
    w->dirty = true;
    if (ext_foreign_toplevel_handle_v1_add_listener(handle, &handle_listener, w))
        client->unavailable = true;
}

static void list_finished(void *data, struct ext_foreign_toplevel_list_v1 *list)
{
    (void)list;
    struct client *client = data;
    client->unavailable = true;
}

static const struct ext_foreign_toplevel_list_v1_listener list_listener = {
    .toplevel = list_window, .finished = list_finished
};

static void shm_format(void *data, struct wl_shm *shm, uint32_t format)
{
    (void)data; (void)shm; (void)format;
}

static const struct wl_shm_listener shm_listener = { .format = shm_format };

static void registry_global(void *data, struct wl_registry *registry, uint32_t name,
                            const char *interface, uint32_t version)
{
    struct client *c = data;
    if (!version)
        return;
    if (!c->shm && !strcmp(interface, wl_shm_interface.name)) {
        c->shm = wl_registry_bind(registry, name, &wl_shm_interface, 1);
        c->shm_name = name;
        if (!c->shm || wl_shm_add_listener(c->shm, &shm_listener, c))
            c->unavailable = true;
    } else if (!c->list && !strcmp(interface, ext_foreign_toplevel_list_v1_interface.name)) {
        c->list = wl_registry_bind(registry, name, &ext_foreign_toplevel_list_v1_interface, 1);
        c->list_name = name;
        if (!c->list || ext_foreign_toplevel_list_v1_add_listener(c->list, &list_listener, c))
            c->unavailable = true;
    } else if (!c->sources &&
               !strcmp(interface, ext_foreign_toplevel_image_capture_source_manager_v1_interface.name)) {
        c->sources = wl_registry_bind(registry, name,
            &ext_foreign_toplevel_image_capture_source_manager_v1_interface, 1);
        c->sources_name = name;
    } else if (!c->manager && !strcmp(interface, ext_image_copy_capture_manager_v1_interface.name)) {
        c->manager = wl_registry_bind(registry, name, &ext_image_copy_capture_manager_v1_interface, 1);
        c->manager_name = name;
    }
}

static void registry_remove(void *data, struct wl_registry *registry, uint32_t name)
{
    (void)registry;
    struct client *c = data;
    if (name == c->shm_name || name == c->list_name ||
        name == c->sources_name || name == c->manager_name)
        c->unavailable = true;
}

static const struct wl_registry_listener registry_listener = {
    .global = registry_global, .global_remove = registry_remove
};

static struct window *unique_window(struct client *client, unsigned request)
{
    struct window *found = NULL;
    uint32_t bit = UINT32_C(1) << request;
    if (client->unavailable || client->requests[request].ambiguous)
        return NULL;
    for (unsigned i = 0; i < client->windows_count; ++i) {
        struct window *w = &client->windows[i];
        if (w->closed)
            continue;
        if (w->dirty) /* An unfinished batch could gain the same name. */
            return NULL;
        if (!(w->matches & bit))
            continue;
        if (found)
            return NULL;
        found = w;
    }
    return found;
}

static void session_size(void *data, struct ext_image_copy_capture_session_v1 *session,
                         uint32_t width, uint32_t height)
{
    (void)session;
    struct capture *c = data;
    c->pending_width = width;
    c->pending_height = height;
}

static void session_format(void *data, struct ext_image_copy_capture_session_v1 *session,
                           uint32_t format)
{
    (void)session;
    struct capture *c = data;
    if (format == WL_SHM_FORMAT_XRGB8888) c->pending_formats |= FORMAT_XRGB;
    if (format == WL_SHM_FORMAT_ARGB8888) c->pending_formats |= FORMAT_ARGB;
}

/* Ignore DMA-BUF descriptions: the helper never binds a graphics device. */
static void session_dma_device(void *data, struct ext_image_copy_capture_session_v1 *session,
                               struct wl_array *device)
{
    (void)data; (void)session; (void)device;
}

static void session_dma_format(void *data, struct ext_image_copy_capture_session_v1 *session,
                               uint32_t format, struct wl_array *modifiers)
{
    (void)data; (void)session; (void)format; (void)modifiers;
}

static void session_done(void *data, struct ext_image_copy_capture_session_v1 *session)
{
    (void)session;
    struct capture *c = data;
    c->width = c->pending_width;
    c->height = c->pending_height;
    c->formats = c->pending_formats;
    c->pending_width = c->pending_height = c->pending_formats = 0;
    ++c->constraints_generation;
}

static void session_stopped(void *data, struct ext_image_copy_capture_session_v1 *session)
{
    (void)session;
    struct capture *c = data;
    c->stopped = true;
}

static const struct ext_image_copy_capture_session_v1_listener session_listener = {
    .buffer_size = session_size, .shm_format = session_format,
    .dmabuf_device = session_dma_device, .dmabuf_format = session_dma_format,
    .done = session_done, .stopped = session_stopped
};

static void frame_transform(void *data, struct ext_image_copy_capture_frame_v1 *frame,
                            uint32_t transform)
{
    (void)frame;
    struct capture *c = data;
    c->transform = transform;
    c->transformed = true;
}

static void frame_damage(void *data, struct ext_image_copy_capture_frame_v1 *frame,
                         int32_t x, int32_t y, int32_t width, int32_t height)
{
    (void)data; (void)frame; (void)x; (void)y; (void)width; (void)height;
}

static void frame_time(void *data, struct ext_image_copy_capture_frame_v1 *frame,
                       uint32_t hi, uint32_t lo, uint32_t ns)
{
    (void)data; (void)frame; (void)hi; (void)lo; (void)ns;
}

static void frame_ready(void *data, struct ext_image_copy_capture_frame_v1 *frame)
{
    (void)frame;
    struct capture *c = data;
    c->ready = true;
}

static void frame_failed(void *data, struct ext_image_copy_capture_frame_v1 *frame,
                         uint32_t reason)
{
    (void)frame; (void)reason;
    struct capture *c = data;
    c->failed = true;
}

static const struct ext_image_copy_capture_frame_v1_listener frame_listener = {
    .transform = frame_transform, .damage = frame_damage, .presentation_time = frame_time,
    .ready = frame_ready, .failed = frame_failed
};

/* Box sample with a bounded 4 x 4 grid in each destination pixel.  Both
 * supported buffer formats store channels in bits 16/8/0 of a native word.
 * ARGB is premultiplied; using those RGB values composites it over black.
 */
static void shrink(const uint32_t *src, uint32_t sw, uint32_t sh, unsigned char *rgb,
                   uint32_t *out_w, uint32_t *out_h)
{
    uint32_t w = sw, h = sh;
    if (w > MAX_WIDTH || h > MAX_HEIGHT) {
        if ((uint64_t)sw * MAX_HEIGHT >= (uint64_t)sh * MAX_WIDTH) {
            w = MAX_WIDTH;
            h = (uint32_t)((uint64_t)sh * w / sw);
        } else {
            h = MAX_HEIGHT;
            w = (uint32_t)((uint64_t)sw * h / sh);
        }
    }
    if (!w) w = 1;
    if (!h) h = 1;
    *out_w = w;
    *out_h = h;
    for (uint32_t y = 0; y < h; ++y) {
        uint32_t y0 = (uint32_t)((uint64_t)y * sh / h);
        uint32_t dy = (uint32_t)((uint64_t)(y + 1) * sh / h) - y0;
        uint32_t ny = dy < 4 ? dy : 4;
        for (uint32_t x = 0; x < w; ++x) {
            uint32_t x0 = (uint32_t)((uint64_t)x * sw / w);
            uint32_t dx = (uint32_t)((uint64_t)(x + 1) * sw / w) - x0;
            uint32_t nx = dx < 4 ? dx : 4;
            uint32_t r = 0, g = 0, b = 0;
            for (uint32_t sy = 0; sy < ny; ++sy) {
                uint32_t iy = y0 + (2 * sy + 1) * dy / (2 * ny);
                for (uint32_t sx = 0; sx < nx; ++sx) {
                    uint32_t ix = x0 + (2 * sx + 1) * dx / (2 * nx);
                    uint32_t pixel = src[(size_t)iy * sw + ix];
                    r += (pixel >> 16) & 255;
                    g += (pixel >> 8) & 255;
                    b += pixel & 255;
                }
            }
            uint32_t n = nx * ny;
            *rgb++ = (unsigned char)((r + n / 2) / n);
            *rgb++ = (unsigned char)((g + n / 2) / n);
            *rgb++ = (unsigned char)((b + n / 2) / n);
        }
    }
}

static bool emit_png(unsigned index, const unsigned char *data, size_t length)
{
    static const char alphabet[] =
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    if (fprintf(stdout, "%u\t", index) < 0)
        return false;
    for (size_t i = 0; i < length; i += 3) {
        unsigned bits = (unsigned)data[i] << 16;
        if (i + 1 < length) bits |= (unsigned)data[i + 1] << 8;
        if (i + 2 < length) bits |= data[i + 2];
        char quad[] = { alphabet[bits >> 18], alphabet[(bits >> 12) & 63],
            i + 1 < length ? alphabet[(bits >> 6) & 63] : '=',
            i + 2 < length ? alphabet[bits & 63] : '=' };
        if (fwrite(quad, 1, sizeof quad, stdout) != sizeof quad)
            return false;
    }
    return fputc('\n', stdout) != EOF && !fflush(stdout);
}

enum wait_result { WAIT_OK, WAIT_TIMEOUT, WAIT_BROKEN };

static int64_t now_ms(void)
{
    struct timespec time;
    if (clock_gettime(CLOCK_MONOTONIC, &time) < 0)
        return -1;
    return (int64_t)time.tv_sec * 1000 + time.tv_nsec / 1000000;
}

static int64_t deadline_after(int64_t batch_deadline, int limit)
{
    int64_t now = now_ms();
    if (now < 0 || now >= batch_deadline)
        return 0;
    return now + limit < batch_deadline ? now + limit : batch_deadline;
}

static enum wait_result wait_until(struct wl_display *display, int64_t deadline,
                                   bool (*done)(const void *), const void *state)
{
    for (;;) {
        if (wl_display_dispatch_pending(display) < 0)
            return WAIT_BROKEN;
        int64_t now = now_ms();
        if (now < 0)
            return WAIT_BROKEN;
        if (now >= deadline)
            return WAIT_TIMEOUT;
        if (done(state))
            return WAIT_OK;
        if (wl_display_prepare_read(display) < 0) {
            if (wl_display_get_error(display))
                return WAIT_BROKEN;
            continue;
        }
        /* Exactly one read_events or cancel_read must follow prepare_read.
         * If the outbound queue fills, polling writable lets us send the
         * request without blocking instead of waiting for an unsent reply.
         */
        enum wait_result status = WAIT_BROKEN;
        for (;;) {
            now = now_ms();
            if (now < 0)
                break;
            if (now >= deadline) {
                status = WAIT_TIMEOUT;
                break;
            }
            bool write_pending = false;
            if (wl_display_flush(display) < 0) {
                if (errno == EINTR)
                    continue;
                if (errno != EAGAIN)
                    break;
                write_pending = true;
            }
            struct pollfd fd = {
                .fd = wl_display_get_fd(display),
                .events = (short)(POLLIN | (write_pending ? POLLOUT : 0))
            };
            int count = poll(&fd, 1, (int)(deadline - now));
            if (count < 0 && errno == EINTR)
                continue;
            if (!count) {
                status = WAIT_TIMEOUT;
                break;
            }
            if (count < 0 || (fd.revents & (POLLERR | POLLHUP | POLLNVAL)))
                break;
            if (fd.revents & POLLIN) {
                if (wl_display_read_events(display) < 0)
                    return WAIT_BROKEN;
                status = WAIT_OK;
                break;
            }
            /* Writable only: flush again and wait for the reply. */
        }
        if (status != WAIT_OK) {
            wl_display_cancel_read(display);
            return status;
        }
    }
}

static void sync_done(void *data, struct wl_callback *callback, uint32_t serial)
{
    (void)callback; (void)serial;
    *(bool *)data = true;
}

static const struct wl_callback_listener sync_listener = { .done = sync_done };

static bool sync_finished(const void *state)
{
    return *(const bool *)state;
}

static enum wait_result sync_until(struct wl_display *display, int64_t deadline)
{
    if (deadline <= 0)
        return WAIT_TIMEOUT;
    struct wl_callback *callback = wl_display_sync(display);
    if (!callback)
        return WAIT_BROKEN;
    bool done = false;
    enum wait_result result = WAIT_BROKEN;
    if (!wl_callback_add_listener(callback, &sync_listener, &done))
        result = wait_until(display, deadline, sync_finished, &done);
    wl_callback_destroy(callback);
    return result;
}

struct wait_frame {
    const struct client *client;
    const struct window *window;
    const struct capture *capture;
    uint64_t generation;
};

static bool frame_finished(const void *state)
{
    const struct wait_frame *wait = state;
    return wait->capture->ready || wait->capture->failed || wait->capture->stopped ||
           wait->client->unavailable || wait->window->generation != wait->generation;
}

/* Returns false only when the connection or sink is no longer usable. */
static bool snapshot(struct client *client, unsigned request, int64_t batch_deadline)
{
    struct window *window = unique_window(client, request);
    if (!window)
        return true;
    const int64_t deadline = deadline_after(batch_deadline, WINDOW_MS);
    if (deadline <= 0)
        return false;
    uint64_t window_generation = window->generation;
    struct capture capture = {0};
    struct ext_image_capture_source_v1 *source = NULL;
    struct ext_image_copy_capture_session_v1 *session = NULL;
    struct ext_image_copy_capture_frame_v1 *frame = NULL;
    struct wl_shm_pool *pool = NULL;
    struct wl_buffer *buffer = NULL;
    size_t map_length = 0;
    void *map = MAP_FAILED;
    int fd = -1;
    bool connected = true, publish = false;
    unsigned char rgb[MAX_WIDTH * MAX_HEIGHT * 3];
    unsigned char encoded[MAX_PNG];
    png_alloc_size_t bytes = sizeof encoded;
    uint32_t out_w = 0, out_h = 0;

    source = ext_foreign_toplevel_image_capture_source_manager_v1_create_source(
        client->sources, window->handle);
    if (!source)
        goto cleanup;
    /* Zero options deliberately excludes cursors. */
    session = ext_image_copy_capture_manager_v1_create_session(client->manager, source, 0);
    if (!session || ext_image_copy_capture_session_v1_add_listener(session, &session_listener, &capture))
        goto cleanup;
    enum wait_result result = sync_until(client->display, deadline);
    if (result != WAIT_OK) {
        connected = result != WAIT_BROKEN;
        goto cleanup;
    }
    if (capture.stopped || !capture.constraints_generation || !capture.formats ||
        unique_window(client, request) != window || window->generation != window_generation)
        goto cleanup;
    const uint32_t w = capture.width, h = capture.height;
    if (!w || !h || w > MAX_SHM / 4 || (size_t)w * 4 > MAX_SHM / h)
        goto cleanup;
    const uint64_t constraints = capture.constraints_generation;
    const uint32_t stride = w * 4;
    map_length = (size_t)stride * h;
    const uint32_t format = (capture.formats & FORMAT_XRGB) ?
        WL_SHM_FORMAT_XRGB8888 : WL_SHM_FORMAT_ARGB8888;
    /* Anonymous, zero-filled, per-frame shared memory. Never opens a pathname. */
    fd = memfd_create("window-preview", MFD_CLOEXEC | MFD_ALLOW_SEALING);
    if (fd < 0 || ftruncate(fd, (off_t)map_length) < 0 ||
        fcntl(fd, F_ADD_SEALS, F_SEAL_SHRINK | F_SEAL_GROW | F_SEAL_SEAL) < 0)
        goto cleanup;
    map = mmap(NULL, map_length, PROT_READ, MAP_SHARED, fd, 0);
    if (map == MAP_FAILED)
        goto cleanup;
    pool = wl_shm_create_pool(client->shm, fd, (int32_t)map_length);
    if (!pool)
        goto cleanup;
    buffer = wl_shm_pool_create_buffer(pool, 0, (int32_t)w, (int32_t)h, (int32_t)stride, format);
    if (!buffer)
        goto cleanup;
    frame = ext_image_copy_capture_session_v1_create_frame(session);
    if (!frame || ext_image_copy_capture_frame_v1_add_listener(frame, &frame_listener, &capture))
        goto cleanup;
    ext_image_copy_capture_frame_v1_attach_buffer(frame, buffer);
    ext_image_copy_capture_frame_v1_damage_buffer(frame, 0, 0, (int32_t)w, (int32_t)h);
    ext_image_copy_capture_frame_v1_capture(frame);
    const struct wait_frame wait = {client, window, &capture, window_generation};
    result = wait_until(client->display, deadline, frame_finished, &wait);
    if (result != WAIT_OK) {
        connected = result != WAIT_BROKEN;
        goto cleanup;
    }
    if (capture.ready && !capture.stopped && capture.transformed &&
        capture.transform == WL_OUTPUT_TRANSFORM_NORMAL &&
        capture.constraints_generation == constraints &&
        unique_window(client, request) == window && window->generation == window_generation) {
        shrink(map, w, h, rgb, &out_w, &out_h);
        png_image image;
        memset(&image, 0, sizeof image);
        image.version = PNG_IMAGE_VERSION;
        image.width = out_w;
        image.height = out_h;
        image.format = PNG_FORMAT_RGB;
        publish = png_image_write_to_memory(&image, encoded, &bytes, 0, rgb, 0, NULL) &&
                  bytes > 0 && bytes <= sizeof encoded;
        png_image_free(&image);
        /* Keep the session listener alive until we drain any compositor stop
         * or metadata changes that arrived while shrinking and encoding.
         */
        if (publish) {
            result = sync_until(client->display, deadline);
            connected = result != WAIT_BROKEN;
            publish = result == WAIT_OK;
        }
        publish = publish && !capture.stopped && capture.constraints_generation == constraints;
    }

cleanup:
    if (frame) ext_image_copy_capture_frame_v1_destroy(frame);
    if (session) ext_image_copy_capture_session_v1_destroy(session);
    if (source) ext_image_capture_source_v1_destroy(source);
    if (buffer) wl_buffer_destroy(buffer);
    if (pool) wl_shm_pool_destroy(pool);
    if (map != MAP_FAILED) munmap(map, map_length);
    if (fd >= 0) close(fd);
    if (!connected)
        return false;
    /* Synchronize cleanup before making another frame allocation. Never
     * select a replacement with the same name if the original changed.
     */
    if (sync_until(client->display, deadline_after(batch_deadline, CLEANUP_MS)) != WAIT_OK ||
        client->unavailable)
        return false;
    if (!publish || unique_window(client, request) != window ||
        window->generation != window_generation)
        return true;
    return emit_png(client->requests[request].index, encoded, (size_t)bytes);
}

static void suppress_wayland_log(const char *format, va_list args)
{
    (void)format; (void)args;
}

int main(void)
{
    if (!opted_in("JAY_SHELL_SESSION") || !opted_in("JAY_WINDOW_PREVIEWS") ||
        !opted_in("MAFU_NESTED"))
        return 0;
    const char *display_name = getenv("WAYLAND_DISPLAY");
    if (!display_name || !*display_name || strchr(display_name, '/') || getenv("WAYLAND_SOCKET"))
        return 0;
    /* Jay checks the registered executable over /proc during initial client
     * authentication. Disable core files immediately, then mark ourselves
     * non-dumpable only after that first exchange, before capturing pixels.
     */
    const struct rlimit no_core = {0, 0};
    if (setrlimit(RLIMIT_CORE, &no_core) < 0)
        return 0;
    sigset_t alarm_set;
    if (sigemptyset(&alarm_set) < 0 || sigaddset(&alarm_set, SIGALRM) < 0 ||
        signal(SIGALRM, SIG_DFL) == SIG_ERR ||
        sigprocmask(SIG_UNBLOCK, &alarm_set, NULL) < 0)
        return 0;
    alarm(2);
    const int64_t started = now_ms();
    if (started < 0)
        return 0;
    const int64_t batch_deadline = started + BATCH_MS;
    struct client client = {0};
    if (!read_requests(&client) || !client.count)
        return 0;

    if (unsetenv("WAYLAND_DEBUG") < 0)
        return 0;
    wl_log_set_handler_client(suppress_wayland_log);
    client.display = wl_display_connect(NULL);
    if (!client.display)
        return 0;
    struct wl_registry *registry = wl_display_get_registry(client.display);
    if (registry && !wl_registry_add_listener(registry, &registry_listener, &client) &&
        sync_until(client.display, batch_deadline) == WAIT_OK && !client.unavailable &&
        client.shm && client.list && client.sources && client.manager &&
        sync_until(client.display, batch_deadline) == WAIT_OK && !client.unavailable &&
        prctl(PR_SET_DUMPABLE, 0, 0, 0, 0) == 0) {
        for (unsigned i = 0; i < client.count && !client.unavailable; ++i)
            if (!snapshot(&client, i, batch_deadline))
                break;
    }

    /* Disconnect ends the short-lived registry/list and all remaining handles. */
    wl_display_disconnect(client.display);
    return 0;
}
