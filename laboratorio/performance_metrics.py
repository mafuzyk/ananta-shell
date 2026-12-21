"""Small, dependency-free contract for comparable compositor measurements."""
from __future__ import annotations

import json
import math
import os
import statistics
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, Mapping


@dataclass(frozen=True)
class Sample:
    cpu: float
    memory: float
    launcher_ms: float
    settings_ms: float

    def __post_init__(self) -> None:
        for name in ('cpu', 'memory'):
            value = getattr(self, name)
            if isinstance(value, bool) or not math.isfinite(value) or not 0 <= value <= 100:
                raise ValueError(f'{name} must be a finite percentage between 0 and 100')
        for name in ('launcher_ms', 'settings_ms'):
            value = getattr(self, name)
            if isinstance(value, bool) or not math.isfinite(value) or value < 0:
                raise ValueError(f'{name} must be a finite non-negative duration')


def _percentile(values: list[float], percentile: float) -> float:
    ordered = sorted(values)
    rank = max(1, math.ceil(percentile * len(ordered))) - 1
    return ordered[rank]


def _metric(values: list[float]) -> dict[str, float]:
    return {
        'min': min(values),
        'max': max(values),
        'mean': statistics.fmean(values),
        'median': statistics.median(values),
        'p95': _percentile(values, .95),
    }


def summarize(backend: str, scenario: str, samples: Iterable[Sample]) -> dict:
    rows = list(samples)
    if not backend or not scenario or not rows:
        raise ValueError('backend, scenario and at least one sample are required')
    data = {name: [getattr(row, name) for row in rows]
            for name in ('cpu', 'memory', 'launcher_ms', 'settings_ms')}
    return {
        'backend': backend,
        'scenario': scenario,
        'status': 'ok',
        'samples': len(rows),
        'metrics': {name: _metric(values) for name, values in data.items()},
    }


def compare(reports: Iterable[Mapping], *, backends=('hyprland', 'niri', 'mangowc', 'labwc')) -> dict:
    by_backend = {report['backend']: dict(report) for report in reports}
    result = {'backends': {}}
    for backend in backends:
        result['backends'][backend] = by_backend.get(
            backend, {'backend': backend, 'status': 'unavailable', 'reason': 'no report'})
    return result


def write_report(path: str | os.PathLike, report: Mapping) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name('.' + target.name + '.tmp')
    temporary.write_text(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + '\n')
    os.replace(temporary, target)
