"""One request per process, scoped to the compositor owning this display."""
import fcntl
import hashlib
import importlib
import json
import math
import os
import select
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import portable_config as config
import session_identity
from adapters.wayland import ipc_workspaces


def provider(backend):
    return importlib.import_module('adapters.wayland.' + backend + '_settings')


def verify(env, backend):
    if backend not in config.COMPOSITORS or env.get('ANANTA_DESKTOP') != '1':
        raise ValueError('Sessão indisponível.')
    report = session_identity.identify(env)
    if not report.get('identityValid') or report.get('backend') != backend or report.get('role') != 'attached':
        raise ValueError('A sessão mudou. Abra os ajustes novamente.')


def location(env, backend):
    home = Path(env['HOME'])
    root = Path(env.get('XDG_CONFIG_HOME') or home / '.config')
    if backend == 'mangowc':
        path = home / '.config/mango/config.conf'
        return path if os.path.lexists(path) else path.with_suffix('.toml')
    if backend == 'niri':
        path = root / 'niri/config.kdl'
        if env.get('NIRI_CONFIG') and Path(env['NIRI_CONFIG']) != path:
            raise ValueError('O compositor usa um arquivo de configuração personalizado.')
        return path
    return root / 'labwc/rc.xml'


def check_config_args(backend, args, path):
    # Editing an inactive default while a custom config is running gives false feedback.
    options = {'-c': path, '--config': path}
    if backend == 'labwc':
        options.update({'-C': path.parent, '--config-dir': path.parent})
    args = iter(args)
    for arg in args:
        if arg == '--':
            break
        name, _, value = arg.partition('=') if arg.startswith('--') else (arg[:2], '', arg[2:])
        if name in options and Path(value or next(args, '')) != options[name]:
            raise ValueError('O compositor usa um arquivo de configuração personalizado.')


def validate(backend, path, data, env):
    if not data or len(data) > config.LIMIT or b'\0' in data:
        raise ValueError('Configuração inválida ou muito grande.')
    if backend == 'labwc':
        try:
            config._xml_parse(data.decode())
        except ET.ParseError as error:
            raise ValueError('XML inválido.') from error
        return
    # Resolve relative includes next to the original and retain Mango's parser suffix.
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=path.suffix, prefix='.ananta-check-') as tmp:
        tmp.write(data)
        tmp.flush()
        args = ['validate', '-c'] if backend == 'niri' else ['-p', '-c']
        check = subprocess.run([env['ANANTA_COMPOSITOR_EXE'], *args, tmp.name], env=env,
                               cwd=path.parent, timeout=6, stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if check.returncode:
            raise ValueError('O compositor rejeitou a configuração. Confira a sintaxe e os atalhos.')


def reload_session(backend, env):
    if backend == 'niri':
        # Niri watches the config directory, including atomic replacements.
        return True
    if backend == 'mangowc':
        reply = ipc_workspaces._exchange_json(env.get('MANGO_INSTANCE_SIGNATURE'), 'dispatch reload_config')
        return isinstance(reply, dict) and reply.get('success') is True
    fd = os.pidfd_open(int(env['ANANTA_SESSION_PID']))
    try:
        verify(env, backend)
        signal.pidfd_send_signal(fd, signal.SIGHUP)
        return True
    finally:
        os.close(fd)


def valid(field, value):
    kind = field['type']
    if kind == 'bool':
        return type(value) is bool
    if kind in ('int', 'float'):
        return (type(value) in ((int,) if kind == 'int' else (int, float)) and
                field.get('min', -1e9) <= value <= field.get('max', 1e9) and math.isfinite(value))
    if not isinstance(value, str) or len(value) > 512 or any(ord(c) < 32 for c in value):
        return False
    return kind == 'text' or (kind == 'choice' and value in field['options'])


def try_reload(backend, env):
    try:
        return reload_session(backend, env)
    except (OSError, ValueError, RuntimeError, AttributeError):
        return False  # A committed file still needs its new revision reported.


def check_shortcuts(backend, changes):
    # XML validation and Mango's parser accept arbitrary key names.
    if backend not in ('labwc', 'mangowc'):
        return
    keys = [value.rsplit('-' if backend == 'labwc' else '+', 1)[-1].strip()
            for key, value in changes.items() if key.startswith('shortcut_') and value]
    if keys:
        import ctypes
        lookup = ctypes.CDLL('libxkbcommon.so.0').xkb_keysym_from_name
        lookup.argtypes = [ctypes.c_char_p, ctypes.c_int]
        lookup.restype = ctypes.c_uint32
        if any(not lookup(key.encode(), 1) for key in keys):
            raise ValueError('Tecla desconhecida. Confira o nome XKB.')


def revision(path, raw, backup):
    return hashlib.sha256(os.fsencode(path) + b'\0' + raw + b'\0' + (backup or b'')).hexdigest()


def confirmation():
    def disconnected(*_):
        raise InterruptedError
    previous = signal.signal(signal.SIGTERM, disconnected)
    try:
        print('{"confirm":true}', flush=True)
        readable, _, _ = select.select([sys.stdin], [], [], 15)
        return bool(readable) and os.read(0, 32) == b'keep\n'
    except OSError:
        return False
    finally:
        signal.signal(signal.SIGTERM, previous)


def handle(req, env):
    backend = req['backend']
    verify(env, backend)
    outputs = req.get('outputs', [])
    if not isinstance(outputs, list) or not all(isinstance(name, str) and name.isprintable() and
                                                len(name) <= 128 for name in outputs):
        raise ValueError('Monitor inválido.')
    path = location(env, backend)
    if 'ANANTA_SESSION_PID' in env:
        argv = (Path('/proc') / env['ANANTA_SESSION_PID'] / 'cmdline').read_bytes().split(b'\0')
        check_config_args(backend, [os.fsdecode(arg) for arg in argv[1:]], path)
    if not path.is_absolute() or not path.is_file():
        raise ValueError('Configuração ausente. Execute ananta-' + backend + ' repair.')
    config._checked_dir(path.parent)
    # Serialize editors without leaving a lock file in the compositor directory.
    fd = os.open(path.parent, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return transaction(req, env, path, outputs)
    finally:
        os.close(fd)


def transaction(req, env, path, outputs):
    backend, action = req['backend'], req['action']
    adapter = provider(backend)
    context = dict(filename=path.name, outputs=outputs)
    previous = path.with_name(path.name + '.ananta-previous')
    raw, text, mode = config._read_regular(path)
    backup, old, _ = config._read_regular(previous)
    fields = adapter.fields(text, **context)
    live = None
    reverted = False
    if action != 'read':
        if req.get('revision') != revision(path, raw, backup):
            raise ValueError('O arquivo mudou. Recarregue antes de aplicar.')
        if action == 'restore' and old is not None:
            candidate = old
        elif action == 'save':
            changes = req.get('changes')
            index = {field['key']: field for field in fields}
            if (not isinstance(changes, dict) or not changes or len(index) != len(fields) or
                    any(key not in index or not valid(index[key], value) for key, value in changes.items())):
                raise ValueError('Confira os valores dos campos alterados.')
            candidate = adapter.render(text, changes, **context)
            check_shortcuts(backend, changes)
        else:
            raise ValueError('Operação indisponível.')
        data = candidate.encode()
        if data == raw:
            raise ValueError('Nenhuma alteração para aplicar.')
        updated = adapter.fields(candidate, **context)
        def monitors(rows):
            return {f['key']: f['value'] for f in rows if f['key'].startswith(('monitor_', 'rule_monitor_'))}
        trial = monitors(fields) != monitors(updated)
        validate(backend, path, data, env)
        verify(env, backend)
        if location(env, backend) != path or config._read_regular(path) != (raw, text, mode):
            raise ValueError('O arquivo mudou. Recarregue antes de aplicar.')
        config._write_atomic(previous, raw, 0o600, backup)
        config._write_atomic(path, data, mode, raw)
        live = try_reload(backend, env)
        if trial and (not live or not confirmation()):
            # Never overwrite a concurrent edit or rotate the backup on cancellation.
            config._write_atomic(path, raw, mode, data)
            live = try_reload(backend, env)
            if backup is None:
                config._remove_target(previous, raw)
            else:
                config._write_atomic(previous, backup, 0o600, raw)
            reverted = True
        else:
            raw, backup, fields = data, raw, updated
    return dict(ok=True, fields=fields, revision=revision(path, raw, backup), filename=path.name,
                backup=backup is not None, live=live, reverted=reverted)


if __name__ == '__main__':
    try:
        result = handle(json.loads(sys.stdin.readline(65536)), os.environ)
    except ValueError as error:
        result = dict(ok=False, error=str(error)[:240])
    except (OSError, KeyError, TypeError, subprocess.SubprocessError, RuntimeError):
        result = dict(ok=False, error='Não foi possível acessar ou validar a configuração.')
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
