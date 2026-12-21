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

# Each row has the same order as the screen. Jay is a second compositor, opt in.
FEATURES = {
    "base": ("Ananta e Hyprland", "Quickshell, Qt, portais XDG, bloqueio e serviços da sessão."),
    "media": ("Música e vídeo", "Som, visualizador e papéis de parede animados."),
    "capture": ("Captura e gravação", "Recorte congelado, anotações e gravação de tela."),
    "display": ("Telas e histórico", "Brilho, luz noturna e histórico da área de transferência."),
    "desktop": ("Integrações", "Cores do fundo, carteira, Polkit, QR, rede, bateria e Bluetooth."),
    "jay": ("Prévia com Jay (legado)", "Suporte descontinuado em remoção; o Hyprland é o ambiente principal."),
}
DEFAULT = frozenset(FEATURES) - {"jay"}

# Native package names, not executable names. Libraries are often split differently.
BUNDLES = {
    "aerynos": (
        "python quickshell hyprland hyprlock git systemd dbus qt6-declarative qt6-wayland qt6-svg qt6-imageformats xdg-utils "
        "xdg-desktop-portal xdg-desktop-portal-hyprland xdg-desktop-portal-gtk xdg-user-dirs",
        "ffmpeg qt6-multimedia pipewire wireplumber",
        "grim wf-recorder wl-clipboard-rs imagemagick cairo",
        "ddcutil brightnessctl clang glibc-devel pkgconf wayland-devel wayland-protocols-devel wl-clipboard-rs",
        "matugen qrencode curl networkmanager bluez upower polkit python-pygobject kf6-kwallet kwallet-pam polkit-kde-agent",
        "jay libpng-devel clang glibc-devel pkgconf wayland-devel wayland-protocols-devel",
    ),
    "arch": (
        "python quickshell hyprland hyprlock git systemd dbus qt6-declarative qt6-wayland qt6-svg qt6-imageformats xdg-utils "
        "xdg-desktop-portal xdg-desktop-portal-hyprland xdg-desktop-portal-gtk xdg-user-dirs",
        "ffmpeg qt6-multimedia pipewire pipewire-audio wireplumber",
        "grim wf-recorder wl-clipboard imagemagick cairo",
        "ddcutil brightnessctl gcc pkgconf wayland wayland-protocols wl-clipboard",
        "matugen qrencode curl networkmanager bluez upower polkit python-gobject kwallet kwallet-pam polkit-kde-agent",
        "jay libpng gcc pkgconf wayland wayland-protocols",
    ),
    "fedora": (
        "python3 quickshell hyprland hyprlock git systemd dbus-daemon qt6-qtdeclarative qt6-qtwayland qt6-qtsvg qt6-qtimageformats xdg-utils "
        "xdg-desktop-portal xdg-desktop-portal-gtk xdg-user-dirs",
        "ffmpeg-free qt6-qtmultimedia pipewire pipewire-utils wireplumber",
        "grim wf-recorder wl-clipboard ImageMagick cairo",
        "ddcutil brightnessctl gcc glibc-devel pkgconf-pkg-config wayland-devel wayland-protocols-devel wl-clipboard",
        "matugen qrencode curl NetworkManager bluez upower polkit python3-gobject "
        "xdg-desktop-portal-hyprland kf6-kwallet pam-kwallet polkit-kde",
        "jay libpng-devel gcc glibc-devel pkgconf-pkg-config wayland-devel wayland-protocols-devel",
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
        "xdg-desktop-portal-hyprland polkit-kde-agent-1 libpam-kwallet5",
        "jay libpng-dev gcc libc6-dev pkgconf libwayland-bin libwayland-dev wayland-protocols",
    ),
    "nixos": (
        "python3 quickshell hyprland hyprlock git systemd dbus qt6.qtdeclarative qt6.qtwayland qt6.qtsvg qt6.qtimageformats xdg-utils "
        "xdg-desktop-portal xdg-desktop-portal-hyprland xdg-desktop-portal-gtk xdg-user-dirs",
        "ffmpeg-full qt6.qtmultimedia pipewire wireplumber",
        "grim wf-recorder wl-clipboard imagemagick cairo",
        "ddcutil brightnessctl gcc pkg-config wayland wayland.dev wayland-protocols wl-clipboard",
        "matugen qrencode curl networkmanager bluez upower polkit "
        "kdePackages.kwallet kdePackages.kwallet-pam kdePackages.polkit-kde-agent-1",
        "jay libpng.dev gcc pkg-config wayland wayland.dev wayland-protocols",
    ),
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
    "ubuntu": {"quickshell", "matugen", "jay", "xdg-desktop-portal-hyprland", "libpam-kwallet5"},
    "fedora": {"hyprland", "hyprlock", "jay", "xdg-desktop-portal-hyprland"},
    "arch": {"jay"},
}
PROVIDERS = {"quickshell": "qs", "hyprland": "Hyprland", "hyprlock": "hyprlock", "jay": "jay",
             "matugen": "matugen", "ffmpeg-free": "ffmpeg", "curl": "curl"}
DISTRO_ALIASES = {"endeavouros": "arch", "cachyos": "arch", "manjaro": "arch", "garuda": "arch",
                  "aeryn": "aerynos"}
MANAGER_PROBES = (("moss", "aerynos"), ("pacman", "arch"), ("dnf", "fedora"), ("apt-get", "ubuntu"))


class InstallError(RuntimeError):
    pass


def distro():
    try:
        info = platform.freedesktop_os_release()
    except OSError:
        info = {}
    value = str(info.get("ID", "")).strip().lower()
    value = DISTRO_ALIASES.get(value, value)
    if value in MANAGERS:
        return value
    for candidate in str(info.get("ID_LIKE", "")).lower().split():
        candidate = DISTRO_ALIASES.get(candidate, candidate)
        if candidate in MANAGERS:
            return candidate
    for executable, os_id in MANAGER_PROBES:
        if binaries.resolve(executable):
            return os_id
    return value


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


def _extra_candidates(os_id):
    candidates = GAPS.get(os_id, set())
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


def _programs():
    report = dependencies.check()
    present = {r["id"] for r in report["requirements"] if r["status"] == "ok"}
    if binaries.resolve_jay():
        present.add("jay")
    return present


@dataclass(frozen=True)
class Inventory:
    os_id: str
    present: frozenset
    unavailable: frozenset
    programs: frozenset

    @classmethod
    def scan(cls):
        os_id = distro()
        known = os_id in MANAGERS and os_id != "nixos"
        present = installed(os_id) if known else set()
        programs = _programs()
        present.update(pkg for pkg, exe in PROVIDERS.items() if exe in programs)
        unavailable = GAPS.get(os_id, set()) - _extra_candidates(os_id) - present
        return cls(os_id, frozenset(present), frozenset(unavailable), frozenset(programs))

    @property
    def name(self):
        return MANAGERS[self.os_id][0] if self.os_id in MANAGERS else "Linux"

    def packages(self, groups):
        rows = BUNDLES.get(self.os_id, ())
        return tuple(dict.fromkeys(p for name, row in zip(FEATURES, rows) if name in groups for p in row.split()))

    def plan(self, groups):
        groups = set(groups) | {"base"}
        wanted = self.packages(groups)
        unknown = [p for p in wanted if p in self.unavailable]
        needed = [p for p in wanted if p not in self.present and p not in self.unavailable]
        manager = MANAGERS.get(self.os_id, ("", "", ()))[1].split()
        blockers = [p for p in unknown if p in self.packages({"base", "jay"})]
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
    "jay": ("cc", "pkg-config", "wayland-scanner"),
}


def verify_runtime(groups):
    groups = set(groups)
    report = dependencies.check()
    missing = set(report["missingEssential"])
    if "jay" in groups:
        missing.update(dependencies.check("jay")["missingEssential"])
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
