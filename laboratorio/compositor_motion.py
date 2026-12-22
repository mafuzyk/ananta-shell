"""Pure native motion presets for Niri and MangoWC."""
from __future__ import annotations

PRESET_IDS = ("ananta", "snappy", "gentle", "reduced")

NIRI_PRESETS = {
    "ananta": (
        ("workspace-switch", ("duration-ms 340", 'curve "cubic-bezier" 0.38 1.21 0.22 1')),
        ("window-open", ("duration-ms 240", 'curve "cubic-bezier" 0.38 1.21 0.22 1')),
        ("window-close", ("duration-ms 180", 'curve "cubic-bezier" 0.3 0 0.8 0.15')),
        ("horizontal-view-movement", ("spring damping-ratio=0.868 stiffness=340 epsilon=0.0001",)),
        ("window-movement", ("spring damping-ratio=0.868 stiffness=340 epsilon=0.0001",)),
        ("window-resize", ("spring damping-ratio=0.868 stiffness=340 epsilon=0.0001",)),
        ("overview-open-close", ("duration-ms 300", 'curve "cubic-bezier" 0.38 1.21 0.22 1')),
        ("screenshot-ui-open", ("duration-ms 190", 'curve "cubic-bezier" 0.34 0.8 0.34 1')),
        ("config-notification-open-close", ("duration-ms 220", 'curve "cubic-bezier" 0.05 0.7 0.1 1')),
        ("exit-confirmation-open-close", ("duration-ms 160", 'curve "cubic-bezier" 0.3 0 0.8 0.15')),
        ("recent-windows-close", ("duration-ms 140", 'curve "cubic-bezier" 0.3 0 0.8 0.15')),
    ),
    "snappy": (
        ("workspace-switch", ("duration-ms 220", 'curve "cubic-bezier" 0.38 1.21 0.22 1')),
        ("window-open", ("duration-ms 170", 'curve "cubic-bezier" 0.38 1.21 0.22 1')),
        ("window-close", ("duration-ms 130", 'curve "cubic-bezier" 0.3 0 0.8 0.15')),
        ("horizontal-view-movement", ("spring damping-ratio=0.906 stiffness=440 epsilon=0.0001",)),
        ("window-movement", ("spring damping-ratio=0.906 stiffness=440 epsilon=0.0001",)),
        ("window-resize", ("spring damping-ratio=0.906 stiffness=440 epsilon=0.0001",)),
        ("overview-open-close", ("duration-ms 200", 'curve "cubic-bezier" 0.38 1.21 0.22 1')),
        ("screenshot-ui-open", ("duration-ms 140", 'curve "cubic-bezier" 0.34 0.8 0.34 1')),
        ("config-notification-open-close", ("duration-ms 160", 'curve "cubic-bezier" 0.05 0.7 0.1 1')),
        ("exit-confirmation-open-close", ("duration-ms 120", 'curve "cubic-bezier" 0.3 0 0.8 0.15')),
        ("recent-windows-close", ("duration-ms 110", 'curve "cubic-bezier" 0.3 0 0.8 0.15')),
    ),
    "gentle": (
        ("workspace-switch", ("duration-ms 420", 'curve "cubic-bezier" 0.05 0.7 0.1 1')),
        ("window-open", ("duration-ms 300", 'curve "cubic-bezier" 0.05 0.7 0.1 1')),
        ("window-close", ("duration-ms 220", 'curve "cubic-bezier" 0.3 0 0.8 0.15')),
        ("horizontal-view-movement", ("spring damping-ratio=0.868 stiffness=260 epsilon=0.0001",)),
        ("window-movement", ("spring damping-ratio=0.868 stiffness=260 epsilon=0.0001",)),
        ("window-resize", ("spring damping-ratio=0.868 stiffness=260 epsilon=0.0001",)),
        ("overview-open-close", ("duration-ms 360", 'curve "cubic-bezier" 0.05 0.7 0.1 1')),
        ("screenshot-ui-open", ("duration-ms 230", 'curve "cubic-bezier" 0.34 0.8 0.34 1')),
        ("config-notification-open-close", ("duration-ms 280", 'curve "cubic-bezier" 0.05 0.7 0.1 1')),
        ("exit-confirmation-open-close", ("duration-ms 190", 'curve "cubic-bezier" 0.3 0 0.8 0.15')),
        ("recent-windows-close", ("duration-ms 170", 'curve "cubic-bezier" 0.3 0 0.8 0.15')),
    ),
    "reduced": (
        ("workspace-switch", ("duration-ms 120", 'curve "cubic-bezier" 0.34 0.8 0.34 1')),
        ("window-open", ("duration-ms 120", 'curve "cubic-bezier" 0.34 0.8 0.34 1')),
        ("window-close", ("duration-ms 100", 'curve "cubic-bezier" 0.34 0.8 0.34 1')),
        ("horizontal-view-movement", ("duration-ms 0", 'curve "linear"')),
        ("window-movement", ("duration-ms 0", 'curve "linear"')),
        ("window-resize", ("duration-ms 0", 'curve "linear"')),
        ("overview-open-close", ("duration-ms 120", 'curve "cubic-bezier" 0.34 0.8 0.34 1')),
        ("screenshot-ui-open", ("duration-ms 120", 'curve "cubic-bezier" 0.34 0.8 0.34 1')),
        ("config-notification-open-close", ("duration-ms 110", 'curve "cubic-bezier" 0.34 0.8 0.34 1')),
        ("exit-confirmation-open-close", ("duration-ms 90", 'curve "cubic-bezier" 0.34 0.8 0.34 1')),
        ("recent-windows-close", ("duration-ms 90", 'curve "cubic-bezier" 0.34 0.8 0.34 1')),
    ),
}

_MANGO_ANANTA = {
    "animations": 1,
    "layer_animations": 1,
    "animation_type_open": "zoom",
    "animation_type_close": "zoom",
    "animation_fade_in": 1,
    "animation_fade_out": 1,
    "tag_animation_direction": 1,
    "zoom_initial_ratio": 0.86,
    "zoom_end_ratio": 1.0,
    "fade_in_begin_opacity": 0.0,
    "fade_out_begin_opacity": 1.0,
    "animation_duration_move": 360,
    "animation_duration_open": 240,
    "animation_duration_tag": 340,
    "animation_duration_close": 180,
    "animation_duration_workspace_overview_open": 220,
    "animation_duration_workspace_overview_close": 160,
    "animation_duration_workspace_overview_move": 360,
    "animation_curve_open": [0.38, 1.21, 0.22, 1],
    "animation_curve_move": [0.32, 0.72, 0, 1],
    "animation_curve_tag": [0.38, 1.21, 0.22, 1],
    "animation_curve_close": [0.3, 0, 0.8, 0.15],
    "animation_curve_focus": [0.34, 0.8, 0.34, 1],
    "animation_curve_opacity_fade_out": [0.3, 0, 0.8, 0.15],
    "animation_curve_opacity_fade_in": [0.34, 0.8, 0.34, 1],
    "animation_curve_workspace_overview_open": [0.05, 0.7, 0.1, 1],
    "animation_curve_workspace_overview_close": [0.3, 0, 0.8, 0.15],
    "animation_curve_workspace_overview_move": [0.32, 0.72, 0, 1],
}

MANGO_PRESETS = {
    "ananta": _MANGO_ANANTA,
    "snappy": {
        **_MANGO_ANANTA,
        "zoom_initial_ratio": 0.90,
        "animation_duration_move": 220,
        "animation_duration_open": 170,
        "animation_duration_tag": 220,
        "animation_duration_close": 130,
        "animation_duration_focus": 0,
        "animation_duration_workspace_overview_open": 160,
        "animation_duration_workspace_overview_close": 120,
        "animation_duration_workspace_overview_move": 220,
        "animation_curve_open": [0.38, 1.21, 0.22, 1],
        "animation_curve_move": [0.32, 0.72, 0, 1],
        "animation_curve_tag": [0.38, 1.21, 0.22, 1],
        "animation_curve_close": [0.3, 0, 0.8, 0.15],
        "animation_curve_focus": [0.34, 0.8, 0.34, 1],
        "animation_curve_opacity_fade_out": [0.3, 0, 0.8, 0.15],
        "animation_curve_opacity_fade_in": [0.34, 0.8, 0.34, 1],
        "animation_curve_workspace_overview_open": [0.05, 0.7, 0.1, 1],
        "animation_curve_workspace_overview_close": [0.3, 0, 0.8, 0.15],
        "animation_curve_workspace_overview_move": [0.32, 0.72, 0, 1],
    },
    "gentle": {
        **_MANGO_ANANTA,
        "zoom_initial_ratio": 0.92,
        "animation_duration_move": 440,
        "animation_duration_open": 300,
        "animation_duration_tag": 420,
        "animation_duration_close": 220,
        "animation_duration_focus": 0,
        "animation_duration_workspace_overview_open": 280,
        "animation_duration_workspace_overview_close": 190,
        "animation_duration_workspace_overview_move": 440,
        "animation_curve_open": [0.05, 0.7, 0.1, 1],
        "animation_curve_move": [0.32, 0.72, 0, 1],
        "animation_curve_tag": [0.05, 0.7, 0.1, 1],
        "animation_curve_close": [0.3, 0, 0.8, 0.15],
        "animation_curve_focus": [0.34, 0.8, 0.34, 1],
        "animation_curve_opacity_fade_out": [0.3, 0, 0.8, 0.15],
        "animation_curve_opacity_fade_in": [0.34, 0.8, 0.34, 1],
        "animation_curve_workspace_overview_open": [0.05, 0.7, 0.1, 1],
        "animation_curve_workspace_overview_close": [0.3, 0, 0.8, 0.15],
        "animation_curve_workspace_overview_move": [0.32, 0.72, 0, 1],
    },
    "reduced": {
        **_MANGO_ANANTA,
        "animation_type_open": "fade",
        "animation_type_close": "fade",
        "zoom_initial_ratio": 1.0,
        "zoom_end_ratio": 1.0,
        "fade_in_begin_opacity": 1.0,
        "fade_out_begin_opacity": 1.0,
        "animation_duration_move": 0,
        "animation_duration_open": 120,
        "animation_duration_tag": 120,
        "animation_duration_close": 100,
        "animation_duration_focus": 0,
        "animation_duration_workspace_overview_open": 120,
        "animation_duration_workspace_overview_close": 90,
        "animation_duration_workspace_overview_move": 0,
        "animation_curve_open": [0.34, 0.8, 0.34, 1],
        "animation_curve_move": [0.34, 0.8, 0.34, 1],
        "animation_curve_tag": [0.34, 0.8, 0.34, 1],
        "animation_curve_close": [0.34, 0.8, 0.34, 1],
        "animation_curve_focus": [0.34, 0.8, 0.34, 1],
        "animation_curve_opacity_fade_out": [0.34, 0.8, 0.34, 1],
        "animation_curve_opacity_fade_in": [0.34, 0.8, 0.34, 1],
        "animation_curve_workspace_overview_open": [0.34, 0.8, 0.34, 1],
        "animation_curve_workspace_overview_close": [0.34, 0.8, 0.34, 1],
        "animation_curve_workspace_overview_move": [0.34, 0.8, 0.34, 1],
    },
}


def _check_preset(preset: object) -> str:
    if not isinstance(preset, str) or preset not in PRESET_IDS:
        raise ValueError("Perfil de movimento inválido.")
    return preset


def niri_motion(preset: str) -> tuple:
    """Return the native Niri motion nodes for a named preset."""
    return NIRI_PRESETS[_check_preset(preset)]


def mango_motion(preset: str) -> dict:
    """Return a shallow copy of the native MangoWC motion values."""
    return dict(MANGO_PRESETS[_check_preset(preset)])
