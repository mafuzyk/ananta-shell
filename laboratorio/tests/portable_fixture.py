"""Shared isolation for opt-in, no-display Quickshell tests (Linux only)."""
from contextlib import contextmanager
import importlib.util
from pathlib import Path
import os
import stat

PRIVATE_USR = "/usr"
PRIVATE_USR_ROOTS = ("/usr/bin", "/usr/local/bin")


def limits():
    ctrl=Path("/sys/fs/cgroup") / Path("/proc/self/cgroup").read_text().strip().split("::",1)[1].lstrip("/")
    quota,period=map(int,(ctrl/"cpu.max").read_text().split())
    budget=int((ctrl/"memory.max").read_text())
    if (quota>period or budget>768*1024**2 or (ctrl/"memory.swap.max").read_text().strip()!="0"
            or int((ctrl/"pids.max").read_text())>128):
        raise RuntimeError("Require a bounded no-swap cgroup, one CPU and ≤768 MiB.")
    mem=int(Path("/proc/meminfo").read_text().split("MemAvailable:")[1].split()[0])*1024
    psi=max(float(row.split()[1][6:]) for row in Path("/proc/pressure/memory").read_text().splitlines())
    if mem < 6*1024**3+budget or psi>.10:
        raise RuntimeError("Insufficient headroom")


def private_env(root):
    if (root.parent!=Path("/tmp") or root.resolve()!=root or root.stat().st_uid!=os.getuid()
            or stat.S_IMODE(root.stat().st_mode)!=0o700):
        raise RuntimeError("Not a private temporary directory.")
    limits()
    env=dict(PATH="/usr/bin:/bin",LANG="C.UTF-8",LC_ALL="C.UTF-8",USER="sample",LOGNAME="sample",
             QT_QPA_PLATFORM="offscreen",QT_QPA_OFFSCREEN_NO_GLX="1",QT_QUICK_BACKEND="software",
             QSG_RENDER_LOOP="basic",QML_DISABLE_DISK_CACHE="1",PYTHONDONTWRITEBYTECODE="1",
             NO_AT_BRIDGE="1",MAFU_NESTED="1",NO_COLOR="1",OMP_NUM_THREADS="1",MAKEFLAGS="-j1")
    for name,folder in {"HOME":"home","XDG_CONFIG_HOME":"config","XDG_CACHE_HOME":"cache",
                        "XDG_RUNTIME_DIR":"runtime","XDG_STATE_HOME":"state","XDG_DATA_HOME":"data",
                        "TMPDIR":"tmp"}.items():
        path=root/folder
        path.mkdir(mode=0o700)
        env[name]=str(path)
    for key in ("DBUS_SESSION_BUS_ADDRESS","DBUS_SYSTEM_BUS_ADDRESS"):
        env[key]="unix:path="+str(root/"runtime/no-bus")
    env["PIPEWIRE_RUNTIME_DIR"]=str(root/"runtime")
    env["PULSE_SERVER"]="unix:"+str(root/"runtime/no-audio")
    for key in ("http_proxy","https_proxy","all_proxy"):
        env[key]=env[key.upper()]="http://127.0.0.1:9"
    return env


def private_overflow_uid(*, roots=PRIVATE_USR_ROOTS, usr=PRIVATE_USR):
    """Return the overflow uid only in a single-user private namespace.

    The host preflight verifies root ownership and immutability before
    isolation. Inside the systemd --user PrivateDevices namespace those exact
    host paths appear under the kernel overflow uid, so accept that identity
    only for a one-entry uid->uid map with no root mapping.
    """
    uid = os.getuid()
    if uid == 0:
        return None
    try:
        rows = Path("/proc/self/uid_map").read_text(encoding="ascii").splitlines()
        if len(rows) != 1:
            return None
        inside, outside, count = map(int, rows[0].split())
        if count != 1 or inside != uid or outside != uid:
            return None
        overflow = int(Path("/proc/sys/kernel/overflowuid").read_text(encoding="ascii").strip())
        if overflow in (0, uid):
            return None
        info = Path(usr).lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != overflow
                or info.st_mode & 0o022):
            return None
        info = Path(roots[0]).lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != overflow
                or info.st_mode & 0o022):
            return None
        return overflow
    except (OSError, ValueError):
        return None


def install_private_binaries(module, names, *, roots=PRIVATE_USR_ROOTS,
                             probe=None, verify=True):
    """Narrowly adapt a binaries module for explicit names in the private namespace.

    Existing binaries.resolve/trusted_path APIs are called with trusted_uid set
    to the overflow uid and roots restricted to immutable /usr entries. Every
    other call is delegated unchanged, so the overflow uid never becomes a
    general-purpose trusted owner. Returns a callback restoring the module.
    """
    names = tuple(names)
    if not names or len(set(names)) != len(names):
        raise ValueError("Use explicit, unique binary names.")
    trusted_roots = tuple(roots)
    if not trusted_roots:
        raise ValueError("Use at least one explicit trusted root.")
    original_resolve = module.resolve
    original_trusted_path = module.trusted_path
    overflow = (probe or private_overflow_uid)()
    if overflow is None:
        # Hosts whose PrivateDevices keeps root ownership use the strict
        # resolver as-is; never fall back to the overflow uid without proof.
        if verify:
            for name in names:
                if not original_resolve(name, roots=trusted_roots, trusted_uid=0):
                    raise RuntimeError("Require a single-user private user namespace with overflow-owned /usr.")
            if not original_trusted_path(roots=trusted_roots, trusted_uid=0):
                raise RuntimeError("Require a single-user private user namespace with overflow-owned /usr.")
        return lambda: None
    default_roots = tuple(module.DEFAULT_ROOTS)
    allowed = frozenset(names)
    resolved = {}
    for name in names:
        path = original_resolve(name, roots=trusted_roots, trusted_uid=overflow)
        if verify and not path:
            raise RuntimeError("Explicit binary missing or untrusted in private namespace: " + name)
        if path:
            resolved[name] = path
    restricted_path = original_trusted_path(roots=trusted_roots, trusted_uid=overflow)
    if verify and not restricted_path:
        raise RuntimeError("No immutable binary root in private namespace.")

    def same_defaults(roots, trusted_uid):
        if trusted_uid != 0:
            return False
        try:
            return tuple(roots) == default_roots
        except TypeError:
            return False

    def resolve(name, roots=module.DEFAULT_ROOTS, *, trusted_uid=0):
        if name in allowed and same_defaults(roots, trusted_uid):
            if name in resolved:
                return resolved[name]
            found = original_resolve(name, roots=trusted_roots, trusted_uid=overflow)
            if found:
                resolved[name] = found
            return found
        return original_resolve(name, roots=roots, trusted_uid=trusted_uid)

    def trusted_path(roots=module.DEFAULT_ROOTS, *, trusted_uid=0):
        if same_defaults(roots, trusted_uid):
            return restricted_path
        return original_trusted_path(roots=roots, trusted_uid=trusted_uid)

    module.resolve = resolve
    module.trusted_path = trusted_path

    def restore():
        module.resolve = original_resolve
        module.trusted_path = original_trusted_path

    return restore


@contextmanager
def private_binaries(module, names, *, roots=PRIVATE_USR_ROOTS, probe=None):
    """Scope the narrow overflow resolver to one test section."""
    restore = install_private_binaries(module, names, roots=roots, probe=probe)
    try:
        yield
    finally:
        restore()


def _load_host_binaries():
    lab = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("_ananta_host_binaries", lab / "binaries.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("Host binaries.py missing.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def host_binaries_guard(names, *, roots=PRIVATE_USR_ROOTS, trusted_uid=0, module=None):
    """Verify explicit host binaries are immutable and trusted before isolation."""
    module = module or _load_host_binaries()
    resolved = {}
    for name in names:
        path = module.resolve(name, roots=roots, trusted_uid=trusted_uid)
        if not path:
            raise RuntimeError("Explicit host binary missing or untrusted: " + str(name))
        resolved[name] = path
    if not module.trusted_path(roots=roots, trusted_uid=trusted_uid):
        raise RuntimeError("No immutable binary root on host.")
    return resolved


def stage_private_binaries(app, names):
    """Pass the scoped resolver to subprocesses in a disposable lab copy."""
    root = app.parent if app.name == "controls" else app.parents[1]
    script = app / "binaries.py"
    if (root.parent != Path("/tmp") or not root.name.startswith("validar-jay-")
            or app not in (root / "controls", root / "copia/laboratorio")
            or script.resolve(strict=True) != script or root.stat().st_uid != os.getuid()
            or stat.S_IMODE(root.stat().st_mode) != 0o700 or script.stat().st_nlink != 1):
        raise ValueError("Expected a private writable test copy.")
    if private_overflow_uid() is None:
        return
    # Never follow or overwrite a pre-existing file in the staged application.
    with (app / "portable_fixture.py").open("xb") as helper:
        helper.write(Path(__file__).read_bytes())
    with script.open("a", encoding="utf-8") as out:
        out.write(f"""
# Test copy only. Resolve the explicit tools verified before isolation.
import runpy as _runpy
_fixture = _runpy.run_path(str(Path(__file__).with_name("portable_fixture.py")))
_fixture["install_private_binaries"](sys.modules[__name__], {tuple(names)!r}, verify=False)
""")
