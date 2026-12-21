#!/usr/bin/env python3
"""Opt-in, isolated process measurements used by the phase-six baseline."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import time

try:
    from laboratorio.performance_metrics import cpu_percent
except ModuleNotFoundError:  # direct `python laboratorio/measure_performance.py`
    from performance_metrics import cpu_percent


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
        seen.add(current)
        data = _stat(proc_root / str(current) / 'stat')
        try:
            resident = int((proc_root / str(current) / 'statm').read_text().split()[1])
        except (OSError, ValueError, IndexError):
            resident = 0
        if data is None:
            continue
        ppid, current_ticks = data
        ticks += current_ticks
        rss += resident * page_size
        for child in proc_root.iterdir():
            if child.name.isdigit() and child.is_dir():
                child_data = _stat(child / 'stat')
                if child_data and child_data[0] == current:
                    pending.append(int(child.name))
    return {'ticks': ticks, 'rss_bytes': rss, 'pids': sorted(seen)}


def run_command_timed(command, *, timeout=30, env=None, cwd=None) -> dict:
    process = subprocess.Popen(command, env=env, cwd=cwd,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               start_new_session=True)
    status = 'ok'
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        status = 'timeout'
        try:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=2)
        except (ProcessLookupError, subprocess.TimeoutExpired):
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
    if status == 'ok' and process.returncode:
        status = 'failed'
    return {'status': status, 'returncode': process.returncode}


def measure_command(backend, scenario, command, *, duration=5, interval=.5, env=None, cwd=None) -> dict:
    process = subprocess.Popen(command, env=env, cwd=cwd, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, start_new_session=True)
    samples = []
    previous = None
    ticks_per_second = os.sysconf('SC_CLK_TCK')
    deadline = time.monotonic() + duration
    try:
        while time.monotonic() < deadline:
            usage = process_tree_usage(process.pid)
            now = time.monotonic()
            sample = {'at': now, **usage}
            sample['cpu'] = (-1.0 if previous is None else cpu_percent(
                previous['ticks'], usage['ticks'], ticks_per_second, now - previous['at']))
            previous = {'ticks': usage['ticks'], 'at': now}
            samples.append(sample)
            if process.poll() is not None:
                break
            time.sleep(interval)
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
    return {'backend': backend, 'scenario': scenario, 'status': 'ok' if process.returncode == 0 else 'failed',
            'samples': len(samples), 'process': process.returncode, 'usage': samples}


def measure_backends(backends, scenario, command, *, duration=5, interval=.5, env=None, cwd=None):
    return [measure_command(backend, scenario, command, duration=duration, interval=interval,
                            env=env, cwd=cwd) for backend in backends]


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--backend', required=True, choices=('all', 'hyprland', 'niri', 'mangowc', 'labwc'))
    parser.add_argument('--scenario', default='idle')
    parser.add_argument('--output', type=Path)
    parser.add_argument('command', nargs='+')
    args = parser.parse_args(argv)
    backends = ('hyprland', 'niri', 'mangowc', 'labwc') if args.backend == 'all' else (args.backend,)
    report = (measure_backends(backends, args.scenario, args.command)
              if args.backend == 'all' else measure_command(args.backend, args.scenario, args.command))
    if args.output:
        args.output.write_text(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + '\n')
    else:
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    ok = all(row['status'] == 'ok' for row in report) if isinstance(report, list) else report['status'] == 'ok'
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
