"""Pure availability planning for isolated guest scenarios."""
from collections.abc import Mapping


BACKENDS = ("hyprland", "niri", "mangowc", "labwc")
SCENARIOS = ("metro", "shortcuts", "default_apps", "updates", "stability")
DISPLAY_SCENARIOS = frozenset(("metro", "shortcuts", "default_apps", "stability"))
GUEST_GATES = ("MAFU_NESTED", "ANANTA_GUEST", "WAYLAND_SOCKET")


def plan(available: Mapping[str, bool], env: Mapping[str, str]) -> list[dict]:
    """Return all backend/scenario availability states without probing the host."""
    rows = []
    for backend in BACKENDS:
        for scenario in SCENARIOS:
            reason = ""
            if not available.get(backend, False):
                reason = "binary"
            elif not available.get("prefix", False):
                reason = "prefix"
            elif scenario in DISPLAY_SCENARIOS and not available.get("display", False):
                reason = "guest"
            elif scenario == "updates" and any(key in env for key in GUEST_GATES):
                reason = "guest"
            elif scenario == "updates" and not available.get("network", False):
                reason = "network"
            rows.append({
                "backend": backend,
                "scenario": scenario,
                "status": "unavailable" if reason else "ok",
                "reason": reason,
            })
    return rows


def summary(rows: list[dict]) -> dict:
    """Count states while retaining a copy of every backend/scenario row."""
    states = [dict(row) for row in rows]
    return {
        "total": len(states),
        "counts": {status: sum(row["status"] == status for row in states)
                   for status in ("ok", "unavailable")},
        "states": states,
    }
