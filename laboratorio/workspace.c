/* ananta-workspace: single-use ext_workspace_manager_v1 helper for Jay.
 *
 * Invocation contract:
 *   - JAY_SHELL_SESSION must be exactly "1".
 *   - ANANTA_WORKSPACE_HELPER must be an absolute path whose realpath is this
 *     executable (/proc/self/exe).
 *   - "--output NAME --space 1..10" (either order) activates workspace NAMEd
 *     "1".."10" on the wl_output whose wl_output.name is NAME, creating and
 *     activating it on that output if absent.
 *   - Never moves a workspace from another output; refuses with "other-output"
 *     if the requested name already belongs to a different workspace group.
 *
 * Output is a single JSON line on stdout:
 *   {"ok":true}
 *   {"ok":false,"reason":"input|unsupported|output|other-output|unavailable|timeout|disconnected"}
 * Exit code is 0 on ok, 1 on any failure. Total runtime is bounded to 3s.
 */
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif

#include <errno.h>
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
#include "ext-workspace-v1-client-protocol.h"

enum {
    TOTAL_TIMEOUT_MS = 3000,
    STDOUT_TIMEOUT_MS = 500,
    CLEANUP_FLUSH_MS = 100,
    MAX_OUTPUT_NAME = 256,
    MAX_SPACE_NAME = 16,
    MAX_OUTPUTS = 128,
    MAX_GROUPS = 256,
    MAX_WORKSPACES = 1024
};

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

static void write_json_line(const char *data, size_t len)
{
    size_t off = 0;
    uint64_t deadline = now_ms() + STDOUT_TIMEOUT_MS;
    while (off < len) {
        uint64_t now = now_ms();
        if (now >= deadline) {
            return;
        }
        uint64_t left = deadline - now;
        int wait_ms = left > STDOUT_TIMEOUT_MS ? STDOUT_TIMEOUT_MS : (int)left;
        struct pollfd pfd = { .fd = STDOUT_FILENO, .events = POLLOUT, .revents = 0 };
        int r = poll(&pfd, 1, wait_ms);
        if (r < 0) {
            if (errno == EINTR) {
                continue;
            }
            return;
        }
        if (r == 0 || (pfd.revents & (POLLERR | POLLHUP | POLLNVAL))) {
            return;
        }
        ssize_t n = write(STDOUT_FILENO, data + off, len - off);
        if (n > 0) {
            off += (size_t)n;
            continue;
        }
        if (n < 0 && (errno == EINTR || errno == EAGAIN || errno == EWOULDBLOCK)) {
            continue;
        }
        return;
    }
}

static void emit_ok(void)
{
    static const char msg[] = "{\"ok\":true}\n";
    write_json_line(msg, sizeof msg - 1u);
}

static void emit_error(const char *reason)
{
    char msg[96];
    int n = snprintf(msg, sizeof msg, "{\"ok\":false,\"reason\":\"%s\"}\n", reason);
    if (n > 0 && (size_t)n < sizeof msg) {
        write_json_line(msg, (size_t)n);
    }
}

/* ---------- opt-in gate and CLI validation ---------- */

static bool gate_ok(void)
{
    const char *session = getenv("JAY_SHELL_SESSION");
    if (session == NULL || strcmp(session, "1") != 0) {
        return false;
    }
    const char *configured = getenv("ANANTA_WORKSPACE_HELPER");
    if (configured == NULL || configured[0] != '/') {
        return false;
    }
    char self[PATH_MAX];
    if (realpath("/proc/self/exe", self) == NULL) {
        return false;
    }
    char resolved[PATH_MAX];
    if (realpath(configured, resolved) == NULL) {
        return false;
    }
    return strcmp(self, resolved) == 0;
}

static bool valid_output_name(const char *name)
{
    if (name == NULL) {
        return false;
    }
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

static bool valid_space_name(const char *space)
{
    if (space == NULL) {
        return false;
    }
    if (strcmp(space, "10") == 0) {
        return true;
    }
    return space[0] >= '1' && space[0] <= '9' && space[1] == '\0';
}

static bool parse_args(int argc, char **argv, const char **output_out, const char **space_out)
{
    if (argc != 5) {
        return false;
    }
    const char *output = NULL;
    const char *space = NULL;
    for (int i = 1; i < argc; i += 2) {
        if (strcmp(argv[i], "--output") == 0) {
            if (output != NULL) {
                return false;
            }
            output = argv[i + 1];
        } else if (strcmp(argv[i], "--space") == 0) {
            if (space != NULL) {
                return false;
            }
            space = argv[i + 1];
        } else {
            return false;
        }
    }
    if (!valid_output_name(output) || !valid_space_name(space)) {
        return false;
    }
    *output_out = output;
    *space_out = space;
    return true;
}

/* ---------- Wayland client state ---------- */

enum phase {
    PH_GLOBALS = 0,
    PH_OUTPUTS,
    PH_SNAPSHOT,
    PH_CREATING,
    PH_ACTIVATING
};

enum sync_purpose {
    SYNC_NONE = 0,
    SYNC_GLOBALS,
    SYNC_OUTPUTS,
    SYNC_CREATE,
    SYNC_ACTIVATE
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

struct ws_group {
    struct app *app;
    struct ext_workspace_group_handle_v1 *proxy;
    uint32_t capabilities;
    bool has_target_output;
    bool removed;
    struct ws_group *next;
};

struct ws_item {
    struct app *app;
    struct ext_workspace_handle_v1 *proxy;
    struct ws_group *group;
    char name[MAX_SPACE_NAME];
    bool has_name;
    bool name_too_long;
    uint32_t state;
    uint32_t capabilities;
    bool removed;
    struct ws_item *next;
};

struct app {
    struct wl_display *display;
    struct wl_registry *registry;
    struct ext_workspace_manager_v1 *manager;
    uint32_t manager_name;
    bool has_manager;
    bool manager_finished;

    struct output_binding outputs[MAX_OUTPUTS];
    size_t output_count;
    struct output_binding *target_output;
    bool saw_old_output;

    struct ws_group *groups;
    size_t group_count;
    struct ws_item *workspaces;
    size_t workspace_count;
    struct ws_item *target_ws;

    char output_name[MAX_OUTPUT_NAME + 1];
    char space_name[MAX_SPACE_NAME];

    struct wl_callback *sync_cb;
    enum sync_purpose sync_purpose;
    enum phase phase;

    bool batch_dirty;
    bool create_synced;
    bool activate_synced;
    bool was_already_active;
    bool need_flush;
    uint64_t deadline_ms;

    bool done;
    bool timed_out;
    int exit_code;
};

static void succeed(struct app *a)
{
    if (a->done) {
        return;
    }
    emit_ok();
    a->done = true;
    a->exit_code = 0;
}

static void fail(struct app *a, const char *reason)
{
    if (a->done) {
        return;
    }
    if (strcmp(reason, "timeout") == 0) {
        a->timed_out = true;
    }
    emit_error(reason);
    a->done = true;
    a->exit_code = 1;
}

static void release_output(struct output_binding *b)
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

static struct ws_group *find_target_group(struct app *a)
{
    if (a->target_output == NULL || a->target_output->removed || a->target_output->proxy == NULL) {
        return NULL;
    }
    for (struct ws_group *g = a->groups; g != NULL; g = g->next) {
        if (!g->removed && g->has_target_output && g->proxy != NULL) {
            return g;
        }
    }
    return NULL;
}

static bool ws_matches_target_name(const struct app *a, const struct ws_item *ws)
{
    return !ws->removed && ws->has_name && !ws->name_too_long &&
           strcmp(ws->name, a->space_name) == 0;
}

static void classify_matching_workspaces(struct app *a, struct ws_group *tg,
                                         struct ws_item **on_target,
                                         struct ws_item **on_other,
                                         struct ws_item **unassigned)
{
    *on_target = NULL;
    *on_other = NULL;
    *unassigned = NULL;
    for (struct ws_item *ws = a->workspaces; ws != NULL; ws = ws->next) {
        if (!ws_matches_target_name(a, ws)) {
            continue;
        }
        if (ws->group == tg) {
            if (*on_target == NULL) {
                *on_target = ws;
            }
        } else if (ws->group != NULL) {
            if (*on_other == NULL) {
                *on_other = ws;
            }
        } else {
            if (*unassigned == NULL) {
                *unassigned = ws;
            }
        }
    }
}

/* ---------- sync callback ---------- */

static void on_globals_ready(struct app *a);
static void on_outputs_ready(struct app *a);
static void on_create_synced(struct app *a);
static void on_activate_synced(struct app *a);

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
    } else if (purpose == SYNC_OUTPUTS) {
        on_outputs_ready(a);
    } else if (purpose == SYNC_CREATE) {
        on_create_synced(a);
    } else if (purpose == SYNC_ACTIVATE) {
        on_activate_synced(a);
    }
}

static const struct wl_callback_listener sync_listener = {
    .done = sync_done
};

static void start_sync(struct app *a, enum sync_purpose purpose)
{
    if (a->sync_cb != NULL) {
        wl_callback_destroy(a->sync_cb);
        a->sync_cb = NULL;
    }
    a->sync_cb = wl_display_sync(a->display);
    if (a->sync_cb == NULL) {
        fail(a, "disconnected");
        return;
    }
    a->sync_purpose = purpose;
    wl_callback_add_listener(a->sync_cb, &sync_listener, a);
    a->need_flush = true;
}

/* ---------- actions ---------- */

static void begin_activate(struct app *a, struct ws_item *ws)
{
    if (a->done || a->manager == NULL || ws == NULL || ws->removed || ws->proxy == NULL) {
        fail(a, "unavailable");
        return;
    }
    bool already_active = (ws->state & EXT_WORKSPACE_HANDLE_V1_STATE_ACTIVE) != 0;
    if ((ws->capabilities & EXT_WORKSPACE_HANDLE_V1_WORKSPACE_CAPABILITIES_ACTIVATE) == 0) {
        if (already_active && a->phase == PH_CREATING) {
            succeed(a);
            return;
        }
        fail(a, "unsupported");
        return;
    }
    a->phase = PH_ACTIVATING;
    a->target_ws = ws;
    a->was_already_active = already_active;
    a->activate_synced = false;
    a->batch_dirty = false;
    ext_workspace_handle_v1_activate(ws->proxy);
    ext_workspace_manager_v1_commit(a->manager);
    a->need_flush = true;
    start_sync(a, SYNC_ACTIVATE);
}

static void begin_create(struct app *a, struct ws_group *tg)
{
    if (a->done || a->manager == NULL || tg == NULL || tg->removed || tg->proxy == NULL) {
        fail(a, "output");
        return;
    }
    if ((tg->capabilities & EXT_WORKSPACE_GROUP_HANDLE_V1_GROUP_CAPABILITIES_CREATE_WORKSPACE) == 0) {
        fail(a, "unsupported");
        return;
    }
    a->phase = PH_CREATING;
    a->create_synced = false;
    a->batch_dirty = false;
    ext_workspace_group_handle_v1_create_workspace(tg->proxy, a->space_name);
    ext_workspace_manager_v1_commit(a->manager);
    a->need_flush = true;
    start_sync(a, SYNC_CREATE);
}

static void evaluate_after_create(struct app *a, bool final_check)
{
    if (a->done) {
        return;
    }
    struct ws_group *tg = find_target_group(a);
    if (tg == NULL) {
        fail(a, "output");
        return;
    }
    struct ws_item *on_target = NULL;
    struct ws_item *on_other = NULL;
    struct ws_item *unassigned = NULL;
    classify_matching_workspaces(a, tg, &on_target, &on_other, &unassigned);
    if (on_target != NULL) {
        begin_activate(a, on_target);
        return;
    }
    if (on_other != NULL) {
        fail(a, "other-output");
        return;
    }
    if (final_check) {
        fail(a, "unavailable");
    }
}

static void evaluate_after_activate(struct app *a, bool final_check)
{
    if (a->done) {
        return;
    }
    struct ws_group *tg = find_target_group(a);
    if (tg == NULL) {
        fail(a, "output");
        return;
    }
    struct ws_item *ws = a->target_ws;
    if (ws == NULL || ws->removed) {
        fail(a, "unavailable");
        return;
    }
    if (ws->group != NULL && ws->group != tg) {
        fail(a, "other-output");
        return;
    }
    if (ws->group != tg) {
        fail(a, "unavailable");
        return;
    }
    if ((ws->state & EXT_WORKSPACE_HANDLE_V1_STATE_ACTIVE) != 0) {
        if (!a->was_already_active || a->activate_synced) {
            succeed(a);
        }
        return;
    }
    if (final_check) {
        fail(a, "unavailable");
    }
}

static void on_create_synced(struct app *a)
{
    if (a->done || a->phase != PH_CREATING) {
        return;
    }
    a->create_synced = true;
    if (a->batch_dirty) {
        return;
    }
    evaluate_after_create(a, true);
}

static void on_activate_synced(struct app *a)
{
    if (a->done || a->phase != PH_ACTIVATING) {
        return;
    }
    a->activate_synced = true;
    if (a->batch_dirty) {
        return;
    }
    evaluate_after_activate(a, true);
}

static void on_manager_done(struct app *a)
{
    a->batch_dirty = false;
    if (a->done) {
        return;
    }
    if (a->phase == PH_SNAPSHOT) {
        struct ws_group *tg = find_target_group(a);
        if (tg == NULL) {
            fail(a, "output");
            return;
        }
        struct ws_item *on_target = NULL;
        struct ws_item *on_other = NULL;
        struct ws_item *unassigned = NULL;
        classify_matching_workspaces(a, tg, &on_target, &on_other, &unassigned);
        if (on_target != NULL) {
            begin_activate(a, on_target);
        } else if (on_other != NULL) {
            fail(a, "other-output");
        } else if (unassigned != NULL) {
            fail(a, "unavailable");
        } else {
            begin_create(a, tg);
        }
    } else if (a->phase == PH_CREATING) {
        evaluate_after_create(a, a->create_synced);
    } else if (a->phase == PH_ACTIVATING) {
        evaluate_after_activate(a, a->activate_synced);
    }
}

/* ---------- ext_workspace_handle_v1 listener ---------- */

static void ws_id(void *data, struct ext_workspace_handle_v1 *handle, const char *id)
{
    (void)data;
    (void)handle;
    (void)id;
}

static void ws_name(void *data, struct ext_workspace_handle_v1 *handle, const char *name)
{
    (void)handle;
    struct ws_item *ws = data;
    if (ws == NULL || ws->removed || name == NULL) {
        return;
    }
    size_t len = strlen(name);
    ws->has_name = true;
    if (len >= sizeof ws->name) {
        ws->name_too_long = true;
        ws->name[0] = '\0';
    } else {
        ws->name_too_long = false;
        memcpy(ws->name, name, len + 1u);
    }
    ws->app->batch_dirty = true;
}

static void ws_coordinates(void *data, struct ext_workspace_handle_v1 *handle,
                           struct wl_array *coordinates)
{
    (void)data;
    (void)handle;
    (void)coordinates;
}

static void ws_state(void *data, struct ext_workspace_handle_v1 *handle, uint32_t state)
{
    (void)handle;
    struct ws_item *ws = data;
    if (ws == NULL || ws->removed) {
        return;
    }
    ws->state = state;
    ws->app->batch_dirty = true;
}

static void ws_capabilities(void *data, struct ext_workspace_handle_v1 *handle, uint32_t caps)
{
    (void)handle;
    struct ws_item *ws = data;
    if (ws == NULL || ws->removed) {
        return;
    }
    ws->capabilities = caps;
    ws->app->batch_dirty = true;
}

static void ws_removed(void *data, struct ext_workspace_handle_v1 *handle)
{
    (void)handle;
    struct ws_item *ws = data;
    if (ws == NULL) {
        return;
    }
    ws->removed = true;
    ws->group = NULL;
    if (ws->proxy != NULL) {
        ext_workspace_handle_v1_destroy(ws->proxy);
        ws->proxy = NULL;
        ws->app->need_flush = true;
    }
    ws->app->batch_dirty = true;
}

static const struct ext_workspace_handle_v1_listener ws_listener = {
    .id = ws_id,
    .name = ws_name,
    .coordinates = ws_coordinates,
    .state = ws_state,
    .capabilities = ws_capabilities,
    .removed = ws_removed
};

/* ---------- ext_workspace_group_handle_v1 listener ---------- */

static void group_capabilities(void *data, struct ext_workspace_group_handle_v1 *group,
                               uint32_t caps)
{
    (void)group;
    struct ws_group *g = data;
    if (g == NULL || g->removed) {
        return;
    }
    g->capabilities = caps;
    g->app->batch_dirty = true;
}

static void group_output_enter(void *data, struct ext_workspace_group_handle_v1 *group,
                               struct wl_output *output)
{
    (void)group;
    struct ws_group *g = data;
    if (g == NULL || g->removed) {
        return;
    }
    if (g->app->target_output != NULL && g->app->target_output->proxy == output) {
        g->has_target_output = true;
    }
    g->app->batch_dirty = true;
}

static void group_output_leave(void *data, struct ext_workspace_group_handle_v1 *group,
                               struct wl_output *output)
{
    (void)group;
    struct ws_group *g = data;
    if (g == NULL || g->removed) {
        return;
    }
    if (g->app->target_output != NULL && g->app->target_output->proxy == output) {
        g->has_target_output = false;
    }
    g->app->batch_dirty = true;
}

static void group_workspace_enter(void *data, struct ext_workspace_group_handle_v1 *group,
                                  struct ext_workspace_handle_v1 *workspace)
{
    (void)group;
    struct ws_group *g = data;
    if (g == NULL || g->removed || workspace == NULL) {
        return;
    }
    struct ws_item *ws = ext_workspace_handle_v1_get_user_data(workspace);
    if (ws != NULL && !ws->removed) {
        ws->group = g;
    }
    g->app->batch_dirty = true;
}

static void group_workspace_leave(void *data, struct ext_workspace_group_handle_v1 *group,
                                  struct ext_workspace_handle_v1 *workspace)
{
    (void)group;
    struct ws_group *g = data;
    if (g == NULL || workspace == NULL) {
        return;
    }
    struct ws_item *ws = ext_workspace_handle_v1_get_user_data(workspace);
    if (ws != NULL && ws->group == g) {
        ws->group = NULL;
    }
    g->app->batch_dirty = true;
}

static void group_removed(void *data, struct ext_workspace_group_handle_v1 *group)
{
    (void)group;
    struct ws_group *g = data;
    if (g == NULL) {
        return;
    }
    struct app *a = g->app;
    g->removed = true;
    g->has_target_output = false;
    for (struct ws_item *ws = a->workspaces; ws != NULL; ws = ws->next) {
        if (ws->group == g) {
            ws->group = NULL;
        }
    }
    if (g->proxy != NULL) {
        ext_workspace_group_handle_v1_destroy(g->proxy);
        g->proxy = NULL;
        a->need_flush = true;
    }
    a->batch_dirty = true;
}

static const struct ext_workspace_group_handle_v1_listener group_listener = {
    .capabilities = group_capabilities,
    .output_enter = group_output_enter,
    .output_leave = group_output_leave,
    .workspace_enter = group_workspace_enter,
    .workspace_leave = group_workspace_leave,
    .removed = group_removed
};

/* ---------- ext_workspace_manager_v1 listener ---------- */

static void manager_workspace_group(void *data, struct ext_workspace_manager_v1 *manager,
                                    struct ext_workspace_group_handle_v1 *group)
{
    (void)manager;
    struct app *a = data;
    if (a->group_count >= MAX_GROUPS) {
        ext_workspace_group_handle_v1_destroy(group);
        a->need_flush = true;
        fail(a, "unavailable");
        return;
    }
    struct ws_group *g = calloc(1, sizeof *g);
    if (g == NULL) {
        ext_workspace_group_handle_v1_destroy(group);
        a->need_flush = true;
        fail(a, "unavailable");
        return;
    }
    g->app = a;
    g->proxy = group;
    g->next = a->groups;
    a->groups = g;
    a->group_count++;
    ext_workspace_group_handle_v1_add_listener(group, &group_listener, g);
    a->batch_dirty = true;
}

static void manager_workspace(void *data, struct ext_workspace_manager_v1 *manager,
                              struct ext_workspace_handle_v1 *workspace)
{
    (void)manager;
    struct app *a = data;
    if (a->workspace_count >= MAX_WORKSPACES) {
        ext_workspace_handle_v1_destroy(workspace);
        a->need_flush = true;
        fail(a, "unavailable");
        return;
    }
    struct ws_item *ws = calloc(1, sizeof *ws);
    if (ws == NULL) {
        ext_workspace_handle_v1_destroy(workspace);
        a->need_flush = true;
        fail(a, "unavailable");
        return;
    }
    ws->app = a;
    ws->proxy = workspace;
    ws->next = a->workspaces;
    a->workspaces = ws;
    a->workspace_count++;
    ext_workspace_handle_v1_add_listener(workspace, &ws_listener, ws);
    a->batch_dirty = true;
}

static void manager_done(void *data, struct ext_workspace_manager_v1 *manager)
{
    (void)manager;
    struct app *a = data;
    on_manager_done(a);
}

static void manager_finished(void *data, struct ext_workspace_manager_v1 *manager)
{
    (void)manager;
    struct app *a = data;
    a->manager_finished = true;
    if (a->manager != NULL) {
        ext_workspace_manager_v1_destroy(a->manager);
        a->manager = NULL;
    }
    if (!a->done) {
        fail(a, "unavailable");
    }
}

static const struct ext_workspace_manager_v1_listener manager_listener = {
    .workspace_group = manager_workspace_group,
    .workspace = manager_workspace,
    .done = manager_done,
    .finished = manager_finished
};

/* ---------- wl_output & wl_registry listeners ---------- */

static void output_geometry(void *data, struct wl_output *wl_output, int32_t x, int32_t y,
                            int32_t physical_width, int32_t physical_height, int32_t subpixel,
                            const char *make, const char *model, int32_t transform)
{
    (void)data; (void)wl_output; (void)x; (void)y;
    (void)physical_width; (void)physical_height; (void)subpixel;
    (void)make; (void)model; (void)transform;
}

static void output_mode(void *data, struct wl_output *wl_output, uint32_t flags,
                        int32_t width, int32_t height, int32_t refresh)
{
    (void)data; (void)wl_output; (void)flags; (void)width; (void)height; (void)refresh;
}

static void output_done(void *data, struct wl_output *wl_output)
{
    (void)data; (void)wl_output;
}

static void output_scale(void *data, struct wl_output *wl_output, int32_t factor)
{
    (void)data; (void)wl_output; (void)factor;
}

static void output_name(void *data, struct wl_output *wl_output, const char *name)
{
    (void)wl_output;
    struct output_binding *b = data;
    struct app *a = b->app;
    if (a->done || b->removed || b->is_target || name == NULL) {
        return;
    }
    if (a->target_output == NULL && strcmp(name, a->output_name) == 0) {
        b->is_target = true;
        a->target_output = b;
    }
}

static void output_description(void *data, struct wl_output *wl_output, const char *description)
{
    (void)data; (void)wl_output; (void)description;
}

static const struct wl_output_listener output_listener = {
    .geometry = output_geometry,
    .mode = output_mode,
    .done = output_done,
    .scale = output_scale,
    .name = output_name,
    .description = output_description
};

static void registry_global(void *data, struct wl_registry *registry, uint32_t name,
                            const char *interface, uint32_t version)
{
    (void)registry;
    struct app *a = data;
    if (a->done || a->phase != PH_GLOBALS) {
        return;
    }
    if (strcmp(interface, ext_workspace_manager_v1_interface.name) == 0) {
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
    if (a->has_manager && a->manager_name == name) {
        a->has_manager = false;
        if (a->phase != PH_GLOBALS) {
            fail(a, "unavailable");
            return;
        }
    }
    for (size_t i = 0; i < a->output_count; i++) {
        struct output_binding *b = &a->outputs[i];
        if (b->global_name != name || b->removed) {
            continue;
        }
        b->removed = true;
        release_output(b);
        if (b->is_target) {
            a->target_output = NULL;
            if (a->phase != PH_GLOBALS) {
                fail(a, "output");
            }
        }
        return;
    }
}

static const struct wl_registry_listener registry_listener = {
    .global = registry_global,
    .global_remove = registry_global_remove
};

/* ---------- handshake transitions ---------- */

static void on_globals_ready(struct app *a)
{
    if (a->done) {
        return;
    }
    if (!a->has_manager) {
        fail(a, "unsupported");
        return;
    }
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
        if (b->proxy == NULL) {
            fail(a, "disconnected");
            return;
        }
        wl_output_add_listener(b->proxy, &output_listener, b);
        if (version < 4u) {
            a->saw_old_output = true;
        }
        a->need_flush = true;
        live++;
    }
    if (live == 0) {
        fail(a, "output");
        return;
    }
    a->phase = PH_OUTPUTS;
    start_sync(a, SYNC_OUTPUTS);
}

static void on_outputs_ready(struct app *a)
{
    if (a->done) {
        return;
    }
    if (a->target_output == NULL) {
        fail(a, a->saw_old_output ? "unsupported" : "output");
        return;
    }
    a->manager = wl_registry_bind(a->registry, a->manager_name,
                                  &ext_workspace_manager_v1_interface, 1);
    if (a->manager == NULL) {
        fail(a, "disconnected");
        return;
    }
    ext_workspace_manager_v1_add_listener(a->manager, &manager_listener, a);
    a->phase = PH_SNAPSHOT;
    a->batch_dirty = false;
    a->need_flush = true;
}

/* ---------- event loop & cleanup ---------- */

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

static void run_loop(struct app *a)
{
    while (!a->done && !g_stop) {
        while (wl_display_prepare_read(a->display) != 0) {
            if (wl_display_dispatch_pending(a->display) < 0) {
                fail(a, "disconnected");
                break;
            }
            if (a->done || g_stop) {
                break;
            }
        }
        if (a->done || g_stop) {
            break;
        }
        int f = flush_display(a);
        if (f < 0) {
            wl_display_cancel_read(a->display);
            fail(a, "disconnected");
            break;
        }
        a->need_flush = (f == 1);

        uint64_t now = now_ms();
        if (now >= a->deadline_ms) {
            wl_display_cancel_read(a->display);
            fail(a, "timeout");
            break;
        }
        uint64_t left = a->deadline_ms - now;
        int wait_ms = left > (uint64_t)INT_MAX ? INT_MAX : (int)left;

        struct pollfd pfd = {
            .fd = wl_display_get_fd(a->display),
            .events = (short)(POLLIN | (a->need_flush ? POLLOUT : 0)),
            .revents = 0
        };
        int r = poll(&pfd, 1, wait_ms);
        if (r < 0) {
            int saved = errno;
            wl_display_cancel_read(a->display);
            if (saved == EINTR) {
                continue;
            }
            fail(a, "disconnected");
            break;
        }
        if (r == 0) {
            wl_display_cancel_read(a->display);
            if (now_ms() >= a->deadline_ms) {
                fail(a, "timeout");
                break;
            }
            continue;
        }
        if (pfd.revents & POLLNVAL) {
            wl_display_cancel_read(a->display);
            fail(a, "disconnected");
            break;
        }
        if (pfd.revents & (POLLIN | POLLERR | POLLHUP)) {
            if (wl_display_read_events(a->display) < 0) {
                fail(a, "disconnected");
                break;
            }
            if (wl_display_dispatch_pending(a->display) < 0) {
                fail(a, "disconnected");
                break;
            }
        } else {
            wl_display_cancel_read(a->display);
        }
    }
    if (!a->done) {
        fail(a, "disconnected");
    }
}

static void flush_for_cleanup(struct app *a)
{
    if (a->display == NULL || a->timed_out || wl_display_get_error(a->display) != 0) {
        return;
    }
    uint64_t now = now_ms();
    if (now >= a->deadline_ms) {
        return;
    }
    uint64_t cap = now + CLEANUP_FLUSH_MS;
    uint64_t deadline = cap < a->deadline_ms ? cap : a->deadline_ms;
    for (;;) {
        if (wl_display_flush(a->display) >= 0) {
            return;
        }
        if (errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR) {
            return;
        }
        now = now_ms();
        if (now >= deadline) {
            return;
        }
        struct pollfd pfd = {
            .fd = wl_display_get_fd(a->display),
            .events = POLLOUT,
            .revents = 0
        };
        int r = poll(&pfd, 1, (int)(deadline - now));
        if (r < 0 && errno == EINTR) {
            continue;
        }
        if (r <= 0 || (pfd.revents & (POLLERR | POLLHUP | POLLNVAL))) {
            return;
        }
    }
}

static void cleanup(struct app *a)
{
    if (a->display != NULL) {
        bool healthy = !a->timed_out && wl_display_get_error(a->display) == 0;
        for (struct ws_item *ws = a->workspaces; ws != NULL; ws = ws->next) {
            if (ws->proxy != NULL) {
                ext_workspace_handle_v1_destroy(ws->proxy);
                ws->proxy = NULL;
            }
        }
        for (struct ws_group *g = a->groups; g != NULL; g = g->next) {
            if (g->proxy != NULL) {
                ext_workspace_group_handle_v1_destroy(g->proxy);
                g->proxy = NULL;
            }
        }
        if (a->manager != NULL) {
            if (healthy && !a->manager_finished) {
                ext_workspace_manager_v1_stop(a->manager);
            }
            ext_workspace_manager_v1_destroy(a->manager);
            a->manager = NULL;
        }
        for (size_t i = 0; i < a->output_count; i++) {
            release_output(&a->outputs[i]);
        }
        if (a->sync_cb != NULL) {
            wl_callback_destroy(a->sync_cb);
            a->sync_cb = NULL;
        }
        if (a->registry != NULL) {
            wl_registry_destroy(a->registry);
            a->registry = NULL;
        }
        flush_for_cleanup(a);
        wl_display_disconnect(a->display);
        a->display = NULL;
    }

    struct ws_item *ws = a->workspaces;
    while (ws != NULL) {
        struct ws_item *next = ws->next;
        free(ws);
        ws = next;
    }
    a->workspaces = NULL;

    struct ws_group *g = a->groups;
    while (g != NULL) {
        struct ws_group *next = g->next;
        free(g);
        g = next;
    }
    a->groups = NULL;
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
    install_signals();

    const char *output_arg = NULL;
    const char *space_arg = NULL;
    if (!parse_args(argc, argv, &output_arg, &space_arg) || !gate_ok()) {
        emit_error("input");
        return 1;
    }

    struct app app;
    memset(&app, 0, sizeof app);
    app.deadline_ms = now_ms() + TOTAL_TIMEOUT_MS;
    (void)snprintf(app.output_name, sizeof app.output_name, "%s", output_arg);
    (void)snprintf(app.space_name, sizeof app.space_name, "%s", space_arg);

    app.display = wl_display_connect(NULL);
    if (app.display == NULL) {
        fail(&app, "disconnected");
        return app.exit_code;
    }
    app.phase = PH_GLOBALS;
    app.registry = wl_display_get_registry(app.display);
    if (app.registry == NULL) {
        fail(&app, "disconnected");
        cleanup(&app);
        return app.exit_code;
    }
    wl_registry_add_listener(app.registry, &registry_listener, &app);
    start_sync(&app, SYNC_GLOBALS);
    run_loop(&app);
    cleanup(&app);
    return app.exit_code;
}
