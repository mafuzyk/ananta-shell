"""Opt-in Wayland benchmark. Only the disposable copy gets the probe IPC."""
import os
from pathlib import Path
import shutil
import subprocess as sp
import tempfile
import time

from test_portable_session import NativeSessionTests, ROOT
import daily_install
from measure_performance import process_tree_usage
from performance_metrics import cpu_percent, _metric


PROBE = '''
    IpcHandler {
        target: "benchmark"
        function ready(): bool { return root.desktopMode && options.ready && root.displays.length > 0 }
        function launcher(): void { desktop.open("menu", false) }
        function settings(): void { lab.showSettings("looks") }
        function reset(): void { desktop.dismiss(); root.expanded=false }
        function state(): string {
            if (root.expanded && root.settingsPresence >= .999) return "settings"
            if (desktop.page === "menu" && desktop.currentMenu && desktop.retreat <= .001) return "launcher"
            return !desktop.presented && root.settingsPresence <= .001 ? "idle" : "transition"
        }
        function pid(): int { return Quickshell.processId }
    }
'''


def _stop_compositor(cli, env):
    try:
        sp.run([cli, 'stop'], env=env, timeout=8, capture_output=True)
    except (OSError,sp.TimeoutExpired):
        pass


def start(guest, backend):
    env = guest.env
    # Hyprland includes its full instance signature in the Unix socket name.
    guest.rt = Path(guest.stack.enter_context(tempfile.TemporaryDirectory(prefix='mafu-',dir='/tmp')))
    env.update(XDG_RUNTIME_DIR=str(guest.rt), LP_NUM_THREADS='2', GSETTINGS_BACKEND='memory')
    src = guest.home/'source'
    for relative, path in daily_install.payload(ROOT):
        (src/relative).parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(path,src/relative)
    qml = src/'laboratorio/shell.qml'
    text = qml.read_text()
    qml.write_text(text[:text.rindex('}')] + PROBE + '}\n')
    parent = None
    if backend in ('hyprland','niri'):
        base = guest.home/'parent'
        base.mkdir()
        guest.launch(['labwc','-C',str(base)],WLR_RENDERER='gles2',WLR_RENDERER_ALLOW_SOFTWARE='1')
        parent = guest.display()
        env['WAYLAND_DISPLAY'] = parent
    if backend == 'hyprland':
        for name in ('home','state','config','cache','data'):
            (guest.rt/name).mkdir(mode=0o700)
        env.update(HOME=str(guest.rt/'home'),XDG_STATE_HOME=str(guest.rt/'state'),
                   XDG_CONFIG_HOME=str(guest.rt/'config'),XDG_CACHE_HOME=str(guest.rt/'cache'),
                   XDG_DATA_HOME=str(guest.rt/'data'))
        conf = guest.home/'hyprland.lua'
        conf.write_text('hl.config({xwayland={enabled=false}})\n')
        guest.launch(['Hyprland','--config',str(conf)], HYPRLAND_NO_SD_NOTIFY='1',
                     HYPRLAND_NO_SD_VARS='1',HYPRLAND_NO_PRELOAD='1',HYPRLAND_NO_RT='1',WLR_BACKENDS='wayland')
        env.update(WAYLAND_DISPLAY=guest.display(parent),HYPRLAND_INSTANCE_SIGNATURE=next((guest.rt/'hypr').iterdir()).name,
                   ANANTA_SESSION_ROLE='lab',ANANTA_SESSION_BACKEND=backend,ANANTA_DESKTOP='1',
                   ANANTA_COMPOSITOR_EXE=shutil.which('Hyprland',path=env['PATH']),MAFU_NESTED='1',ANANTA_GUEST='1')
        lab = src/'laboratorio'
        guest.launch(['qs','-n','-p',str(lab)])
    else:
        sp.run([ROOT/'install','--local','--repair','--no-session-services','--source',src,'--compositor',backend],
               cwd=guest.home,env=env,capture_output=True,check=True,timeout=15)
        cli = guest.home/'.local/bin'/('ananta-'+backend)
        lab = cli.resolve().parent/'laboratorio'
        guest.launch(['mango' if backend=='mangowc' else backend])
        env['WAYLAND_DISPLAY'] = guest.display(parent)
        guest.stack.callback(_stop_compositor,cli,env)

    def call(action):
        result = sp.run(['qs','ipc','-p',str(lab),'call','benchmark',action],env=env,
                        cwd=guest.home,capture_output=True,text=True,timeout=3)
        if result.returncode:
            return None
        return result.stdout.strip()

    guest.wait_for(lambda:call('ready')=='true',timeout=15)
    return call


def run_measurement(backend, duration, repeats=5):
    report = dict(backend=backend,status='unavailable',metrics={},samples={},duration_seconds=duration)
    if not os.environ.get('ANANTA_TEST_PREFIX'):
        return report | {'reason':'set ANANTA_TEST_PREFIX to a native compositor prefix'}
    guest = NativeSessionTests()
    try:
        guest.setUp()
        call = start(guest,backend)
        pid = int(call('pid'))
        def wait(state):
            deadline = time.monotonic()+5
            while time.monotonic()<deadline:
                if call('state')==state:
                    return
                time.sleep(.02)
            raise TimeoutError(state)

        call('reset')
        wait('idle')
        time.sleep(2)
        for scenario in ('idle','launcher','settings','long_session'):
            if scenario in ('launcher','settings'):
                values = report['samples'][scenario+'_ms'] = []
                for _ in range(repeats):
                    begin = time.monotonic()
                    call(scenario)
                    wait(scenario)
                    values.append(round(1000*(time.monotonic()-begin),2))
                    call('reset')
                    wait('idle')
                report['metrics'][scenario+'_ms'] = _metric(values)
                continue
            rows = report['samples'][scenario] = []
            end = time.monotonic() + (duration if scenario=='long_session' else 5)
            while time.monotonic()<end:
                usage = process_tree_usage(pid)
                now = time.monotonic()
                usage.update(at=now,cpu=None)
                if rows and rows[-1]['pids']==usage['pids'] and usage['ticks']>=rows[-1]['ticks']:
                    usage['cpu']=cpu_percent(rows[-1]['ticks'],usage['ticks'],os.sysconf('SC_CLK_TCK'),now-rows[-1]['at'])
                else:
                    usage['reason']='initial sample or process tree changed'
                rows.append(usage)
                time.sleep(.5 if scenario=='idle' else min(5,duration/10))
            for field in ('cpu','rss_bytes'):
                values=[r[field] for r in rows if r[field] is not None]
                if not values:
                    raise ValueError('no valid '+field+' samples')
                report['metrics'][scenario+'_'+field]=_metric(values)
        report['status']='ok'
    except (sp.TimeoutExpired,TimeoutError) as exc:
        report.update(status='timeout',reason=str(exc)[:240])
    except (OSError,ValueError,TypeError,AssertionError,sp.CalledProcessError,StopIteration) as exc:
        report['reason']=type(exc).__name__+': '+str(exc)[-300:]
    finally:
        guest.doCleanups()
    return report
