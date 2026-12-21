"""Package selection. Names and commands come from this table, never from the terminal."""
from __future__ import annotations

from dataclasses import dataclass
import os
import platform
import shlex
import subprocess

import binaries
import dependencies
from installer_i18n import tr

# Each row has the same order as the screen.
FEATURES = {
    "base": ("Ananta e Hyprland", "Quickshell, Qt, portais XDG, bloqueio e serviços da sessão."),
    "media": ("Música e vídeo", "Som, visualizador e papéis de parede animados."),
    "capture": ("Captura e gravação", "Recorte congelado, anotações e gravação de tela."),
    "display": ("Telas e histórico", "Brilho, luz noturna e histórico da área de transferência."),
    "desktop": ("Integrações", "Cores do fundo, carteira, Polkit, QR, rede, bateria e Bluetooth."),
}
DEFAULT = frozenset(FEATURES)

# Native package names, not executable names. Libraries are often split differently.
BUNDLES = {
    "aerynos": (
        "python quickshell hyprland hyprlock git systemd dbus qt6-declarative qt6-wayland qt6-svg qt6-imageformats xdg-utils "
        "xdg-desktop-portal xdg-desktop-portal-hyprland xdg-desktop-portal-gtk xdg-user-dirs",
        "ffmpeg qt6-multimedia pipewire wireplumber",
        "grim wf-recorder wl-clipboard-rs imagemagick cairo",
        "ddcutil brightnessctl clang glibc-devel pkgconf wayland-devel wayland-protocols-devel wl-clipboard-rs",
        "matugen qrencode curl networkmanager bluez upower polkit python-pygobject kf6-kwallet kwallet-pam polkit-kde-agent "
        "plasma-integration breeze breeze-icons breeze-gtk-theme",
    ),
    "arch": (
        "python quickshell hyprland hyprlock git systemd dbus qt6-declarative qt6-wayland qt6-svg qt6-imageformats xdg-utils "
        "xdg-desktop-portal xdg-desktop-portal-hyprland xdg-desktop-portal-gtk xdg-user-dirs",
        "ffmpeg qt6-multimedia pipewire pipewire-audio wireplumber",
        "grim wf-recorder wl-clipboard imagemagick cairo",
        "ddcutil brightnessctl gcc pkgconf wayland wayland-protocols wl-clipboard",
        "matugen qrencode curl networkmanager bluez upower polkit python-gobject kwallet kwallet-pam polkit-kde-agent "
        "plasma-integration breeze breeze-icons breeze-gtk",
    ),
    "fedora": (
        "python3 quickshell hyprland hyprlock git systemd dbus-daemon qt6-qtdeclarative qt6-qtwayland qt6-qtsvg qt6-qtimageformats xdg-utils "
        "xdg-desktop-portal xdg-desktop-portal-gtk xdg-user-dirs",
        "ffmpeg-free qt6-qtmultimedia pipewire pipewire-utils wireplumber",
        "grim wf-recorder wl-clipboard ImageMagick cairo",
        "ddcutil brightnessctl gcc glibc-devel pkgconf-pkg-config wayland-devel wayland-protocols-devel wl-clipboard",
        "matugen qrencode curl NetworkManager bluez upower polkit python3-gobject "
        "xdg-desktop-portal-hyprland kf6-kwallet pam-kwallet polkit-kde "
        "plasma-integration plasma-breeze breeze-icon-theme breeze-gtk",
    ),
    "ubuntu": (
        "python3 quickshell hyprland hyprlock git systemd dbus-daemon dbus-user-session libpam-systemd qt6-wayland "
        "libqt6svg6 qt6-image-formats-plugins qml6-module-qtqml qml6-module-qtqml-models qml6-module-qtquick "
        "qml6-module-qtquick-controls qml6-module-qtquick-templates qml6-module-qtquick-effects qml6-module-qtquick-layouts "
        "qml6-module-qtquick-shapes qml6-module-qtquick-window qml6-module-qt-labs-folderlistmodel xdg-utils "
        "xdg-desktop-portal xdg-desktop-portal-gtk xdg-user-dirs",
        "ffmpeg qml6-module-qtmultimedia pipewire pipewire-bin wireplumber",
        "grim wf-recorder wl-clipboard imagemagick libcairo2",
        "ddcutil brightnessctl gcc libc6-dev pkgconf libwayland-bin libwayland-dev wayland-protocols wl-clipboard",
        "matugen qrencode curl network-manager bluez upower polkitd python3-gi "
        "xdg-desktop-portal-hyprland polkit-kde-agent-1 libpam-kwallet5 "
        "plasma-integration breeze breeze-icon-theme breeze-gtk-theme",
    ),
    "nixos": (
        "python3 quickshell hyprland hyprlock git systemd dbus qt6.qtdeclarative qt6.qtwayland qt6.qtsvg qt6.qtimageformats xdg-utils "
        "xdg-desktop-portal xdg-desktop-portal-hyprland xdg-desktop-portal-gtk xdg-user-dirs",
        "ffmpeg-full qt6.qtmultimedia pipewire wireplumber",
        "grim wf-recorder wl-clipboard imagemagick cairo",
        "ddcutil brightnessctl gcc pkg-config wayland wayland.dev wayland-protocols wl-clipboard",
        "matugen qrencode curl networkmanager bluez upower polkit "
        "kdePackages.kwallet kdePackages.kwallet-pam kdePackages.polkit-kde-agent-1 "
        "kdePackages.plasma-integration kdePackages.breeze kdePackages.breeze-icons kdePackages.breeze-gtk",
    ),
}
_HYPRLAND_ONLY = frozenset({"hyprland", "hyprlock", "xdg-desktop-portal-hyprland"})
COMPOSITOR_PACKAGES = {
    "niri": {
        "aerynos": "niri swaylock xdg-desktop-portal-gnome xwayland-satellite xwayland foot",
        "arch": "niri swaylock xdg-desktop-portal-gnome xwayland-satellite xorg-xwayland foot",
        "fedora": "niri swaylock xdg-desktop-portal-gnome xwayland-satellite xorg-x11-server-Xwayland foot",
        "ubuntu": "niri swaylock xdg-desktop-portal-gnome xwayland-satellite xwayland foot",
        "nixos": "niri swaylock xdg-desktop-portal-gnome xwayland-satellite xwayland foot",
    },
    "mangowc": {
        "aerynos": "mangowm swaylock xdg-desktop-portal-wlr xwayland slurp foot",
        "arch": "mangowm swaylock xdg-desktop-portal-wlr xorg-xwayland slurp foot",
        "fedora": "mango swaylock xdg-desktop-portal-wlr xorg-x11-server-Xwayland slurp foot",
        "ubuntu": "mangowm swaylock xdg-desktop-portal-wlr xwayland slurp foot",
        "nixos": "mango swaylock xdg-desktop-portal-wlr xwayland slurp foot",
    },
    "labwc": {
        "aerynos": "labwc swaylock xdg-desktop-portal-wlr xwayland slurp foot",
        "arch": "labwc swaylock xdg-desktop-portal-wlr xorg-xwayland slurp foot",
        "fedora": "labwc labwc-session swaylock xdg-desktop-portal-wlr xorg-x11-server-Xwayland slurp foot",
        "ubuntu": "labwc swaylock xdg-desktop-portal-wlr xwayland slurp foot",
        "nixos": "labwc swaylock xdg-desktop-portal-wlr xwayland slurp foot",
    },
}
COMPOSITOR_GAPS = {
    "ubuntu": {
        "niri": {"niri", "xwayland-satellite"},
        "mangowc": {"mangowm"},
    },
}
MANAGERS = {
    "aerynos": ("aerynOS", "moss pkg add", ("moss", "pkg", "list", "--installed")),
    "arch": ("Arch Linux", "pacman -S --needed", ("pacman", "-Qq")),
    "fedora": ("Fedora", "dnf install", ("rpm", "-qa", "--qf", "%{NAME}\\n")),
    "ubuntu": ("Ubuntu", "apt-get install", ("dpkg-query", "-W", "-f=${db:Status-Abbrev} ${Package}\\n")),
    "nixos": ("NixOS", "", ()),
}
# Only check catalog gaps offline, so opening the installer never refreshes repositories.
GAPS = {
    "ubuntu": {"quickshell", "matugen", "xdg-desktop-portal-hyprland", "libpam-kwallet5"},
    "fedora": {"hyprland", "hyprlock", "xdg-desktop-portal-hyprland"},
}
PROVIDERS = {
    "quickshell": "qs", "hyprland": "Hyprland", "hyprlock": "hyprlock",
    "niri": "niri", "mangowm": "mango", "mango": "mango", "labwc": "labwc",
    "swaylock": "swaylock", "matugen": "matugen", "ffmpeg-free": "ffmpeg", "curl": "curl",
}
DISTRO_ALIASES = {
    "endeavouros": "arch", "cachyos": "arch", "manjaro": "arch", "garuda": "arch",
    "artix": "arch", "arcolinux": "arch", "archcraft": "arch", "archlinux": "arch",
    "aeryn": "aerynos",
    "debian": "ubuntu", "linuxmint": "ubuntu", "pop": "ubuntu",
    "elementary": "ubuntu", "zorin": "ubuntu", "neon": "ubuntu",
    "nobara": "fedora", "bazzite": "fedora", "ultramarine": "fedora",
}
MANAGER_PROBES = (
    ("moss", "aerynos"),
    ("pacman", "arch"),
    ("dnf", "fedora"),
    ("dnf5", "fedora"),
    ("apt-get", "ubuntu"),
    ("nixos-rebuild", "nixos"),
)
COMPOSITORS = {
    "hyprland": {"name": "Hyprland", "status": "supported", "configs": ("hyprland.lua", "hyprland.conf")},
    "niri": {"name": "Niri", "status": "supported", "configs": ("config.kdl",)},
    "mangowc": {"name": "MangoWC", "status": "supported", "configs": ("config.conf",)},
    "labwc": {"name": "labwc", "status": "supported", "configs": ("rc.xml", "autostart")},
}
SUPPORTED_COMPOSITORS = ("hyprland", "niri", "mangowc", "labwc")
DEFAULT_COMPOSITOR = "hyprland"
KEYBOARD_PRESETS = ("br", "br-abnt2", "abnt2", "us", "us-intl", "pt", "es", "de", "fr", "gb", "it", "latam")


class InstallError(RuntimeError):
    pass


def detect_distro():
    try:
        info = platform.freedesktop_os_release()
    except OSError:
        info = {}
    value = str(info.get("ID", "")).strip().lower()
    value = DISTRO_ALIASES.get(value, value)
    if value in MANAGERS:
        return value, "id"
    for candidate in str(info.get("ID_LIKE", "")).lower().split():
        candidate = DISTRO_ALIASES.get(candidate, candidate)
        if candidate in MANAGERS:
            return candidate, "id_like"
    for executable, os_id in MANAGER_PROBES:
        if binaries.resolve(executable):
            return os_id, "manager"
    return value, "unknown"


def distro():
    return detect_distro()[0]


def _normalize_compositor(compositor):
    value = (DEFAULT_COMPOSITOR if compositor is None else compositor).strip().lower()
    if value == "mango":
        return "mangowc"
    if value in SUPPORTED_COMPOSITORS or value == "none":
        return value
    raise ValueError(f"Compositor inválido: {compositor}")


def _gaps_for(os_id, compositor=DEFAULT_COMPOSITOR):
    target = _normalize_compositor(compositor)
    base = set(GAPS.get(os_id, ()))
    if target == "hyprland":
        return base
    if target == "none":
        return base - _HYPRLAND_ONLY
    return (base - _HYPRLAND_ONLY) | set(COMPOSITOR_GAPS.get(os_id, {}).get(target, ()))


def repository_hints(os_id, unavailable, blockers, compositor=DEFAULT_COMPOSITOR):
    target = _normalize_compositor(compositor)
    hints = []
    if os_id == "fedora" and (unavailable or blockers):
        if target == "hyprland":
            hints.append("No Fedora, ative um COPR ou repositório extra para Hyprland e Quickshell (veja ./ananta-hyprland doctor).")
        else:
            hints.append("No Fedora, confira os repositórios extras para o compositor e Quickshell (veja ./ananta-hyprland doctor).")
    elif os_id == "ubuntu" and (unavailable or blockers):
        hints.append("No Ubuntu/Debian, instale Quickshell e Matugen por PPA ou compilação local (veja ./ananta-hyprland doctor).")
    elif os_id == "arch" and (unavailable or blockers):
        hints.append("No Arch, use um auxiliar AUR (yay ou paru) ou os repositórios Chaotic-AUR/CachyOS para os pacotes ausentes.")
    if os_id == "nixos":
        hints.append("No NixOS, use ./install --nix para gerar o módulo de pacotes antes de continuar.")
    if os_id not in MANAGERS:
        hints.append("Confira as dependências e o diagnóstico com ./ananta-hyprland doctor.")
    return hints


def _query(command):
    exe = binaries.resolve(command[0])
    if not exe:
        return ""
    try:
        result = subprocess.run([exe, *command[1:]], stdin=subprocess.DEVNULL, capture_output=True,
                                text=True, errors="replace", timeout=12, cwd="/",
                                env={"PATH": binaries.trusted_path(), "LC_ALL": "C", "HOME": "/nonexistent"})
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout if result.returncode == 0 else ""


def installed(platform_id):
    lines = _query(MANAGERS[platform_id][2]).splitlines()
    if platform_id == "ubuntu":
        packages = set()
        for line in lines:
            parts = line.split()
            if len(parts) > 1 and len(parts[0]) >= 2 and parts[0][1] == "i":
                packages.add(parts[1])
        return packages
    return {line.split()[0] for line in lines if line.strip()}


def _extra_candidates(os_id, compositor=DEFAULT_COMPOSITOR):
    candidates = _gaps_for(os_id, compositor)
    if not candidates:
        return set()
    if os_id == "arch":
        output = _query(("pacman", "-Slq"))
    elif os_id == "fedora":
        output = _query(("dnf", "--cacheonly", "-q", "repoquery", "--available",
                         "--queryformat=%{name}\\n", *sorted(candidates)))
    else:
        output = _query(("apt-cache", "pkgnames"))
    return candidates.intersection(output.split())


def _programs(compositor=DEFAULT_COMPOSITOR):
    target = _normalize_compositor(compositor)
    backend = DEFAULT_COMPOSITOR if target == "none" else target
    report = dependencies.check() if backend == DEFAULT_COMPOSITOR else dependencies.check(backend)
    present = {r["id"] for r in report["requirements"] if r["status"] == "ok"}
    return present


@dataclass(frozen=True)
class Inventory:
    os_id: str
    present: frozenset
    unavailable: frozenset
    programs: frozenset
    detection: str = "id"

    @classmethod
    def scan(cls, compositor=DEFAULT_COMPOSITOR):
        target = _normalize_compositor(compositor)
        os_id, detection = detect_distro()
        known = os_id in MANAGERS and os_id != "nixos"
        present = installed(os_id) if known else set()
        programs = _programs(target)
        present.update(pkg for pkg, exe in PROVIDERS.items() if exe in programs)
        unavailable = _gaps_for(os_id, target) - _extra_candidates(os_id, target) - present
        return cls(os_id, frozenset(present), frozenset(unavailable), frozenset(programs), detection)

    @property
    def name(self):
        return MANAGERS[self.os_id][0] if self.os_id in MANAGERS else "Linux"

    def packages(self, groups, compositor=DEFAULT_COMPOSITOR):
        target = _normalize_compositor(compositor)
        rows = BUNDLES.get(self.os_id, ())
        if not rows:
            return ()
        selected = []
        for name, row in zip(FEATURES, rows):
            if name not in groups:
                continue
            items = row.split()
            if name == "base" and target != "hyprland":
                items = [p for p in items if p not in _HYPRLAND_ONLY]
                if target in COMPOSITOR_PACKAGES:
                    items.extend(COMPOSITOR_PACKAGES[target][self.os_id].split())
            elif name == "desktop" and target != "hyprland":
                items = [p for p in items if p not in _HYPRLAND_ONLY]
            selected.extend(items)
        return tuple(dict.fromkeys(selected))

    def plan(self, groups, compositor=DEFAULT_COMPOSITOR):
        target = _normalize_compositor(compositor)
        groups = set(groups) | {"base"}
        wanted = self.packages(groups, compositor=target)
        unknown = [p for p in wanted if p in self.unavailable]
        needed = [p for p in wanted if p not in self.present and p not in self.unavailable]
        manager = MANAGERS.get(self.os_id, ("", "", ()))[1].split()
        base_pkgs = self.packages({"base"}, compositor=target)
        blockers = [p for p in unknown if p in base_pkgs]
        if not manager:
            needed = []
        command = manager + needed if needed else []
        return {
            "distribution": self.name,
            "features": [f for f in FEATURES if f in groups],
            "packages": list(wanted),
            "missing": needed,
            "unavailable": unknown,
            "blockers": blockers,
            "command": command,
            "os_id": self.os_id,
            "detection": self.detection,
            "compositor": target,
            "hints": repository_hints(self.os_id, unknown, blockers, compositor=target),
        }


def command_text(plan):
    return shlex.join(["sudo", *plan["command"]]) if plan["command"] else ""


def run_packages(plan):
    """Leave the real terminal with sudo and the distro. Do not collect credentials."""
    if plan["blockers"]:
        raise InstallError(tr("Faltam no catálogo local {packages}.").format(packages=", ".join(plan["blockers"])))
    if not plan["command"]:
        return
    sudo = binaries.resolve("sudo")
    manager, *args = plan["command"]
    executable = binaries.resolve(manager)
    if not sudo or not executable:
        raise InstallError(tr("Para instalar os pacotes, disponibilize sudo e {manager}.").format(manager=manager))
    env = dict(os.environ, PATH=binaries.trusted_path())
    result = subprocess.run([sudo, "--", executable, *args], env=env, cwd="/")
    if result.returncode:
        raise InstallError(tr("O gerenciador saiu com código {code}. Confira a mensagem acima.").format(code=result.returncode))


_OPTIONAL_RUNTIME = {
    "base": ("git",),
    "media": ("ffmpeg", "ffprobe", "pw-play"),
    "capture": ("magick", "grim", "wl-copy", "wf-recorder"),
    "display": ("ddcutil", "brightnessctl"),
    "desktop": ("matugen", "qrencode", "curl"),
}


def verify_runtime(groups, compositor=DEFAULT_COMPOSITOR):
    target = _normalize_compositor(compositor)
    groups = set(groups)
    backend = DEFAULT_COMPOSITOR if target == "none" else target
    report = dependencies.check() if backend == DEFAULT_COMPOSITOR else dependencies.check(backend)
    missing = set(report["missingEssential"])
    if target == 'none':
        missing.difference_update({'Hyprland', 'hyprlock'})
    if missing:
        raise InstallError(tr("Ainda falta {tools}. Consulte o diagnóstico.").format(tools=", ".join(sorted(missing))))
    statuses = {item["id"]: item["status"] for item in report["requirements"]}
    warnings = []
    for group, ids in _OPTIONAL_RUNTIME.items():
        if group not in groups:
            continue
        for rid in ids:
            if statuses.get(rid) == "missing":
                warnings.append(rid)
    return warnings
