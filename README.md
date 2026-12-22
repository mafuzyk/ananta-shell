<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/ananta-mark-inverse.svg">
  <img src=".github/assets/ananta-mark.svg" width="132" alt="Ananta’s coiled serpent in halftone">
</picture>

<h1>Ananta Shell</h1>

<p>English · <a href="README.pt-BR.md">Português (Brasil)</a></p>

<p>A Quickshell desktop for Hyprland. Pick a wallpaper, build a layout around it, and save the whole look as a preset.</p>

<p><a href="#install"><strong>Install</strong></a> · <a href="#make-it-yours">Make it yours</a> · <a href="#shortcuts">Shortcuts</a> · <a href="#updates-and-recovery">Updates and recovery</a> · <a href="#roadmap">Roadmap</a></p>

<a href=".github/assets/Ananta-Hyprland-V3.mp4?raw=true">
  <img src=".github/assets/desktop.webp" width="960" alt="Ananta on Hyprland with a live audio visualizer, the radial launcher, a lock screen preview and the style picker">
</a>

<p><sub><a href=".github/assets/Ananta-Hyprland-V3.mp4?raw=true"><strong>Full demo with sound</strong></a> · Hyprland · 1:06 · 1080p MP4 · 19 MB</sub></p>

</div>

**[0.1.0-beta.1](VERSION)** · Hyprland, with experimental support for Niri, MangoWC and labwc.

## Install

You’ll need Git and Python 3.11 or newer. Run these commands as your own user. Use `--plan` to see what’s missing before opening the installer.

```sh
git clone https://github.com/mafuzyk/ananta-shell.git
cd ananta-shell
./install --plan
./install
```

The installer defaults to Brazilian Portuguese on Portuguese-language systems and English elsewhere. Press **F2** to switch languages without losing your selections. To choose a language at startup, run `./install --lang en` or `./install --lang pt`. Use `--lang auto` to follow your system language.

Use **↑ ↓** to move, **Space** to toggle a feature and **Enter** to review the plan. Scroll to the end and press **I** to install, or **Esc** to cancel. Only the system package manager needs elevated privileges.

On the first screen of `./install`, choose **Hyprland, Niri, MangoWC or labwc** with **↑ ↓** and press **Enter**. Automatic selection follows the current desktop and defaults to Hyprland. On the features screen, **C** or **←** reopens the list without losing your selections.

You can also specify a compositor on the command line. For example, `./install --compositor niri --keyboard br-abnt2` installs the compositor and dependencies, backs up existing configuration and adds shortcuts and autostart for your next Niri login. Repeat for `mangowc` (alias `mango`) or `labwc`. The installer leaves the current session running. Use `--no-autostart` to skip configuration.

Run `~/.local/bin/ananta-niri doctor` to check dependencies, `repair` to restore managed entries or `disable` to remove them. Use `ananta-mangowc` or `ananta-labwc` for the other sessions. They share the installation with `~/.local/bin/ananta-hyprland`. Stop any competing panels and notification daemons before starting Ananta. `--local --repair` configures a session without installing packages.

<details>
<summary>Installer preview, distributions and optional packages</summary>

<img src=".github/assets/installer.png" width="860" alt="The terminal installer on aerynOS showing five feature groups and the two packages missing on this machine">

The installer has package lists for aerynOS, Arch Linux, Fedora and Ubuntu. Availability varies by distribution and enabled repositories. If an essential package is missing from the local catalog, the installer stops before the transaction. On NixOS, run `./install --nix` and apply the generated module first.

| From the checkout | What it does |
| --- | --- |
| `./install --minimal` | Start with just the Hyprland essentials selected. |
| `./install --local` | Install only the shell and shortcuts if you already have the dependencies. |
| `./install --yes` | Skip the menu. The package manager still asks for confirmation. |
| `./install --compositor hyprland` | Choose `auto`, `hyprland`, `niri`, `mangowc`, `labwc` or `none`. |
| `./install --keyboard br-abnt2` | Set the keyboard layout (`--teclado` in Portuguese; presets such as `br-abnt2`, `us` and `pt`). |
| `./install --no-session-services` | Skip optional session services (`--sem-servicos-sessao`; Wayland portal, Polkit and KWallet). |
| `./ananta-hyprland doctor` | Check essential and optional tools without starting a session. |

Quickshell and Qt run the interface. Matugen extracts wallpaper colors. Video wallpapers use Qt Multimedia, FFmpeg and ffprobe. Screenshots use grim, Cairo and wl-copy, plus ImageMagick for JPEG and WebP. Screen recording uses wf-recorder.

</details>

## Compositor settings

Open **Settings** in your current session and select **Hyprland**, **Niri**, **MangoWC** or **labwc**. Only the active compositor’s tab appears. The three new compositors also support opening this tab directly, for example with `~/.local/bin/ananta-niri action compositor`.

On Niri, MangoWC and labwc, use **Apply** (`Ctrl+S`) to validate and save changes or **Discard** to clear your draft. **Reload** reads changes from other programs. **Restore backup** recovers the previous file, stored next to the original with the suffix `.ananta-previous`, separately from the installation backup. The editor uses the default paths and refuses symbolic links or files changed while editing.

On Niri and MangoWC, confirm display changes within 15 seconds or they revert. On labwc, the editor preserves named workspaces and prevents lowering the count below the number of existing names. Menu settings control icons and click behavior.

## Start on Hyprland

With **no other desktop shell running**, start Ananta from a terminal inside Hyprland.

```sh
~/.local/bin/ananta-hyprland start
```

Add `--brightness` to enable brightness, gamma and night light controls on supported hardware. You can stop Ananta with `~/.local/bin/ananta-hyprland stop`.

<details>
<summary>Already running end4-pC?</summary>

Save anything you keep in end4-pC’s temporary history first. The check leaves your session alone. If it passes, the second command closes the end4-pC interface and starts Ananta. Hyprland and your apps stay open.

```sh
~/.local/bin/ananta-hyprland check && ~/.local/bin/ananta-hyprland try
```

Run `~/.local/bin/ananta-hyprland stop` to bring end4-pC back. To try the display controls during the swap, add `--brightness` to `try`.

</details>

**Start at login.** `./install` configures Hyprland autostart automatically, seeding `~/.config/hypr/hyprland.lua` (preferred) or `hyprland.conf` from `/usr/share/hypr/` on fresh installs that have no Hyprland config yet. Use `--no-autostart` to skip this, or `--local` to install only the shell and shortcuts. An existing end4-pC setup is preserved. You can manage autostart manually with `~/.local/bin/ananta-hyprland enable` and `disable`: `enable` adds a managed block to an existing `hyprland.lua` (preferred when present) or `hyprland.conf`; without either file, it uses the systemd user service and requires a session that starts `graphical-session.target`. If you are upgrading from an earlier installation, run `./install --repair` or `~/.local/bin/ananta-hyprland repair` to update an existing autostart setup safely.

## Make it yours

Both desktops below are Ananta running on Hyprland. Switching styles changes the launcher, bar and dock together. You can keep the layout and change just the colors, too.

| macOS Sonoma · Launchpad and glass dock | KDE Plasma 6 · Kickoff and floating panel |
| :---: | :---: |
| [![Full-screen app grid above a centered dock](.github/assets/launchpad.webp)](.github/assets/launchpad.webp) | [![Category menu open above the bottom panel on a sunset desktop](.github/assets/kickoff.webp)](.github/assets/kickoff.webp) |

**Start with the wallpaper.** Choose a fixed palette or let Matugen sample the image. **Export preview** opens a local page where you can compare all nine palettes against the same wallpaper.

**Try a preset.** In **Styles**, choose **Full** to apply the wallpaper, palette and profile artwork with the layout. Choose **Layout only** to keep your current images and colors. If you change your mind while a preset downloads, pick another one. Ananta applies your last choice.

**Ananta theme.** The **Ananta** style ships with its own `ananta-noite.webp` and `ananta-aurora.webp` wallpapers, concave bar, glass dock and Ananta motion rhythm. Tweak the set through the visual editor and save it as a new style; the welcome screen also offers it as a shortcut.

**Windows 8.1 Revamped (Metro + Fluent).** Choose this style in **Styles** or on the welcome screen. Start opens full screen with horizontal groups of live tiles and a built-in Dashboard. Use Tab to switch groups, arrow keys to move and Enter to open a tile. Type to search. Esc returns from search or Dashboard to the tiles. The default bottom bar starts on the left.

The built-in styles support light and dark modes. Metro pairs `metro-revamped.webp` with Fluent surfaces in light (`#eef2f6`) or dark (`#14181f`) tones.

**Desktop apps.** In **Styles**, add or remove up to 32 app shortcuts across built-in styles. In Metro you can also right-click an application tile. Shortcuts stay local when exporting profiles. The shell checks both user and system Flatpak exports at startup.

**Hyprland brightness.** Select **Displays and history** during installation. If the dependencies are already installed, run `./install --local --repair --brightness --compositor hyprland` and log back in. Physical controls require a supported backlight or DDC/CI monitor and device permissions.

**Save a layout.** Move the bar, try **Concave** corners and arrange your widgets. Switching back from **Concave** restores your previous screen gap. In **Styles**, choose **Save as new** to keep both layouts. Your notes, tasks and launcher favorites stay on your machine when you export a profile.

**Video wallpapers** start muted. Turn on sound and set a separate volume in **Fine-tuning**. You can pause playback on battery or while an app is fullscreen.

**Catch a moving frame.** Start a region screenshot and the desktop freezes. Take your time selecting the area, then annotate, copy or save the frame you saw when you pressed the shortcut.

## Shortcuts

When `enable` adds bindings to `hyprland.lua` or `hyprland.conf`, it skips combinations it finds already assigned there. Other setups can use the [Quickshell shortcut names](laboratorio/daily_install.py#L54-L74) in their own bindings.

| Keys | Action |
| --- | --- |
| Super | Open the launcher |
| Super + I | Open settings |
| Super + W | Pick a wallpaper |
| Super + Alt + T | Toggle light and dark mode |
| Super + Tab | Show workspaces |
| Super + V | Open clipboard history |
| Super + M | Open media controls |
| Super + Shift + S | Freeze the screen and select a region |
| Super + Alt + R | Open screen recording |

The first time you press **Super + V**, choose **Text only** or **Text and images**. Ananta remembers your choice on this computer. History stays in memory across shell restarts and updates within the same login. Locking the screen, logging out or choosing **Turn off and clear** removes all items, including pinned ones. Pause history before copying private information.

## Updates and recovery

Open **Settings → Updates** and choose **Check for updates**. Ananta uses Git to compare the installed files with the selected update channel branch on GitHub. You can review the version and commit before choosing **Install update → Download and install**. If you started from a checkout, choose **Install for this account** to create a local installation.

**Update channels.** In **Settings → Updates**, choose between `stable`, `beta` and `nightly`. The channel is stored in `~/.local/state/ananta/update-channel` (respecting `XDG_STATE_HOME`) and only changes after explicit confirmation and an updater reply; the previous offer is cleared and you must check again. `stable` points to `main`, while `beta` and `nightly` use the branches with the same names. The remote `main`, `beta` and `nightly` branches and `RELEASE_NOTES.md` are already published on GitHub.

**Release notes.** When a release includes `RELEASE_NOTES.md` at the root, the page shows up to 8192 bytes as plain text, without interpreting HTML. If the file is between 8192 bytes and 64 KiB (`NOTES_READ_LIMIT`), the updater marks `notesTruncated` and the page warns that the notes were limited; a file above 64 KiB (`NOTES_READ_LIMIT`) is rejected as an invalid reply and the page shows the error without changing files. Without the file, the page says there are no notes; if the channel does not exist on GitHub, it reports `nochannel` and offline restore remains available.

The launcher picks up the change the next time you open Ananta. Your current session, profile and system packages stay as they are. To switch back, choose **Restore previous version**. This works offline.

**Guided recovery and safe mode.** In **Settings → Updates**, the **Guided recovery** card reads the state with `ananta-hyprland recuperar --json` (aliases `recover`, `modo-seguro` and `safe-mode`) in read-only mode: it creates no folders, changes no files and never touches the session. It shows the summary, the recommended **Safe mode** and the available steps: **Finish interrupted update**, **Restore previous version**, **Repair session configuration** and **Restore last profile** when a valid backup exists. The apply button only acts after explicit confirmation and then calls `recuperar --aplicar <passo> --json` for the chosen step (`finish`, `rollback`, `repair` or `profile`); without confirmation nothing changes, and an error keeps the previous plan visible for review.

Safe mode only uses reversible repairs and never deletes notes, tasks, city, time zones, history or local folders. Your personal data is preserved and the running session isn't restarted. Profile restore only happens through the explicit `recuperar --aplicar profile` step (or the `restore_profile` function); `recuperar --aplicar` without a step doesn't restore the profile automatically. Recovery is blocked in a locked session, in a guest or nested environment (`MAFU_NESTED`, `ANANTA_GUEST`, `WAYLAND_SOCKET`, `ANANTA_LAB_PIN`) and when the system manages the installation. The offscreen `RecoveryProbe.qml` probe covers read-only diagnosis, strict JSON protocol validation, confirmation and cancellation, keyboard/focus/Esc, restorable profile, PT/EN and empty, busy, error and success states, always with disposable HOME/XDG directories.

If you already start Ananta at login, choose **Use at next login** to switch that copy too. This keeps your key bindings and display options. The system package list in Quick Settings is separate.

**Updating from an older build?** If the Updates page is missing or you need new dependencies, run the installer from your clone.

```sh
git pull --ff-only
./install
```

Run `~/.local/bin/ananta-hyprland help` for the full list. Existing Portuguese commands still work.

| Command | Effect |
| --- | --- |
| `settings` | Open Ananta Settings. |
| `version` | Show the version and content hash. |
| `status` | Check the running session. |
| `stop` | Stop Ananta or bring end4-pC back. |
| `enable` | Start the running version at login. |
| `disable` | Turn off autostart. |
| `update --source DIR` | Install from a local copy of the new code. |
| `rollback` | Point the launcher at the previous installed version. |
| `recover --json` (`recuperar --json`) | Show the read-only recovery plan; `--aplicar <passo>` applies one step (`finish`, `rollback`, `repair` or `profile`), including `--aplicar profile` for an explicit profile restore; the `modo-seguro` alias is equivalent. |
| `uninstall` | Remove Ananta and keep your profile. First stop the shell, disable autostart and close the editor. |

<details>
<summary>Where settings live and how to run the tests</summary>

The Hyprland session stores its settings in `~/.local/state/ananta/daily/shell.json`. The standalone editor uses `~/.local/state/ananta/editor/` (with automatic one-way migration from the legacy `jay-preview/shell.json`, if present; `jay-preview/config.toml` is kept intact). The exported palette preview lives at `~/.cache/ananta/preview/dashboard.html` and prepared videos at `~/.cache/ananta/wallpapers/`. Ananta respects `XDG_STATE_HOME` and `XDG_CACHE_HOME`.

```mermaid
flowchart LR
    H[Hyprland] --> D[Daily session]
    E[Standalone editor] --> B[ananta/editor]
    D --> A[ananta/daily]
```

Run the Python and JavaScript tests from the repository root with Python 3.11+ and Node.js installed.

```sh
python3 -B -m unittest discover -s laboratorio/tests
node --test laboratorio/tests/test_*.mjs
```

To run the contracts without `systemd-run`, cgroup or GPU:

```sh
python3 testar-portabilidade.py contrato --puro
```

The isolated guest also covers Windows 8.1 Revamped (`lookId=system:windows81`), custom shortcuts and default applications in disposable state. Native runs are opt-in: they require `ANANTA_TEST_PREFIX` and isolated infrastructure, and report `unavailable` with a reason when a compositor, prefix or display is missing. The guest blocks updates when `MAFU_NESTED`, `ANANTA_GUEST` or `WAYLAND_SOCKET` is present; physical login and remote updates remain outside the guest.

For hardware issues, include the compositor, distribution, monitor setup and output of `./ananta-hyprland doctor` in your report. Check the output for personal paths before sharing it.

</details>

## Roadmap

We check off each item when it ships and link to the release notes. The phases below show our priorities in order.

- [x] [**v0.1.0-beta.1**](https://github.com/mafuzyk/ananta-shell/releases/tag/v0.1.0-beta.1) — First public beta with five themes, a bilingual installer and an in-app updater.

### 1. Everyday use (Hyprland)

- [x] Make focus, keyboard navigation and dismissal predictable across panels, menus and dialogs. *(completed on `main`)*
- [x] Keep controls within reach on small screens, mixed-scale monitors and multi-display setups. *(completed on `main`)*
- [x] **Hyprland daily-driver hardening:** session stability, managed shortcuts, keyboard layout/ABNT2, default apps/XDG sync and session services (KWallet, polkit and Wayland portal). *(completed on `main`)*

### 2. Installer

- [x] Keep distribution and package detection resilient (aerynOS, Arch and `ID_LIKE` derivatives, Fedora, Ubuntu/Debian and NixOS), with package-manager fallback and clear diagnostics when repositories or optional tools are missing. *(completed on `main`)*
- [x] Let users pick supported target compositor(s) during installation (Hyprland and, as supported, Niri, MangoWC and labwc), writing managed blocks with backups (`hyprland.lua`, `hyprland.conf`, `config.kdl`, `config.conf`, `rc.xml`/`autostart`, etc.) without overwriting existing shortcuts without confirmation. *(completed on `main`)*
- [x] Guide initial setup during install and in `doctor`: keyboard layout (e.g. ABNT2), default apps and optional session services (polkit, KWallet/Secret Service), with predictable `update`, `rollback` and `uninstall`. *(completed on `main`)*
- [x] Validate the installer (TUI, `--plan`, `--yes`, `--local`, `--nix`) across an automated matrix of distributions and Python versions. *(completed on `main`)*

### 3. Deprecating and removing Jay

Jay is not yet mature enough for the daily-driver experience and tight integration Ananta targets. Instead of maintaining two diverging paths, Jay support will be phased out in safe stages:

- [x] **Freeze and mark legacy:** stop adding Jay features, mark the Jay preview/session mode as deprecated in docs, and drop `--with-jay` from the recommended installer path. *(completed on `main`)*
- [x] **Decouple shared code and paths:** make the native compositor editor compositor-agnostic (`CompositorSettings.qml`/`SettingsCompositor.qml` and `SessionContext`) and migrate shared state/cache directories (`~/.local/state/ananta/editor` and `~/.cache/ananta/preview`) to Ananta-owned paths without breaking Hyprland users. *(completed on `main`)*
- [x] **Remove Jay-only backend, session and tests:** remove `sessao/ananta-jay`, `laboratorio/adapters/jay/`, `jay.json`, `jay_config.py`, `bindings.py`, the Jay modes in `session.py`, Jay-only profile export fields, the `jay` package bundle and Jay-only test harnesses (`validar_jay.py`, `atalhos_jay.py`, etc.). *(completed on `main`)*

### 4. Theme details

- [x] Carry each theme’s layout and controls through the launcher, quick settings and notifications. *(completed on `main`)*
- [x] Check spacing, contrast and text fit in Material, KDE Plasma, Windows, macOS and Ubuntu, plus the official Windows 8.1 Revamped (Metro + Fluent) theme, in both light and dark modes. *(completed on `main`)*

### 5. Motion

- [x] Open panels from their triggers and let transitions reverse smoothly when you change direction. *(completed on `main`)*
- [x] Animate opening and closing of shell windows, dialogs and built-in apps (Settings, Studio, Notes, Notepad and popups) as well as tab and page transitions. *(completed on `main`)*
- [x] Animate notification and dock changes (including app-launch feedback and active-window indicators) while respecting reduced motion. *(completed on `main`)*
- [x] **Unified cross-compositor motion profile (without patching compositors):** Ananta, Snappy, Gentle and Reduced Motion presets in the editors and native configuration. *(completed on `main`)*
  - [x] **Hyprland:** curve and spring presets for app window open/close/move, workspaces and layers (`windowsIn`, `windowsOut`, `windowsMove`, `workspaces`, `layers`) aligned with `Motion.js`. *(completed on `main`)*
  - [x] **Niri, MangoWC and labwc:** Niri and MangoWC use native configuration; labwc uses shell transitions via `layer-shell`, with no fictional native-animation field. *(completed on `main`)*

### 5B. Additional compositors (Niri, MangoWC and labwc)

- [x] Install dependencies, configure shortcuts and start Ananta from Niri `config.kdl`, MangoWC `~/.config/mango/config.conf` or `config.toml`, and labwc `rc.xml` and `autostart`.
- [x] List and focus windows via `wlr-foreign-toplevel` and switch workspaces using Niri IPC, MangoWC tags and labwc `ext-workspace-v1`. The window protocol does not report each window’s workspace.
- [ ] Verify session locking, portals and multi-monitor behavior on physical logins. Motion uses native settings where available and shell transitions on labwc. Niri does not use the grim recording and capture path.

### 5C. Compositor editors

- [x] Show the active compositor’s tab across all five settings styles and retain the existing Hyprland editor.
- [x] Edit columns, layout, animations, monitors and shortcuts on Niri; tags, layouts, rules, effects and shortcuts on MangoWC; decorations, focus, workspaces, menus and shortcuts on labwc.

### 6. Performance and stability

- [x] Add a metrics contract, an isolated per-compositor runner, and bounded shell recovery with backoff. *(initial foundation completed in `main`)*
- [x] Run the same measurements on Hyprland, Niri, MangoWC and labwc in the private phase-six prefix. The 600-second run is in `/tmp/opencode/phase6-performance.json`; the matched short trial is in `/tmp/opencode/phase6-trial.json`. MangoWC requires the compatible wlroots library used by the trial.

- [x] Measure idle CPU use, long-session memory and launcher/settings open times. The runner includes the process tree and marks invalid samples unavailable.
- [x] Release the wallpaper decoder when the Metro Start screen covers the display and recover failed services without restarting the desktop.
- [x] Expose `status --json` with shell and metrics-monitor states, attempts and recovery deadlines.
- [ ] Confirm locking, portals, multiple monitors and physical brightness control in real logins.

### 7. Visual editing

- [x] The existing widget editor now keeps local undo/redo history during drafts, with `Ctrl+Z`, `Ctrl+Shift+Z`, and `Ctrl+Y`. *(initial foundation completed in `main`)*
- [x] Bar and dock customization can reorder, remove, and add items in a draft before applying. *(initial foundation completed in `main`)*
- [x] Bar and dock items can also be reordered by dragging their handle, with changes applied on finish. *(completed in `main`)*
- [x] Enter edit mode from the desktop context menu. Drag and resize widgets with snapping and alignment guides.
- [x] Add, remove and reorder bar and dock items directly on the desktop.
- [x] Preview appearance changes as you make them, with undo, redo, apply and cancel.
- [x] Recreate all five built-in styles in the editor and share complete presets with their artwork through profile export.

### 8. Ananta’s own theme and Windows 8.1 Revamped

- [x] Build a signature Ananta theme with its own layout, controls, motion and wallpapers using the visual editor. *(completed on `main`)*
- [x] Complete the official **Windows 8.1 Revamped (Metro + Fluent)** theme — compact *Live Tiles* launcher grid, Metro styling across the bar, quick settings and notifications, dedicated artwork and welcome-screen entry (a Hyprland/Quickshell reinterpretation, not an Explorer/Win32 clone). *(completed on `main`)*

### 9. Stable release

- [ ] Mature Hyprland, Niri, MangoWC and labwc for stable daily use: feature parity, session handling, recovery and updates. Required for 1.0 stable.
- [ ] Improve keybind responsiveness: immediate feedback with no perceptible delay, lost taps or duplicate firing for Super, taps, chords and custom shortcuts.
- [ ] Mature the Shell as a whole: consistent, responsive and accessible bar, launcher and open animations across supported styles.
- [ ] Redesign the installer with a guided flow and safe recovery. Required for 1.0 stable.
- [ ] **1.0 closer — Rust compositor integration core:** port session identity, observation, commands and safe configuration application to Rust across the four compositors, preserving QML, installer and tests and keeping the current Python backend as the parity reference. Plan: `docs/superpowers/plans/2026-12-22-rust-compositor-core.md`.
- [ ] Define and implement the 1.0 stable differentiator after the ongoing research; closing the stable release remains out of this cycle.
- [x] Offer stable, beta and nightly update channels with release notes in the updater. *(implementation complete and verified in the offscreen environment; remote `main`/`beta`/`nightly` branches and `RELEASE_NOTES.md` published)*
- [x] Provide guided recovery and a safe mode to restore a working configuration. *(implementation complete and verified in the offscreen environment with RecoveryProbe.qml)*
- [x] Automate regression tests in CI (GitHub Actions running `contrato --puro`, script syntax checks and installer validation). *(completed on `main`)*
- [x] Extend the isolated guest suite to cover `Windows 8.1 Revamped`, custom shortcuts and default apps, and verify updates and stability across Hyprland, Niri, MangoWC and labwc. *(implemented in the isolated guest fixture; native run opt-in)*

## Credits and license

Made by [Mafu](https://github.com/mafuzyk). Parts of the motion system and eight color schemes come from [end4-pC](https://github.com/pctrade/end4-pC). [Serpantinum](https://github.com/ilyamiro/serpantinum) inspired the welcome screen and [Caelestia](https://github.com/caelestia-dots/caelestia) inspired the terminal installer.

The original code and artwork are licensed under [GPL-3.0-or-later](LICENSE). See [third-party credits](TERCEIROS.md) for the bundled fonts, icons, libraries and protocols.
