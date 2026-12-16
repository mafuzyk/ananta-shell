/* ananta-display-gamma: opt-in per-output gamma helper for Jay (wlr-gamma-control).
 *
 * Invocation contract:
 *   - JAY_SHELL_SESSION must be exactly "1".
 *   - ANANTA_GAMMA_HELPER must be an absolute path whose realpath is this
 *     executable (/proc/self/exe).
 *   - "--output NAME" selects the single wl_output whose wl_output.name is
 *     exactly NAME. No other output receives a gamma control.
 *   - "--curve SIZE GAMMA KELVIN DIM" only prints the computed samples as JSON
 *     and never touches Wayland.
 *
 * stdout is JSONL:
 *   {"event":"ready","size":N}
 *   {"event":"applied"}
 *   {"event":"failed","reason":"unsupported"|"busy"|"output"|"protocol"|"input"|"disconnected"}
 *
 * stdin lines are "GAMMA KELVIN DIM" with gamma 0.5..2.0, kelvin 2000..6500
 * and dim 10..100. Only the latest line matters. EOF, SIGTERM, SIGINT and
 * SIGHUP destroy the control (the compositor restores the original LUT)
 * without submitting new gamma data.
 */
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif

#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <math.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/types.h>
#include <time.h>
#include <unistd.h>

#include <wayland-client.h>
#include "wlr-gamma-control-unstable-v1-client-protocol.h"

enum {
    GAMMA_KELVIN_MIN = 2000,
    GAMMA_KELVIN_MAX = 6500,
    GAMMA_DIM_MIN = 10,
    GAMMA_DIM_MAX = 100,
    CURVE_SIZE_MIN = 2,
    CURVE_SIZE_MAX = 65536,
    MAX_GAMMA_SIZE = 65536,
    MAX_OUTPUTS = 128,
    MAX_OUTPUT_NAME = 256,
    MAX_LINE = 256,
    STDOUT_TIMEOUT_MS = 2000,
    HANDSHAKE_TIMEOUT_MS = 4000,
    APPLY_TIMEOUT_MS = 5000,
    CLEANUP_FLUSH_MS = 500,
    RETRY_LIMIT = 2,
    RETRY_FIRST_MS = 100,
    RETRY_SECOND_MS = 250
};
#define GAMMA_MIN 0.5
#define GAMMA_MAX 2.0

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

/* Bounded, non-blocking write. True only when the whole line was accepted. */
static bool stdout_write_all(const char *data, size_t len)
{
    size_t off = 0;
    uint64_t deadline = now_ms() + STDOUT_TIMEOUT_MS;
    while (off < len) {
        ssize_t n = write(STDOUT_FILENO, data + off, len - off);
        if (n > 0) {
            off += (size_t)n;
            continue;
        }
        if (n < 0 && errno == EINTR) {
            continue;
        }
        if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) {
            uint64_t now = now_ms();
            if (now >= deadline) {
                return false;
            }
            uint64_t left = deadline - now;
            int wait = left > STDOUT_TIMEOUT_MS ? STDOUT_TIMEOUT_MS : (int)left;
            struct pollfd pfd = { .fd = STDOUT_FILENO, .events = POLLOUT };
            int r = poll(&pfd, 1, wait);
            if (r < 0) {
                if (errno == EINTR) {
                    continue;
                }
                return false;
            }
            if (r == 0 || (pfd.revents & (POLLERR | POLLHUP | POLLNVAL))) {
                return false;
            }
            continue;
        }
        return false;
    }
    return true;
}

static int fail_input(void)
{
    static const char msg[] = "{\"event\":\"failed\",\"reason\":\"input\"}\n";
    (void)stdout_write_all(msg, sizeof msg - 1);
    return 2;
}

/* ---------- input parsing ---------- */

static const char *skip_ws(const char *p)
{
    while (*p == ' ' || *p == '\t') {
        p++;
    }
    return p;
}

static bool next_token(const char **cursor, char *tok, size_t cap)
{
    const char *p = skip_ws(*cursor);
    if (*p == '\0') {
        return false;
    }
    size_t n = 0;
    while (*p != '\0' && *p != ' ' && *p != '\t') {
        if (n + 1 >= cap) {
            return false;
        }
        tok[n++] = *p++;
    }
    tok[n] = '\0';
    *cursor = p;
    return true;
}

static bool token_has_space(const char *s)
{
    for (const char *p = s; *p != '\0'; p++) {
        if (isspace((unsigned char)*p)) {
            return true;
        }
    }
    return false;
}

static bool parse_int_value(const char *s, int min, int max, int *out)
{
    if (s == NULL || *s == '\0' || token_has_space(s)) {
        return false;
    }
    errno = 0;
    char *end = NULL;
    long v = strtol(s, &end, 10);
    if (errno != 0 || end == s || *end != '\0' || v < min || v > max) {
        return false;
    }
    *out = (int)v;
    return true;
}

static bool parse_gamma_value(const char *s, double *out)
{
    if (s == NULL || *s == '\0' || token_has_space(s)) {
        return false;
    }
    errno = 0;
    char *end = NULL;
    double v = strtod(s, &end);
    if (errno != 0 || end == s || *end != '\0') {
        return false;
    }
    if (!isfinite(v) || v < GAMMA_MIN || v > GAMMA_MAX) {
        return false;
    }
    *out = v;
    return true;
}

struct gamma_params {
    double gamma;
    int kelvin;
    int dim;
};

static bool parse_gamma_line(const char *line, struct gamma_params *out)
{
    const char *cursor = line;
    char cmd[16], gtok[64], ktok[64], dtok[64];
    if (!next_token(&cursor, cmd, sizeof cmd) ||
        !next_token(&cursor, gtok, sizeof gtok) ||
        !next_token(&cursor, ktok, sizeof ktok) ||
        !next_token(&cursor, dtok, sizeof dtok)) {
        return false;
    }
    if (*skip_ws(cursor) != '\0' || strcmp(cmd, "GAMMA") != 0) {
        return false;
    }
    double gamma;
    int kelvin, dim;
    if (!parse_gamma_value(gtok, &gamma) ||
        !parse_int_value(ktok, GAMMA_KELVIN_MIN, GAMMA_KELVIN_MAX, &kelvin) ||
        !parse_int_value(dtok, GAMMA_DIM_MIN, GAMMA_DIM_MAX, &dim)) {
        return false;
    }
    out->gamma = gamma;
    out->kelvin = kelvin;
    out->dim = dim;
    return true;
}

/* ---------- LUT math ---------- */

static double clamp01(double v)
{
    if (v < 0.0) {
        return 0.0;
    }
    if (v > 1.0) {
        return 1.0;
    }
    return v;
}

/* Tanner Helland's blackbody approximation, normalized to exact (1,1,1) at
 * 6500K. Red stays 1; green and blue fall monotonically as kelvin drops. */
static void white_gains(int kelvin, double gains[3])
{
    if (kelvin >= GAMMA_KELVIN_MAX) {
        gains[0] = 1.0;
        gains[1] = 1.0;
        gains[2] = 1.0;
        return;
    }
    double t = (double)kelvin / 100.0;
    double raw_g = 99.4708025861 * log(t) - 161.1195681661;
    double raw_b = t <= 19.0 ? 0.0 : 138.5177312231 * log(t - 10.0) - 305.0447927307;
    double g6500 = 99.4708025861 * log(65.0) - 161.1195681661;
    double b6500 = 138.5177312231 * log(55.0) - 305.0447927307;
    gains[0] = 1.0;
    gains[1] = clamp01(raw_g / g6500);
    gains[2] = clamp01(raw_b / b6500);
}

static uint16_t quantize_u16(double v)
{
    long q = lround(v * 65535.0);
    if (q < 0) {
        q = 0;
    }
    if (q > 65535) {
        q = 65535;
    }
    return (uint16_t)q;
}

/* LUT layout expected by Jay (zwlr_gamma_control_v1.rs): [red][green][blue],
 * each ramp `size` native-endian u16 values. */
static void build_lut(uint32_t size, const struct gamma_params *p, uint16_t *lut)
{
    double gains[3];
    white_gains(p->kelvin, gains);
    double dim = (double)p->dim / 100.0;
    double exponent = 1.0 / p->gamma;
    uint16_t prev[3] = { 0, 0, 0 };

    for (uint32_t i = 0; i < size; i++) {
        double x = (double)i / (double)(size - 1u);
        double y = p->gamma == 1.0 ? x : pow(x, exponent);
        for (int c = 0; c < 3; c++) {
            uint16_t q = quantize_u16(y * gains[c] * dim);
            if (q < prev[c]) {
                q = prev[c];
            }
            prev[c] = q;
            lut[(size_t)c * size + i] = q;
        }
    }
}

static int run_curve(const char *size_s, const char *gamma_s, const char *kelvin_s,
                     const char *dim_s)
{
    int size_i, kelvin, dim;
    double gamma;
    if (!parse_int_value(size_s, CURVE_SIZE_MIN, CURVE_SIZE_MAX, &size_i) ||
        !parse_gamma_value(gamma_s, &gamma) ||
        !parse_int_value(kelvin_s, GAMMA_KELVIN_MIN, GAMMA_KELVIN_MAX, &kelvin) ||
        !parse_int_value(dim_s, GAMMA_DIM_MIN, GAMMA_DIM_MAX, &dim)) {
        return fail_input();
    }
    uint32_t size = (uint32_t)size_i;
    struct gamma_params p = { .gamma = gamma, .kelvin = kelvin, .dim = dim };
    uint16_t *lut = malloc((size_t)size * 3u * sizeof *lut);
    if (lut == NULL) {
        return 1;
    }
    build_lut(size, &p, lut);

    static const unsigned eighths[] = { 0, 1, 2, 4, 6, 7, 8 };
    char out[1024];
    int n = snprintf(out, sizeof out,
                     "{\"size\":%u,\"gamma\":%.10g,\"kelvin\":%d,\"dim\":%d,\"samples\":[",
                     size, gamma, kelvin, dim);
    if (n < 0 || (size_t)n >= sizeof out) {
        free(lut);
        return 1;
    }
    size_t off = (size_t)n;
    uint32_t last = UINT32_MAX;
    bool first = true;
    for (size_t k = 0; k < sizeof eighths / sizeof eighths[0]; k++) {
        /* Fixed fractions of the ramp: 0, 1/8, 1/4, 1/2, 3/4, 7/8, 1. */
        uint32_t idx = (uint32_t)(((uint64_t)(size - 1u) * eighths[k]) / 8u);
        if (idx == last) {
            continue;
        }
        last = idx;
        n = snprintf(out + off, sizeof out - off,
                     "%s{\"i\":%u,\"r\":%u,\"g\":%u,\"b\":%u}", first ? "" : ",", idx,
                     (unsigned)lut[idx], (unsigned)lut[(size_t)size + idx],
                     (unsigned)lut[(size_t)2u * size + idx]);
        if (n < 0 || (size_t)n >= sizeof out - off) {
            free(lut);
            return 1;
        }
        off += (size_t)n;
        first = false;
    }
    free(lut);
    n = snprintf(out + off, sizeof out - off, "]}\n");
    if (n < 0 || (size_t)n >= sizeof out - off) {
        return 1;
    }
    off += (size_t)n;
    return stdout_write_all(out, off) ? 0 : 1;
}

/* ---------- opt-in gate ---------- */

static bool env_eq(const char *name, const char *expected)
{
    const char *value = getenv(name);
    return value != NULL && strcmp(value, expected) == 0;
}

static bool gate_ok(void)
{
    bool jay = env_eq("JAY_SHELL_SESSION", "1") && !env_eq("ANANTA_DAILY", "1");
    bool hypr_daily = getenv("JAY_SHELL_SESSION") == NULL
        && getenv("MAFU_NESTED") == NULL
        && getenv("WAYLAND_SOCKET") == NULL
        && env_eq("ANANTA_DAILY", "1")
        && env_eq("ANANTA_HARDWARE", "1")
        && env_eq("ANANTA_SESSION_BACKEND", "hyprland")
        && env_eq("ANANTA_SESSION_ROLE", "attached")
        && env_eq("ANANTA_DESKTOP", "1");
    if (!jay && !hypr_daily) {
        return false;
    }
    const char *configured = getenv("ANANTA_GAMMA_HELPER");
    if (configured == NULL || configured[0] != '/') {
        return false;
    }
    char self[PATH_MAX];
    ssize_t n = readlink("/proc/self/exe", self, sizeof self - 1u);
    if (n <= 0 || (size_t)n >= sizeof self - 1u) {
        return false;
    }
    self[n] = '\0';
    char resolved[PATH_MAX];
    if (realpath(configured, resolved) == NULL) {
        return false;
    }
    return strcmp(self, resolved) == 0;
}

static bool valid_output_name(const char *name)
{
    size_t len = strlen(name);
    if (len == 0 || len > MAX_OUTPUT_NAME) {
        return false;
    }
    for (size_t i = 0; i < len; i++) {
        unsigned char c = (unsigned char)name[i];
        if (c < 0x20u || c == 0x7fu) {
            return false;
        }
    }
    return true;
}

/* ---------- Wayland client ---------- */

enum sync_purpose {
    SYNC_NONE = 0,
    SYNC_GLOBALS,
    SYNC_NAMES,
    SYNC_APPLY
};

enum phase {
    PH_GLOBALS = 0,
    PH_NAMES,
    PH_CONTROL,
    PH_RETRY_WAIT,
    PH_READY
};

struct app;

struct output_binding {
    struct app *app;
    uint32_t global_name;
    uint32_t version;
    struct wl_output *proxy;
    bool removed;
    bool is_target;
};

struct app {
    struct wl_display *display;
    struct wl_registry *registry;
    struct zwlr_gamma_control_manager_v1 *manager;
    uint32_t manager_name;
    bool has_manager;

    struct output_binding outputs[MAX_OUTPUTS];
    size_t output_count;
    struct output_binding *target;
    bool saw_old_output;
    char output_name[MAX_OUTPUT_NAME + 1];

    struct zwlr_gamma_control_v1 *control;
    struct wl_callback *sync_cb;
    enum sync_purpose sync_purpose;
    enum phase phase;
    uint32_t gamma_size;

    struct gamma_params desired;
    bool has_desired;
    uint64_t desired_gen;
    uint64_t inflight_gen;
    uint64_t acked_gen;
    uint64_t emitted_gen;
    bool inflight;

    int retries_done;
    uint64_t retry_at_ms;

    int pending_lut_fd;
    bool need_flush;
    uint64_t handshake_deadline_ms;
    uint64_t apply_deadline_ms;

    char line[MAX_LINE];
    size_t line_len;

    bool done;
    int exit_code;
};

static void fail_app(struct app *a, const char *reason, int code);
static void abort_stdout(struct app *a);
static void send_update(struct app *a);
static void maybe_send_update(struct app *a);
static void request_control(struct app *a);
static void release_binding(struct output_binding *b);

static void abort_stdout(struct app *a)
{
    if (a->done) {
        return;
    }
    a->done = true;
    a->exit_code = 1;
}

static void fail_app(struct app *a, const char *reason, int code)
{
    if (a->done) {
        return;
    }
    char msg[96];
    int n = snprintf(msg, sizeof msg, "{\"event\":\"failed\",\"reason\":\"%s\"}\n", reason);
    if (n > 0 && (size_t)n < sizeof msg) {
        (void)stdout_write_all(msg, (size_t)n);
    }
    a->done = true;
    a->exit_code = code;
}

static void handle_wl_error(struct app *a)
{
    if (a->done) {
        return;
    }
    uint32_t proto = 0;
    if (a->display != NULL) {
        proto = wl_display_get_protocol_error(a->display, NULL, NULL);
    }
    fail_app(a, proto != 0 ? "protocol" : "disconnected", 1);
}

static void release_binding(struct output_binding *b)
{
    if (b->proxy == NULL) {
        return;
    }
    if (wl_proxy_get_version((struct wl_proxy *)b->proxy) >= 3u) {
        wl_output_release(b->proxy);
    } else {
        wl_output_destroy(b->proxy);
    }
    b->proxy = NULL;
    b->app->need_flush = true;
}

static void release_non_targets(struct app *a)
{
    for (size_t i = 0; i < a->output_count; i++) {
        struct output_binding *b = &a->outputs[i];
        if (b->proxy != NULL && b != a->target) {
            release_binding(b);
        }
    }
}

/* -- wl_output listener (only used to learn wl_output.name) -- */

static void output_geometry(void *data, struct wl_output *wl_output, int32_t x, int32_t y,
                            int32_t physical_width, int32_t physical_height, int32_t subpixel,
                            const char *make, const char *model, int32_t transform)
{
    (void)data;
    (void)wl_output;
    (void)x;
    (void)y;
    (void)physical_width;
    (void)physical_height;
    (void)subpixel;
    (void)make;
    (void)model;
    (void)transform;
}

static void output_mode(void *data, struct wl_output *wl_output, uint32_t flags, int32_t width,
                        int32_t height, int32_t refresh)
{
    (void)data;
    (void)wl_output;
    (void)flags;
    (void)width;
    (void)height;
    (void)refresh;
}

static void output_done(void *data, struct wl_output *wl_output)
{
    (void)data;
    (void)wl_output;
}

static void output_scale(void *data, struct wl_output *wl_output, int32_t factor)
{
    (void)data;
    (void)wl_output;
    (void)factor;
}

static void output_name(void *data, struct wl_output *wl_output, const char *name)
{
    (void)wl_output;
    struct output_binding *b = data;
    struct app *a = b->app;
    if (a->done || b->removed || b->is_target) {
        return;
    }
    if (a->target == NULL && strcmp(name, a->output_name) == 0) {
        b->is_target = true;
        a->target = b;
    } else {
        /* Not our output: drop the probe binding immediately. */
        release_binding(b);
    }
}

static void output_description(void *data, struct wl_output *wl_output, const char *description)
{
    (void)data;
    (void)wl_output;
    (void)description;
}

static const struct wl_output_listener output_listener = {
    .geometry = output_geometry,
    .mode = output_mode,
    .done = output_done,
    .scale = output_scale,
    .name = output_name,
    .description = output_description
};

/* -- wl_registry listener -- */

static void registry_global(void *data, struct wl_registry *registry, uint32_t name,
                            const char *interface, uint32_t version)
{
    (void)registry;
    struct app *a = data;
    if (a->done || a->phase != PH_GLOBALS) {
        return;
    }
    if (strcmp(interface, zwlr_gamma_control_manager_v1_interface.name) == 0) {
        if (!a->has_manager) {
            a->has_manager = true;
            a->manager_name = name;
        }
    } else if (strcmp(interface, wl_output_interface.name) == 0) {
        if (a->output_count < MAX_OUTPUTS) {
            struct output_binding *b = &a->outputs[a->output_count++];
            memset(b, 0, sizeof *b);
            b->app = a;
            b->global_name = name;
            b->version = version;
        }
    }
}

static void registry_global_remove(void *data, struct wl_registry *registry, uint32_t name)
{
    (void)registry;
    struct app *a = data;
    if (a->done) {
        return;
    }
    for (size_t i = 0; i < a->output_count; i++) {
        struct output_binding *b = &a->outputs[i];
        if (b->global_name != name || b->removed) {
            continue;
        }
        b->removed = true;
        if (b->proxy != NULL) {
            wl_output_destroy(b->proxy);
            b->proxy = NULL;
        }
        if (b->is_target) {
            if (a->control != NULL) {
                zwlr_gamma_control_v1_destroy(a->control);
                a->control = NULL;
                a->need_flush = true;
            }
            a->target = NULL;
            if (a->phase != PH_GLOBALS) {
                fail_app(a, "output", 1);
            }
        }
        return;
    }
}

static const struct wl_registry_listener registry_listener = {
    .global = registry_global,
    .global_remove = registry_global_remove
};

/* -- zwlr_gamma_control_v1 listener -- */

static void control_gamma_size(void *data, struct zwlr_gamma_control_v1 *control, uint32_t size)
{
    struct app *a = data;
    if (a->done || a->control != control) {
        return;
    }
    if (a->phase == PH_READY) {
        return;
    }
    if (a->phase != PH_CONTROL) {
        return;
    }
    if (size < CURVE_SIZE_MIN || size > MAX_GAMMA_SIZE) {
        fail_app(a, "protocol", 1);
        return;
    }
    a->gamma_size = size;
    a->phase = PH_READY;
    a->retry_at_ms = 0;
    a->handshake_deadline_ms = 0;

    char msg[64];
    int n = snprintf(msg, sizeof msg, "{\"event\":\"ready\",\"size\":%u}\n", size);
    if (n <= 0 || (size_t)n >= sizeof msg || !stdout_write_all(msg, (size_t)n)) {
        abort_stdout(a);
        return;
    }
    maybe_send_update(a);
}

static void control_failed(void *data, struct zwlr_gamma_control_v1 *control)
{
    struct app *a = data;
    if (a->done || a->control != control) {
        return;
    }
    if (a->phase == PH_CONTROL) {
        zwlr_gamma_control_v1_destroy(control);
        a->control = NULL;
        a->need_flush = true;
        if (a->retries_done < RETRY_LIMIT) {
            int delay = a->retries_done == 0 ? RETRY_FIRST_MS : RETRY_SECOND_MS;
            a->retries_done++;
            a->retry_at_ms = now_ms() + (uint64_t)delay;
            a->phase = PH_RETRY_WAIT;
        } else {
            /* Jay sends the same bare `failed` for "no gamma LUT", "output has
             * no node" and "another client holds the exclusive control". The
             * protocol carries no discriminator; after retries this is reported
             * as busy (missing manager is reported as unsupported). */
            fail_app(a, "busy", 1);
        }
        return;
    }
    if (a->phase == PH_READY) {
        /* Control invalidated after acquisition: output removed, or set_gamma
         * rejected by the compositor (jay detaches and sends failed). */
        zwlr_gamma_control_v1_destroy(control);
        a->control = NULL;
        a->need_flush = true;
        fail_app(a, "output", 1);
    }
}

static const struct zwlr_gamma_control_v1_listener control_listener = {
    .gamma_size = control_gamma_size,
    .failed = control_failed
};

/* -- sync callbacks -- */

static void on_globals_ready(struct app *a);
static void on_names_ready(struct app *a);
static void on_apply_ready(struct app *a);

static void sync_done(void *data, struct wl_callback *callback, uint32_t callback_data)
{
    (void)callback_data;
    struct app *a = data;
    if (a->sync_cb != callback) {
        wl_callback_destroy(callback);
        return;
    }
    a->sync_cb = NULL;
    enum sync_purpose purpose = a->sync_purpose;
    a->sync_purpose = SYNC_NONE;
    wl_callback_destroy(callback);
    if (a->done) {
        return;
    }
    if (purpose == SYNC_GLOBALS) {
        on_globals_ready(a);
    } else if (purpose == SYNC_NAMES) {
        on_names_ready(a);
    } else if (purpose == SYNC_APPLY) {
        on_apply_ready(a);
    }
}

static const struct wl_callback_listener sync_listener = {
    .done = sync_done
};

static void start_sync(struct app *a, enum sync_purpose purpose)
{
    a->sync_cb = wl_display_sync(a->display);
    a->sync_purpose = purpose;
    wl_callback_add_listener(a->sync_cb, &sync_listener, a);
    a->need_flush = true;
}

/* -- handshake -- */

static void on_globals_ready(struct app *a)
{
    if (a->done) {
        return;
    }
    if (!a->has_manager) {
        fail_app(a, "unsupported", 1);
        return;
    }
    a->manager = wl_registry_bind(a->registry, a->manager_name,
                                  &zwlr_gamma_control_manager_v1_interface, 1);
    a->need_flush = true;

    size_t live = 0;
    for (size_t i = 0; i < a->output_count; i++) {
        struct output_binding *b = &a->outputs[i];
        if (b->removed) {
            continue;
        }
        uint32_t version = b->version;
        if (version < 1u) {
            version = 1u;
        }
        if (version > 4u) {
            version = 4u;
        }
        b->proxy = wl_registry_bind(a->registry, b->global_name, &wl_output_interface, version);
        wl_output_add_listener(b->proxy, &output_listener, b);
        if (version < 4u) {
            a->saw_old_output = true;
        }
        a->need_flush = true;
        live++;
    }
    if (live == 0) {
        fail_app(a, "output", 1);
        return;
    }
    a->phase = PH_NAMES;
    start_sync(a, SYNC_NAMES);
}

static void on_names_ready(struct app *a)
{
    if (a->done) {
        return;
    }
    if (a->target == NULL) {
        release_non_targets(a);
        fail_app(a, a->saw_old_output ? "protocol" : "output", 1);
        return;
    }
    release_non_targets(a);
    request_control(a);
}

static void request_control(struct app *a)
{
    if (a->done) {
        return;
    }
    if (a->manager == NULL || a->target == NULL || a->target->proxy == NULL) {
        fail_app(a, "output", 1);
        return;
    }
    a->control = zwlr_gamma_control_manager_v1_get_gamma_control(a->manager, a->target->proxy);
    zwlr_gamma_control_v1_add_listener(a->control, &control_listener, a);
    a->phase = PH_CONTROL;
    a->need_flush = true;
}

/* -- gamma updates -- */

static void send_update(struct app *a)
{
    if (a->done || a->phase != PH_READY || a->control == NULL || a->inflight || !a->has_desired) {
        return;
    }
    uint32_t size = a->gamma_size;
    size_t count = (size_t)size * 3u;
    size_t bytes = count * sizeof(uint16_t);
    uint16_t *lut = malloc(bytes);
    if (lut == NULL) {
        fail_app(a, "protocol", 1);
        return;
    }
    build_lut(size, &a->desired, lut);

    int fd = memfd_create("ananta-gamma-lut", MFD_CLOEXEC);
    if (fd < 0) {
        free(lut);
        fail_app(a, "protocol", 1);
        return;
    }
    if (ftruncate(fd, (off_t)bytes) != 0) {
        close(fd);
        free(lut);
        fail_app(a, "protocol", 1);
        return;
    }
    void *mem = mmap(NULL, bytes, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (mem == MAP_FAILED) {
        close(fd);
        free(lut);
        fail_app(a, "protocol", 1);
        return;
    }
    memcpy(mem, lut, bytes);
    munmap(mem, bytes);
    free(lut);

    if (a->pending_lut_fd >= 0) {
        close(a->pending_lut_fd);
    }
    zwlr_gamma_control_v1_set_gamma(a->control, fd);
    a->pending_lut_fd = fd;
    a->inflight = true;
    a->inflight_gen = a->desired_gen;
    a->apply_deadline_ms = now_ms() + APPLY_TIMEOUT_MS;
    start_sync(a, SYNC_APPLY);
}

static void maybe_send_update(struct app *a)
{
    if (a->done || a->phase != PH_READY || a->inflight || !a->has_desired ||
        a->desired_gen <= a->acked_gen) {
        return;
    }
    send_update(a);
}

static void on_apply_ready(struct app *a)
{
    if (a->done) {
        return;
    }
    a->inflight = false;
    a->apply_deadline_ms = 0;
    a->acked_gen = a->inflight_gen;
    if (a->desired_gen > a->acked_gen) {
        /* A newer line arrived while this sync was pending: apply the latest
         * state instead of announcing a stale one. */
        send_update(a);
        return;
    }
    if (a->emitted_gen == a->acked_gen) {
        return;
    }
    a->emitted_gen = a->acked_gen;
    static const char applied[] = "{\"event\":\"applied\"}\n";
    if (!stdout_write_all(applied, sizeof applied - 1u)) {
        abort_stdout(a);
    }
}

/* -- stdin -- */

static bool accept_line(struct app *a)
{
    if (a->line_len > 0 && a->line[a->line_len - 1] == '\r') {
        a->line_len--;
    }
    a->line[a->line_len] = '\0';
    struct gamma_params p;
    if (!parse_gamma_line(a->line, &p)) {
        return false;
    }
    a->desired = p;
    a->has_desired = true;
    a->desired_gen++;
    return true;
}

/* Returns 1 on EOF (clean restore), -1 on malformed input, 0 otherwise. */
static int handle_stdin(struct app *a)
{
    char chunk[512];
    for (;;) {
        ssize_t n = read(STDIN_FILENO, chunk, sizeof chunk);
        if (n == 0) {
            return 1;
        }
        if (n < 0) {
            if (errno == EINTR) {
                continue;
            }
            if (errno == EAGAIN || errno == EWOULDBLOCK) {
                return 0;
            }
            return -1;
        }
        for (ssize_t i = 0; i < n; i++) {
            char c = chunk[i];
            if (c == '\0') {
                return -1;
            }
            if (c == '\n') {
                if (!accept_line(a)) {
                    return -1;
                }
                a->line_len = 0;
            } else {
                if (a->line_len + 1u >= sizeof a->line) {
                    return -1;
                }
                a->line[a->line_len++] = c;
            }
        }
    }
}

/* -- non-blocking flush and event loop -- */

/* Returns 1 when the socket would block (retry on POLLOUT), 0 on success, -1 on error. */
static int flush_display(struct app *a)
{
    if (a->display == NULL) {
        return 0;
    }
    for (;;) {
        /* libwayland returns the byte count flushed (>= 0) or -1 on error. */
        if (wl_display_flush(a->display) >= 0) {
            if (a->pending_lut_fd >= 0) {
                close(a->pending_lut_fd);
                a->pending_lut_fd = -1;
            }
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

static int run_app(struct app *a)
{
    while (!a->done && !g_stop) {
        uint64_t now = now_ms();
        uint64_t next = UINT64_MAX;
        if (a->handshake_deadline_ms != 0 && a->handshake_deadline_ms < next) {
            next = a->handshake_deadline_ms;
        }
        if (a->retry_at_ms != 0 && a->retry_at_ms < next) {
            next = a->retry_at_ms;
        }
        if (a->apply_deadline_ms != 0 && a->apply_deadline_ms < next) {
            next = a->apply_deadline_ms;
        }
        int timeout = -1;
        if (next != UINT64_MAX) {
            if (next <= now) {
                timeout = 0;
            } else {
                uint64_t delta = next - now;
                timeout = delta > (uint64_t)INT_MAX ? INT_MAX : (int)delta;
            }
        }

        bool reading = false;
        for (;;) {
            if (wl_display_prepare_read(a->display) == 0) {
                reading = true;
                break;
            }
            if (wl_display_dispatch_pending(a->display) < 0) {
                handle_wl_error(a);
                break;
            }
            if (a->done) {
                break;
            }
        }
        if (a->done) {
            break;
        }
        if (reading) {
            int f = flush_display(a);
            if (f < 0) {
                wl_display_cancel_read(a->display);
                handle_wl_error(a);
                break;
            }
            a->need_flush = (f == 1);
        }

        struct pollfd fds[2];
        nfds_t nfds = 0;
        fds[nfds].fd = STDIN_FILENO;
        fds[nfds].events = POLLIN;
        fds[nfds].revents = 0;
        nfds++;
        int wl_index = -1;
        if (reading) {
            wl_index = (int)nfds;
            fds[nfds].fd = wl_display_get_fd(a->display);
            fds[nfds].events = POLLIN | (a->need_flush ? POLLOUT : 0);
            fds[nfds].revents = 0;
            nfds++;
        }

        int r = poll(fds, nfds, timeout);
        if (r < 0) {
            int saved = errno;
            if (reading) {
                wl_display_cancel_read(a->display);
            }
            if (saved == EINTR) {
                continue;
            }
            fail_app(a, "disconnected", 1);
            break;
        }
        if (reading) {
            short rev = wl_index >= 0 ? fds[wl_index].revents : 0;
            if (rev & (POLLIN | POLLERR | POLLHUP)) {
                if (wl_display_read_events(a->display) < 0) {
                    handle_wl_error(a);
                    break;
                }
            } else {
                wl_display_cancel_read(a->display);
            }
        }
        if (a->done || g_stop) {
            break;
        }

        if (r > 0) {
            short srev = fds[0].revents;
            if (srev & (POLLIN | POLLHUP | POLLERR | POLLNVAL)) {
                int s = handle_stdin(a);
                if (s < 0) {
                    fail_app(a, "input", 1);
                } else if (s > 0) {
                    /* EOF: restore and leave without submitting buffered data. */
                    a->done = true;
                    a->exit_code = 0;
                    break;
                }
            }
        }
        if (a->done) {
            break;
        }

        if (wl_display_dispatch_pending(a->display) < 0) {
            handle_wl_error(a);
            break;
        }
        if (a->done || g_stop) {
            break;
        }

        now = now_ms();
        if (a->retry_at_ms != 0 && now >= a->retry_at_ms) {
            a->retry_at_ms = 0;
            if (a->phase == PH_RETRY_WAIT) {
                request_control(a);
            }
        }
        if (a->done) {
            break;
        }
        if (a->phase != PH_READY && a->handshake_deadline_ms != 0 &&
            now >= a->handshake_deadline_ms) {
            fail_app(a, "disconnected", 1);
            break;
        }
        if (a->phase == PH_READY && a->inflight && a->apply_deadline_ms != 0 &&
            now >= a->apply_deadline_ms) {
            fail_app(a, "disconnected", 1);
            break;
        }
        if (a->phase == PH_READY && !a->inflight) {
            maybe_send_update(a);
        }
        if (a->done) {
            break;
        }

        int f = flush_display(a);
        if (f < 0) {
            handle_wl_error(a);
            break;
        }
        a->need_flush = (f == 1);
    }
    if (!a->done) {
        /* SIGTERM/SIGINT/SIGHUP: restore quietly. */
        a->done = true;
        a->exit_code = 0;
    }
    return a->exit_code;
}

static void flush_for_cleanup(struct app *a)
{
    if (a->display == NULL) {
        return;
    }
    uint64_t deadline = now_ms() + CLEANUP_FLUSH_MS;
    for (;;) {
        if (wl_display_flush(a->display) >= 0) {
            break;
        }
        if (errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR) {
            break;
        }
        uint64_t now = now_ms();
        if (now >= deadline) {
            break;
        }
        struct pollfd pfd = { .fd = wl_display_get_fd(a->display), .events = POLLOUT };
        int r = poll(&pfd, 1, (int)(deadline - now));
        if (r < 0 && errno == EINTR) {
            continue;
        }
        if (r <= 0 || (pfd.revents & (POLLERR | POLLHUP | POLLNVAL))) {
            break;
        }
    }
}

static void cleanup(struct app *a)
{
    if (a->display != NULL) {
        if (a->control != NULL) {
            zwlr_gamma_control_v1_destroy(a->control);
            a->control = NULL;
        }
        release_non_targets(a);
        if (a->target != NULL && a->target->proxy != NULL && !a->target->removed) {
            release_binding(a->target);
        }
        if (a->manager != NULL) {
            zwlr_gamma_control_manager_v1_destroy(a->manager);
            a->manager = NULL;
        }
        if (a->registry != NULL) {
            wl_registry_destroy(a->registry);
            a->registry = NULL;
        }
        if (a->sync_cb != NULL) {
            wl_callback_destroy(a->sync_cb);
            a->sync_cb = NULL;
        }
        flush_for_cleanup(a);
        wl_display_disconnect(a->display);
        a->display = NULL;
    }
    if (a->pending_lut_fd >= 0) {
        close(a->pending_lut_fd);
        a->pending_lut_fd = -1;
    }
}

static int run_output(struct app *a, const char *output_name)
{
    a->pending_lut_fd = -1;
    (void)snprintf(a->output_name, sizeof a->output_name, "%s", output_name);
    a->display = wl_display_connect(NULL);
    if (a->display == NULL) {
        fail_app(a, "disconnected", 1);
        cleanup(a);
        return a->exit_code;
    }
    a->phase = PH_GLOBALS;
    a->handshake_deadline_ms = now_ms() + HANDSHAKE_TIMEOUT_MS;
    a->registry = wl_display_get_registry(a->display);
    wl_registry_add_listener(a->registry, &registry_listener, a);
    start_sync(a, SYNC_GLOBALS);
    int code = run_app(a);
    cleanup(a);
    return code;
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
    static struct app app;

    install_signals();
    int flags = fcntl(STDOUT_FILENO, F_GETFL);
    if (flags < 0 || fcntl(STDOUT_FILENO, F_SETFL, flags | O_NONBLOCK) < 0) {
        return 1;
    }

    if (argc >= 2 && strcmp(argv[1], "--curve") == 0) {
        if (argc != 6) {
            return fail_input();
        }
        return run_curve(argv[2], argv[3], argv[4], argv[5]);
    }

    if (argc != 3 || strcmp(argv[1], "--output") != 0 || !valid_output_name(argv[2])) {
        return fail_input();
    }
    if (!gate_ok()) {
        return fail_input();
    }
    int in_flags = fcntl(STDIN_FILENO, F_GETFL);
    if (in_flags < 0 || fcntl(STDIN_FILENO, F_SETFL, in_flags | O_NONBLOCK) < 0) {
        return fail_input();
    }
    return run_output(&app, argv[2]);
}
