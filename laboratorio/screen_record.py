#!/usr/bin/env python3
"""Gravação local opcional da tela com wf-recorder, somente por ação explícita.

Contrato:
- CLI: screen_record.py OUTPUT --fps 30|60 --format mp4|mkv [--audio]
  [--monitor NOME] [--region X Y W H]. Padrões: 30 fps, mkv, sem áudio, com cursor.
- stdout é JSONL mínimo: {"event":"started"} depois que o wf-recorder inicia e
  {"event":"done","ok":bool,"path":str,"reason":str} ao terminar, já com lock,
  arquivo temporário e handlers de sinal limpos.
- stdin: uma linha "stop" envia SIGINT, aguarda o término e publica o arquivo;
  "cancel", EOF ou SIGTERM/SIGINT/SIGHUP do próprio processo encerram o filho
  (SIGINT, timeout, SIGKILL no grupo criado para ele) e descartam o temporário.
- Fora da sessão real (MAFU_NESTED, WAYLAND_SOCKET, XDG_RUNTIME_DIR inseguro ou
  identidade não confirmada por session_identity.identify) nada é executado.
- O destino é XDG_VIDEOS_DIR (ou ~/Vídeos)/Ananta. Nenhum componente do caminho
  pode ser symlink; a pasta Ananta precisa ser privada (0700); o arquivo final
  só aparece completo, privado (0600), por hard link atômico que nunca substitui
  outro arquivo. O temporário oculto fica na mesma pasta durante a gravação e é
  sempre removido em cancelamento ou falha.
- O caminho de saída é validado antes de qualquer subprocesso; o binário precisa
  ser /usr/bin/wf-recorder (real, regular e executável) via ANANTA_RECORDER.
- Flags para o wf-recorder: --file <temporário>, --muxer matroska|mp4,
  --framerate 30|60, --geometry "x,y wxh", --output NOME, --overwrite e --audio (sem valor).
- Uma única instância por sessão: flock não bloqueante em
  XDG_RUNTIME_DIR/.ananta-screen-record.lock (0600, nunca seguido por symlink).
- Códigos de saída: 0 em sucesso, 2 para entrada inválida e 1 para as demais
  recusas, cancelamento, timeout ou falha. O JSON final é sempre emitido.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import selectors
import signal
import stat
import subprocess
import sys
import tempfile
import time

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import binaries
import session_identity


RECORDER = "/usr/bin/wf-recorder"
LOCK_NAME = ".ananta-screen-record.lock"
MAX_DURATION = 2 * 60 * 60
STOP_TIMEOUT = 5.0
POLL_INTERVAL = 0.1
MUXERS = {"mkv": "matroska", "mp4": "mp4"}
REASONS = ("", "unavailable", "preview", "input", "busy", "failed", "save",
           "cancelled", "timeout")
VIDEO_SUFFIXES = frozenset((".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v",
                            ".mpg", ".mpeg", ".ts", ".flv", ".wmv"))
CHILD_ENV = ("HOME", "XDG_RUNTIME_DIR", "WAYLAND_DISPLAY", "XDG_SESSION_TYPE",
             "HYPRLAND_INSTANCE_SIGNATURE", "XDG_CONFIG_HOME", "PULSE_SERVER",
             "PULSE_COOKIE", "PULSE_RUNTIME_PATH", "PIPEWIRE_RUNTIME_DIR",
             "LC_ALL", "LANG")
DISPLAY_RE = re.compile(r"wayland-[0-9]{1,8}")


class _Reject(Exception):
    """Recusa controlada: vira o motivo do JSON final, sem traceback."""

    def __init__(self, reason: str):
        if reason not in REASONS or not reason:
            raise ValueError("motivo inválido")
        super().__init__(reason)
        self.reason = reason


class _InputError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _InputError(message)


def _done(reason: str = "", path: str = "") -> dict:
    ok = reason == ""
    return {"event": "done", "ok": ok, "path": path if ok else "", "reason": reason}


def _stdout_emit(event: dict) -> None:
    try:
        sys.stdout.write(json.dumps(event, ensure_ascii=True, separators=(",", ":")) + "\n")
        sys.stdout.flush()
    except (BrokenPipeError, OSError, ValueError):
        pass


def _emit_done(emit, reason: str = "", path: str = "") -> dict:
    done = _done(reason, path)
    emit(done)
    return done


def _filename(output, fmt: str) -> str | None:
    """Aceita apenas um nome simples dentro de Ananta, sem caminho nem oculto."""
    if not isinstance(output, str) or not output or len(output) > 160:
        return None
    if not output[0].isalnum() or output[-1] in " .":
        return None
    if any(not (ch.isalnum() or ch in " ._-") for ch in output):
        return None
    suffix = Path(output).suffix.casefold()
    extension = "." + fmt
    if suffix in VIDEO_SUFFIXES:
        if suffix != extension:
            return None
        name = output
    else:
        name = output + extension
    if len(name.encode("utf-8")) > 200:
        return None
    return name


def _region(region):
    if region is None:
        return True, None
    if not isinstance(region, (list, tuple)) or len(region) != 4:
        return False, None
    if any(type(value) is not int for value in region):
        return False, None
    x, y, w, h = region
    if abs(x) > 131072 or abs(y) > 131072:
        return False, None
    if not (1 <= w <= 32768 and 1 <= h <= 32768) or w * h > 80_000_000:
        return False, None
    return True, (x, y, w, h)


def _normalize(output, fps, fmt, audio, monitor, region):
    if type(fps) is not int or fps not in (30, 60):
        return None
    if not isinstance(fmt, str) or fmt not in MUXERS:
        return None
    if type(audio) is not bool or (monitor is not None and
            (not isinstance(monitor, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}", monitor))):
        return None
    name = _filename(output, fmt)
    if name is None:
        return None
    ok, box = _region(region)
    if not ok:
        return None
    return name, box


def _runtime_dir(env):
    """Recusa o contexto antes de identificar a sessão ou tocar no disco."""
    if "MAFU_NESTED" in env or "WAYLAND_SOCKET" in env:
        return None
    raw = env.get("XDG_RUNTIME_DIR")
    display = env.get("WAYLAND_DISPLAY")
    if (not isinstance(raw, str) or not raw.startswith("/") or raw == "/"
            or os.path.normpath(raw) != raw):
        return None
    if not isinstance(display, str) or DISPLAY_RE.fullmatch(display) is None:
        return None
    path = Path(raw)
    try:
        info = path.lstat()
        if (stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode)
                or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700
                or os.path.realpath(raw) != raw):
            return None
    except OSError:
        return None
    return path


def _session_ok(env, runtime) -> bool:
    """Confirma Jay managed ou Hyprland anexado usando o contrato existente."""
    if runtime is None:
        return False
    try:
        report = session_identity.identify(env)
    except Exception:
        return False
    if not isinstance(report, dict) or report.get("identityValid") is not True:
        return False
    backend, role = report.get("backend"), report.get("role")
    if backend == "jay" and role == "managed":
        return True
    return ((backend == "hyprland" or backend in ("mangowc", "labwc") and backend == env.get("ANANTA_SESSION_BACKEND")) and role == "attached"
            and env.get("ANANTA_DESKTOP") == "1")


def _tool(env) -> str:
    """Só aceita ANANTA_RECORDER apontando para wf-recorder em raiz confiável."""
    value = env.get("ANANTA_RECORDER")
    if not isinstance(value, str) or not value or not os.path.isabs(value):
        return ""
    if RECORDER != "/usr/bin/wf-recorder":
        try:
            if os.path.realpath(value) != os.path.realpath(RECORDER):
                return ""
            info = os.stat(RECORDER)
        except (OSError, ValueError):
            return ""
        if not stat.S_ISREG(info.st_mode) or not os.access(RECORDER, os.X_OK):
            return ""
        return RECORDER
    if not binaries.is_trusted(value, "wf-recorder"):
        return ""
    try:
        return os.path.realpath(value)
    except (OSError, ValueError):
        return ""


def _acquire_lock(runtime: Path) -> int:
    """Um flock não bloqueante por sessão; o arquivo privado nunca é removido."""
    path = runtime / LOCK_NAME
    flags = os.O_RDWR | os.O_CREAT | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
    try:
        fd = os.open(path, flags, 0o600)
    except OSError as exc:
        raise _Reject("busy") from exc
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
            raise _Reject("busy")
        os.fchmod(fd, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except _Reject:
        os.close(fd)
        raise
    except OSError as exc:
        os.close(fd)
        raise _Reject("busy") from exc
    return fd


def _videos_root(env) -> Path:
    raw = env.get("XDG_VIDEOS_DIR")
    if raw is not None and raw != "":
        if not isinstance(raw, str) or "\x00" in raw or not os.path.isabs(raw):
            raise _Reject("save")
        normalized = os.path.normpath(raw)
    else:
        home = env.get("HOME")
        if not isinstance(home, str) or "\x00" in home or not os.path.isabs(home):
            raise _Reject("save")
        normalized = os.path.normpath(os.path.join(home, "Vídeos"))
    if normalized == "/":
        raise _Reject("save")
    return Path(normalized)


def _ensure_base(root: Path) -> None:
    current = Path(root.anchor)
    for part in root.parts[1:]:
        current = current / part
        try:
            info = current.lstat()
            created = False
        except FileNotFoundError:
            try:
                os.mkdir(current, 0o700)
                created = True
            except OSError as exc:
                raise _Reject("save") from exc
            try:
                info = current.lstat()
            except OSError as exc:
                raise _Reject("save") from exc
        except OSError as exc:
            raise _Reject("save") from exc
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise _Reject("save")
        if created:
            try:
                os.chmod(current, 0o700, follow_symlinks=False)
                info = current.lstat()
            except OSError as exc:
                raise _Reject("save") from exc
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
                raise _Reject("save")
    try:
        info = root.lstat()
    except OSError as exc:
        raise _Reject("save") from exc
    if info.st_uid != os.getuid():
        raise _Reject("save")


def _unlink_quiet(path) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


def _prepare_destination(env, filename: str):
    root = _videos_root(env)
    _ensure_base(root)
    ananta = root / "Ananta"
    try:
        info = ananta.lstat()
        created = False
    except FileNotFoundError:
        try:
            os.mkdir(ananta, 0o700)
            created = True
        except OSError as exc:
            raise _Reject("save") from exc
        try:
            info = ananta.lstat()
        except OSError as exc:
            raise _Reject("save") from exc
    except OSError as exc:
        raise _Reject("save") from exc
    if (stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode)
            or info.st_uid != os.getuid()):
        raise _Reject("save")
    if created:
        try:
            os.chmod(ananta, 0o700, follow_symlinks=False)
            info = ananta.lstat()
        except OSError as exc:
            raise _Reject("save") from exc
        if (stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode)
                or info.st_uid != os.getuid()):
            raise _Reject("save")
    if stat.S_IMODE(info.st_mode) != 0o700:
        raise _Reject("save")
    final = ananta / filename
    try:
        os.lstat(final)
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise _Reject("save") from exc
    else:
        raise _Reject("save")
    try:
        fd, temporary = tempfile.mkstemp(prefix=".ananta-", suffix=".part", dir=ananta)
    except OSError as exc:
        raise _Reject("save") from exc
    try:
        os.fchmod(fd, 0o600)
    except OSError as exc:
        os.close(fd)
        _unlink_quiet(temporary)
        raise _Reject("save") from exc
    os.close(fd)
    return final, Path(temporary)


def _child_env(env) -> dict:
    return {name: env[name] for name in CHILD_ENV if isinstance(env.get(name), str)}


def _build_argv(recorder: str, temporary: Path, fps: int, fmt: str, audio: bool,
                monitor: str | None, region) -> list[str]:
    argv = [recorder, "--file", str(temporary), "--muxer", MUXERS[fmt],
            "--framerate", str(fps), "--overwrite"]  # only the new private mkstemp file
    if monitor:
        argv += ["--output", monitor]
    if region is not None:
        x, y, w, h = region
        argv += ["--geometry", f"{x},{y} {w}x{h}"]
    if audio:
        argv.append("--audio")
    return argv


def _spawn(argv, env):
    return subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, env=env, close_fds=True,
                            start_new_session=True, shell=False)


def _signal_child(child, sig) -> bool:
    """Sinaliza apenas o grupo criado por nós; nunca um grupo arbitrário."""
    if child.poll() is not None:
        return False
    try:
        pgid = os.getpgid(child.pid)
    except OSError:
        pgid = None
    if pgid is not None and pgid == child.pid:
        try:
            os.killpg(pgid, sig)
        except OSError:
            return False
        return True
    try:
        child.send_signal(sig)
    except OSError:
        return False
    return True


def _stop_child(child, timeout: float):
    """SIGINT; se não terminar dentro do prazo, SIGKILL limitado ao filho."""
    _signal_child(child, signal.SIGINT)
    code = child.poll()
    if code is not None:
        return "exited", code
    deadline = time.monotonic() + max(0.0, float(timeout))
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        time.sleep(min(0.01, remaining))
        code = child.poll()
        if code is not None:
            return "exited", code
    _signal_child(child, signal.SIGKILL)
    try:
        code = child.wait(timeout=1.0)
    except (subprocess.TimeoutExpired, OSError):
        return "unreaped", None
    return "killed", code


def _install_handlers(flag: dict):
    def handler(signum, frame):
        flag["cancelled"] = True

    installed = []
    for name in ("SIGTERM", "SIGINT", "SIGHUP"):
        sig = getattr(signal, name, None)
        if sig is None:
            continue
        try:
            previous = signal.signal(sig, handler)
        except (OSError, ValueError) as exc:
            for old_sig, old in reversed(installed):
                try:
                    signal.signal(old_sig, old)
                except (OSError, ValueError):
                    pass
            raise _Reject("failed") from exc
        installed.append((sig, previous))
    return installed


def _wait_for_command(child, stdin_fd: int, max_duration: float, flag: dict, monotonic):
    """Retorna None (filho saiu), 'stop', 'cancel' ou 'timeout'."""
    deadline = monotonic() + max_duration
    selector = selectors.DefaultSelector()
    buffer = b""
    try:
        try:
            selector.register(stdin_fd, selectors.EVENT_READ)
        except (OSError, ValueError, TypeError):
            return "cancel"
        while True:
            if flag["cancelled"]:
                return "cancel"
            if child.poll() is not None:
                return None
            remaining = deadline - monotonic()
            if remaining <= 0:
                return "timeout"
            try:
                ready = selector.select(min(POLL_INTERVAL, remaining))
            except OSError:
                ready = []
            for _key, _mask in ready:
                try:
                    chunk = os.read(stdin_fd, 4096)
                except BlockingIOError:
                    continue
                except OSError:
                    return "cancel"
                if not chunk:
                    return "cancel"
                buffer += chunk
                if len(buffer) > 1024 and b"\n" not in buffer:
                    buffer = buffer[-1024:]
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    word = line.decode("utf-8", "replace").strip()
                    if word in ("stop", "cancel"):
                        return word
                if len(buffer) > 1024:
                    buffer = buffer[-1024:]
    finally:
        selector.close()


def _publish(temporary: Path, final: Path, fmt: str) -> None:
    """Valida o temporário privado e publica sem nunca substituir o destino."""
    try:
        fd = os.open(temporary, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError as exc:
        raise _Reject("failed") from exc
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_size <= 0:
            raise _Reject("failed")
        header = os.read(fd, 12)
        if fmt == "mkv":
            valid = header.startswith(b"\x1a\x45\xdf\xa3")
        else:
            valid = len(header) >= 8 and header[4:8] == b"ftyp"
        if not valid:
            raise _Reject("failed")
        try:
            os.fchmod(fd, 0o600)
        except OSError as exc:
            raise _Reject("save") from exc
        try:
            os.fsync(fd)
        except OSError:
            pass
    finally:
        os.close(fd)
    try:
        os.link(temporary, final)
    except OSError as exc:
        raise _Reject("save") from exc
    try:
        os.unlink(temporary)
    except FileNotFoundError:
        pass
    except OSError as exc:
        try:
            if os.path.samestat(temporary.lstat(), final.lstat()):
                os.unlink(final)
        except OSError:
            pass
        raise _Reject("save") from exc


def record(output, *, fps=30, fmt="mkv", audio=False, monitor=None, region=None,
           env=None, emit=None, spawn=None, stdin_fd=0, max_duration=MAX_DURATION,
           stop_timeout=STOP_TIMEOUT, monotonic=time.monotonic) -> dict:
    env = os.environ if env is None else env
    emit = _stdout_emit if emit is None else emit
    spawn = _spawn if spawn is None else spawn
    normalized = _normalize(output, fps, fmt, audio, monitor, region)
    if normalized is None:
        return _emit_done(emit, "input")
    filename, box = normalized
    runtime = _runtime_dir(env)
    if runtime is None or not _session_ok(env, runtime):
        return _emit_done(emit, "preview")
    recorder = _tool(env)
    if not recorder:
        return _emit_done(emit, "unavailable")
    lock_fd = None
    temporary = None
    child = None
    handlers = []
    flag = {"cancelled": False}
    reason, path = "failed", ""
    try:
        lock_fd = _acquire_lock(runtime)
        final, temporary = _prepare_destination(env, filename)
        argv = _build_argv(recorder, temporary, fps, fmt, audio, monitor, box)
        child_env = _child_env(env)
        handlers = _install_handlers(flag)
        try:
            child = spawn(argv, child_env)
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            raise _Reject("failed") from exc
        emit({"event": "started"})
        command = _wait_for_command(child, stdin_fd, max_duration, flag, monotonic)
        if command is None:
            if child.poll() == 0:
                _publish(temporary, final, fmt)
                temporary = None
                reason, path = "", str(final)
            else:
                reason = "failed"
        elif command == "stop":
            how, code = _stop_child(child, stop_timeout)
            if how == "exited" and code == 0:
                _publish(temporary, final, fmt)
                temporary = None
                reason, path = "", str(final)
            else:
                reason = "failed"
        elif command == "cancel":
            _stop_child(child, stop_timeout)
            reason = "cancelled"
        elif command == "timeout":
            _stop_child(child, stop_timeout)
            reason = "timeout"
        else:
            _stop_child(child, stop_timeout)
            reason = "failed"
    except _Reject as exc:
        reason, path = exc.reason, ""
    except Exception:
        reason, path = "failed", ""
    finally:
        for sig, previous in reversed(handlers):
            try:
                signal.signal(sig, previous)
            except (OSError, ValueError):
                pass
        if child is not None:
            try:
                if child.poll() is None:
                    _stop_child(child, stop_timeout)
            except Exception:
                pass
        if temporary is not None:
            _unlink_quiet(temporary)
        if lock_fd is not None:
            try:
                os.close(lock_fd)
            except OSError:
                pass
    return _emit_done(emit, reason, path)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="screen_record.py",
        description="Grava a tela localmente com wf-recorder, somente por ação explícita.",
        allow_abbrev=False,
    )
    parser.add_argument("output", metavar="OUTPUT",
                        help="nome do arquivo dentro da pasta Ananta")
    parser.add_argument("--fps", type=int, choices=(30, 60), default=30,
                        help="quadros por segundo (padrão: 30)")
    parser.add_argument("--format", choices=("mp4", "mkv"), default="mkv",
                        help="contêiner (padrão: mkv)")
    parser.add_argument("--audio", action="store_true",
                        help="grava áudio do dispositivo padrão")
    parser.add_argument("--monitor", metavar="NOME",
                        help="nome do monitor que será capturado")
    parser.add_argument("--region", type=int, nargs=4, metavar=("X", "Y", "W", "H"),
                        help="região global em coordenadas lógicas")
    return parser


def _parse(argv):
    return _parser().parse_args(argv)


def main(argv=None) -> int:
    args_list = sys.argv[1:] if argv is None else list(argv)
    try:
        args = _parse(args_list)
    except _InputError:
        _emit_done(_stdout_emit, "input")
        return 2
    result = record(args.output, fps=args.fps, fmt=args.format, audio=args.audio,
                    monitor=args.monitor, region=args.region)
    if result["ok"]:
        return 0
    return 2 if result["reason"] == "input" else 1


if __name__ == "__main__":
    raise SystemExit(main())
