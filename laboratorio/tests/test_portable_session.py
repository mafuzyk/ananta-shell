"""Opt in to native compositor tests with ANANTA_TEST_PREFIX=/usr (or a private prefix)."""
import contextlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'laboratorio'))
import daily_session
import portable_session
import session_services
import user_install


class SessionTests(unittest.TestCase):
    def test_portable_supervisors_have_independent_recovery_state(self):
        env = dict(ANANTA_SESSION_PID='123', XDG_RUNTIME_DIR='/tmp/isolated')
        first = portable_session.PortableSession(env)
        second = portable_session.PortableSession(env)
        first.recovery.failure(1)
        self.assertNotEqual(first.recovery.status(1), second.recovery.status(1))

    def test_endpoint_is_bound_to_display_and_process(self):
        env = dict(XDG_RUNTIME_DIR='/run/user/1000', ANANTA_SESSION_BACKEND='labwc',
                   ANANTA_SESSION_PID='123', WAYLAND_DISPLAY='wayland-1')
        for change in [dict(ANANTA_SESSION_PID='124'), dict(WAYLAND_DISPLAY='wayland-2'),
                       dict(ANANTA_SESSION_BACKEND='niri')]:
            self.assertNotEqual(daily_session.address(env), daily_session.address(env | change))

    def test_ready_signal_is_required_for_lock_confirmation(self):
        lock = portable_session.WaylandLock({})
        with sp.Popen([sys.executable, '-c', 'import sys;sys.stdin.read()'], stdin=sp.PIPE) as proc:
            lock.locker = proc
            lock.ready_fd, write = os.pipe()
            try:
                self.assertFalse(lock.compositor_locked())
                os.write(write, b'\n')
                self.assertTrue(lock.compositor_locked())
                proc.stdin.close()
                proc.wait(timeout=3)
                self.assertFalse(lock.compositor_locked())
            finally:
                os.close(write)
                lock.close()

    def test_portal_config_does_not_replace_existing_files(self):
        with tempfile.TemporaryDirectory() as home:
            for name in user_install.PORTABLE:
                env = dict(HOME=home, ANANTA_SESSION_BACKEND=name)
                path = session_services.ensure_portal_config(env, system_dirs=[])
                self.assertIn('gnome' if name == 'niri' else 'wlr', path.read_text())
                path.write_text('custom')
                self.assertIsNone(session_services.ensure_portal_config(env, system_dirs=[]))
                self.assertEqual(path.read_text(), 'custom')


@unittest.skipUnless(os.environ.get('ANANTA_TEST_PREFIX'), 'native compositor smoke tests are opt-in')
class NativeSessionTests(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        # xdg portals can leave a disconnected runtime socket under doc/ after
        # the compositor exits; do not turn that external cleanup race into a
        # failure of the compositor editor test.
        home = Path(self.stack.enter_context(tempfile.TemporaryDirectory(
            prefix='ananta-wl-', ignore_cleanup_errors=True)))
        self.home = home
        self.rt = home / 'run'
        self.rt.mkdir(mode=0o700)
        self.prefix = Path(os.environ['ANANTA_TEST_PREFIX']).resolve(strict=True)
        self.env = dict(HOME=str(home), XDG_RUNTIME_DIR=str(self.rt), XDG_CONFIG_HOME=str(home / '.config'),
                        XDG_SESSION_TYPE='wayland', LANG='C.UTF-8', USER=os.environ.get('USER','test'),
                        PATH=f'{self.prefix}/bin:/usr/bin:/bin', LD_LIBRARY_PATH=str(self.prefix / 'lib'),
                        WLR_BACKENDS='headless', WLR_RENDERER='pixman', WLR_LIBINPUT_NO_DEVICES='1',
                        QT_QUICK_CONTROLS_STYLE='Basic', QT_QPA_PLATFORM='wayland', QT_QUICK_BACKEND='software',
                        DBUS_SYSTEM_BUS_ADDRESS='unix:path=' + str(home / 'no-system-bus'))
        bus = self.launch(['dbus-daemon', '--session', '--nofork', '--print-address=1'], stdout=sp.PIPE)
        self.env['DBUS_SESSION_BUS_ADDRESS'] = bus.stdout.readline().strip()

    def launch(self, argv, stdout=None, **extra):
        log = self.stack.enter_context((self.home / 'session.log').open('a'))
        child = sp.Popen(argv, env=self.env | extra, cwd=self.home, stdin=sp.DEVNULL,
                         stdout=stdout or log, stderr=log, text=True)
        def stop():
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=3)
                except sp.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=3)
            if child.stdout:
                child.stdout.close()
        self.stack.callback(stop)
        return child

    def wait_for(self, check, timeout=18):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            value = check()
            if value:
                return value
            time.sleep(.1)
        self.fail((self.home / 'session.log').read_text(errors='replace')[-3000:])

    def display(self, exclude=None):
        return self.wait_for(lambda: next((p.name for p in self.rt.glob('wayland-*')
                                            if p.name != exclude and p.is_socket()), None))

    def exercise(self, backend, *, toml=False):
        def run(*argv):
            result = sp.run(argv, env=self.env, cwd=self.home, text=True, capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return result.stdout.strip()

        if toml:
            path = self.home / '.config/mango/config.toml'
            path.parent.mkdir(parents=True)
            path.write_text('[global]\ntag_num = 9\n')
        run(ROOT / 'install', '--local', '--repair', '--compositor', backend, '--keyboard', 'br-abnt2')
        cli = self.home / '.local/bin' / ('ananta-' + backend)
        run(cli, 'repair')
        if backend == 'labwc':
            rc = self.home / '.config/labwc/rc.xml'
            rc.write_text(rc.read_text().replace('</labwc_config>', '<desktops number="3"/></labwc_config>'))
        parent = None
        if backend == 'niri':
            host = self.home / 'parent'
            host.mkdir()
            self.launch(['labwc', '-C', str(host)])
            parent = self.display()
            self.env['WAYLAND_DISPLAY'] = parent
            self.launch(['wtype', '-s', '30000'])
        compositor = self.launch(['mango' if backend == 'mangowc' else backend])
        self.env['WAYLAND_DISPLAY'] = self.display(parent)
        def ready():
            if not any(self.rt.glob('ananta-daily-*.sock')):
                return False
            result = sp.run([cli, 'status'], env=self.env, capture_output=True, text=True, timeout=5)
            return result.stdout.strip() == 'pronta'
        self.wait_for(ready)
        if not parent:
            self.launch(['wtype', '-s', '30000'])
        self.launch(['foot', '-a', 'ananta-test', 'cat'])
        self.launch(['foot', '-a', 'ananta-second', 'cat'])
        probe = self.home / 'probe'
        shutil.copytree(ROOT / 'laboratorio/adapters/wayland', probe / 'adapters/wayland')
        shutil.copyfile(ROOT / 'laboratorio/tests/WaylandProbe.qml', probe / 'shell.qml')
        extra = dict(ANANTA_SESSION_BACKEND=backend, ANANTA_SESSION_PID=str(compositor.pid))
        if backend == 'niri':
            extra['NIRI_SOCKET'] = str(next(self.rt.glob('niri*.sock')))
        elif backend == 'mangowc':
            extra['MANGO_INSTANCE_SIGNATURE'] = str(self.rt / f'mango-{compositor.pid}.sock')
        check = self.launch(['qs', '-n', '-p', str(probe)], **extra)
        self.wait_for(lambda: 'Configuration Loaded' in (self.home / 'session.log').read_text(errors='replace'))
        self.launch(['wtype', '-s', '500', '-k', 'a'], WAYLAND_DISPLAY=parent or self.env['WAYLAND_DISPLAY'])
        self.wait_for(lambda: check.poll() is not None, timeout=10)
        self.assertIn('probe-success', (self.home / 'session.log').read_text(errors='replace')[-3000:])
        self.assertEqual(run(cli, 'action', 'menu'), 'ok')
        self.assertEqual(run(cli, 'action', 'controls'), 'ok')
        self.assertEqual(run(cli, 'action', 'notices'), 'ok')
        self.assertEqual(run(cli, 'settings'), 'ok')
        self.assertEqual(run(cli, 'action', 'compositor'), 'ok')
        def settings_ready():
            result = sp.run(['qs', 'ipc', '-p', str(cli.resolve().parent/'laboratorio'), 'call', 'handoff', 'status'],
                            env=self.env, text=True, capture_output=True, timeout=3)
            return result.returncode == 0 and json.loads(result.stdout)['settings']
        self.wait_for(settings_ready, timeout=8)
        self.exercise_editor(cli.resolve().parent, backend, extra)
        if toml:
            self.assertFalse(path.with_suffix('.conf').exists())
        def stopped():
            result = sp.run([cli, 'stop'], env=self.env, text=True, capture_output=True, timeout=6)
            if result.stdout.strip() == 'ocupada':
                return False  # Settings may still be loading or saving its profile.
            self.assertEqual(result.stdout.strip(), 'parada', result.stderr)
            return True
        self.wait_for(stopped)
        self.wait_for(lambda: not any(self.rt.glob('ananta-daily-*.sock')))
        # Only the disposable compositor's display is passed to swaylock.
        self.assertTrue((self.rt / self.env['WAYLAND_DISPLAY']).is_socket())
        lock = portable_session.WaylandLock(self.env)
        lock.hyprlock_bin = shutil.which('swaylock', path=self.env['PATH'])
        self.assertIsNotNone(lock.hyprlock_bin)
        lock.locker = lock.spawn_locker()
        try:
            self.wait_for(lock.compositor_locked, timeout=5)
        finally:
            lock.locker.terminate()
            lock.locker.wait(timeout=3)
            lock.close()
        run(cli, 'disable')
        run(cli, 'uninstall')
        self.assertFalse(os.path.lexists(cli))
        self.assertFalse((self.home / '.config/hypr').exists())

    def exercise_editor(self, release, backend, sockets):
        env = portable_session.environment(self.env | sockets, backend)
        helper = release/'laboratorio/adapters/wayland/settings.py'
        def request(action, **kwargs):
            payload = dict(action=action, backend=backend, outputs=['winit' if backend=='niri' else 'HEADLESS-1'], **kwargs)
            result = sp.run([sys.executable, '-ISB', helper], env=env, cwd=self.home, capture_output=True,
                            input=json.dumps(payload)+'\n', text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            reply = json.loads(result.stdout)
            self.assertTrue(reply['ok'], reply)
            return reply
        original = request('read')
        field = next(f for f in original['fields'] if f['type'] == 'bool')
        change = {field['key']: not field['value']}
        saved = request('save', revision=original['revision'], changes=change)
        self.assertTrue(saved['live'])
        self.assertTrue(saved['backup'])
        current = request('read')
        self.assertEqual({f['key']: f['value'] for f in current['fields']}[field['key']], not field['value'])
        restored = request('restore', revision=current['revision'])
        self.assertTrue(restored['live'])
        self.assertEqual(original['fields'], restored['fields'])
        if backend == 'niri':
            def scale():
                result = sp.check_output(['niri','msg','-j','outputs'], env=env, cwd=self.home, timeout=3)
                return json.loads(result)['winit']['logical']['scale']
            start = scale()
            target = 1.25 if start != 1.25 else 1.5
            payload = dict(action='save', backend=backend, outputs=['winit'], revision=restored['revision'],
                           changes={'monitor_winit_scale':target})
            with sp.Popen([sys.executable, '-ISB', helper], env=env, cwd=self.home, stdin=sp.PIPE,
                          stdout=sp.PIPE, text=True) as trial:
                trial.stdin.write(json.dumps(payload)+'\n')
                trial.stdin.flush()
                self.assertEqual(json.loads(trial.stdout.readline()), {'confirm':True})
                self.wait_for(lambda: scale() == target, timeout=5)
                output, _ = trial.communicate('cancel\n', timeout=5)
                self.assertTrue(json.loads(output)['reverted'])
            self.wait_for(lambda: scale() == start, timeout=5)
            self.assertEqual(request('read')['revision'], restored['revision'])

    def test_labwc(self):
        self.exercise('labwc')

    def test_mango(self):
        self.exercise('mangowc')

    def test_mango_toml(self):
        self.exercise('mangowc',toml=True)

    def test_niri(self):
        self.exercise('niri')
