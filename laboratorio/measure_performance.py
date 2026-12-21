#!/usr/bin/env python3
"""Opt-in, isolated process measurements used by the phase-six baseline."""
from __future__ import annotations

import argparse
from contextlib import suppress
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

try:
    from laboratorio.performance_metrics import cpu_percent, write_report
except ModuleNotFoundError:  # direct `python laboratorio/measure_performance.py`
    from performance_metrics import cpu_percent, write_report


def _stat(path: Path):
    try:
        raw = path.read_text()
        tail = raw.rsplit(') ', 1)[1].split()
        return int(tail[1]), int(tail[11]) + int(tail[12])
    except (OSError, ValueError, IndexError):
        return None


def process_tree_usage(pid: int, *, proc_root=Path('/proc'), page_size=None) -> dict:
    page_size = page_size or os.sysconf('SC_PAGE_SIZE')
    pending, seen, ticks, rss = [int(pid)], set(), 0, 0
    while pending:
        current = pending.pop()
        if current in seen:
            continue
        data = _stat(proc_root / str(current) / 'stat')
        if data is None:
            raise ProcessLookupError(f'unavailable stat for {current}')
        seen.add(current)
        try:
            resident = int((proc_root / str(current) / 'statm').read_text().split()[1])
        except (OSError, ValueError, IndexError) as error:
            raise ProcessLookupError(f'unavailable statm for {current}') from error
        _, current_ticks = data
        if resident < 0 or current_ticks < 0:
            raise ValueError('invalid process counters')
        ticks += current_ticks
        rss += resident * page_size
        # Linux records children per thread. Avoid walking the host process
        # table once per child during every sample.
        for children in (proc_root / str(current) / 'task').glob('*/children'):
            try:
                pending.extend(map(int, children.read_text().split()))
            except FileNotFoundError:
                continue  # thread exited between enumeration and read
    return {'ticks': ticks, 'rss_bytes': rss, 'pids': sorted(seen)}


def _stop_group(process):
    # A launcher can exit before its worker. Signal the private process group
    # even if the leader has already returned.
    with suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGTERM)
    with suppress(subprocess.TimeoutExpired):
        process.wait(timeout=2)
    with suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGKILL)
    process.wait(timeout=2)


def run_command_timed(command, *, timeout=30, env=None, cwd=None) -> dict:
    try:
        process = subprocess.Popen(command, env=env, cwd=cwd,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   start_new_session=True)
    except OSError as error:
        return dict(status='unavailable',reason=str(error),returncode=None)
    status = 'ok'
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        status = 'timeout'
    finally:
        _stop_group(process)
    if status == 'ok' and process.returncode:
        status = 'failed'
    return {'status': status, 'returncode': process.returncode}


def measure_command(backend, scenario, command, *, duration=5, interval=.5, env=None, cwd=None) -> dict:
    if not all(math.isfinite(n) and n > 0 for n in (duration,interval)):
        raise ValueError('positive finite measurement intervals required')
    try:
        process = subprocess.Popen(command, env=env, cwd=cwd, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as error:
        return dict(backend=backend,scenario=scenario,status='unavailable',reason=str(error),samples=0,usage=[])
    samples = []
    previous = None
    ticks_per_second = os.sysconf('SC_CLK_TCK')
    deadline = time.monotonic() + duration
    stopped = False
    reason = 'process exited early'
    try:
        while time.monotonic() < deadline:
            try:
                usage = process_tree_usage(process.pid)
            except (OSError,ValueError) as error:
                reason = str(error)
                samples.append(dict(at=time.monotonic(),cpu=None,rss_bytes=None,reason=str(error)))
                break
            now = time.monotonic()
            sample = {'at': now, **usage}
            sample['cpu'] = None
            if previous and previous['pids']==usage['pids'] and usage['ticks']>=previous['ticks']:
                sample['cpu'] = cpu_percent(previous['ticks'], usage['ticks'], ticks_per_second, now-previous['at'])
            else:
                sample['reason'] = 'initial sample or process tree changed'
            previous = sample
            samples.append(sample)
            if process.poll() is not None:
                break
            time.sleep(max(0,min(interval,deadline-time.monotonic())))
        else:
            stopped = process.poll() is None
    finally:
        _stop_group(process)
    return {'backend': backend, 'scenario': scenario, 'status': 'ok' if stopped else 'failed',
            'reason': None if stopped else reason,
            'samples': len(samples), 'process': process.returncode, 'usage': samples}


def measure_backends(backends, scenario, command, *, duration=5, interval=.5, env=None, cwd=None):
    return [measure_command(backend, scenario, command, duration=duration, interval=interval,
                            env=env, cwd=cwd) for backend in backends]


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--backend', required=True, choices=('all', 'hyprland', 'niri', 'mangowc', 'labwc'))
    parser.add_argument('--scenario', default='idle')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--duration',type=float,help='seconds (default: 60 for native sessions, 5 for commands)')
    parser.add_argument('command', nargs='*')
    args = parser.parse_args(argv)
    backends = ('hyprland', 'niri', 'mangowc', 'labwc') if args.backend == 'all' else (args.backend,)
    if args.duration is None:
        args.duration = 5 if args.command else 60
    if not math.isfinite(args.duration) or args.duration<=0:
        parser.error('--duration must be positive and finite')
    if not args.command:
        sys.path.insert(0,str(Path(__file__).resolve().parent/'tests'))
        from performance_guest import run_measurement
        result = {'version':1,'reports':[]}
        for backend in backends:
            result['reports'].append(run_measurement(backend,args.duration))
            if args.output:
                write_report(args.output,result)
        if not args.output:
            print(json.dumps(result,sort_keys=True))
        return 0 if all(r['status']=='ok' for r in result['reports']) else 1
    report = (measure_backends(backends, args.scenario, args.command, duration=args.duration)
              if args.backend == 'all' else measure_command(args.backend, args.scenario, args.command, duration=args.duration))
    if args.output:
        write_report(args.output, report)
    else:
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    ok = all(row['status'] == 'ok' for row in report) if isinstance(report, list) else report['status'] == 'ok'
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
