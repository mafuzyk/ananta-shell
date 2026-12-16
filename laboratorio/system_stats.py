#!/usr/bin/env python3
"""Métricas reais do sistema para o Dashboard do laboratório Jay.

Uso:
    python3 system_stats.py
    python3 system_stats.py --stream --interval 1.5

O modo padrão imprime **uma** linha JSON e sai.  O modo ``--stream`` imprime
uma linha imediatamente e continua imprimindo a cada ``--interval`` segundos
(até receber SIGTERM/SIGINT ou perder stdout), sempre com uma única linha por
amostra. A primeira linha não tem delta de CPU/rede; as seguintes cobrem o
intervalo real desde a amostra anterior.

Fonte dos dados: apenas arquivos locais de ``/proc`` e ``/sys`` e a biblioteca
padrão do Python.  Não usa rede, não escreve arquivos e não depende de
pacotes externos.  ``/`` é o sistema de arquivos medido por ``disk*``.

Contrato da linha JSON (todos os números são reais; ``-1`` = indisponível):

    cpu            0..100 (%)
    memory         0..100 (%)
    disk           0..100 (%)
    memoryUsed     GiB usados
    memoryTotal    GiB totais
    diskUsed       GiB usados
    diskTotal      GiB totais
    down           bytes/s recebidos
    up             bytes/s enviados
    temperature    °C
    uptime         segundos
    cpuName        string com o modelo do processador

Opções auxiliares de teste: ``--proc-root``, ``--sys-root`` e ``--disk-path``
permitem apontar para árvores sintéticas, sem tocar no sistema real.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

GIB = 1024 ** 3
CPU_SENSOR_NAMES = {
    "coretemp",
    "k10temp",
    "zenpower",
    "cpu",
    "cpu_thermal",
    "x86_pkg_temp",
}
CPU_SENSOR_LABELS = {"package", "tctl", "tdie", "cpu"}


@dataclass(frozen=True)
class CpuTimes:
    total: int
    idle: int


@dataclass(frozen=True)
class NetCounters:
    received: int
    sent: int


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def read_cpu_times(proc_root: Path) -> CpuTimes | None:
    """Lê a linha agregada ``cpu`` de /proc/stat (8 primeiros campos)."""
    for line in _read_text(proc_root / "stat").splitlines():
        if not line.startswith("cpu "):
            continue
        try:
            values = [int(part) for part in line.split()[1:9]]
        except ValueError:
            return None
        if len(values) < 5:
            return None
        return CpuTimes(total=sum(values), idle=values[3] + values[4])
    return None


def cpu_percent(previous: CpuTimes | None, current: CpuTimes | None) -> float:
    """Percentual de CPU entre duas leituras; -1 se não houver delta."""
    if previous is None or current is None:
        return -1.0
    total = current.total - previous.total
    if total <= 0:
        return -1.0
    idle = current.idle - previous.idle
    return round(_clamp(100.0 * (1.0 - idle / total), 0.0, 100.0), 1)


def read_cpu_name(proc_root: Path) -> str:
    """Modelo do processador a partir de /proc/cpuinfo, sem inventar dados."""
    fields: dict[str, str] = {}
    for line in _read_text(proc_root / "cpuinfo").splitlines():
        key, separator, value = line.partition(":")
        if separator and value.strip():
            fields.setdefault(key.strip().lower(), value.strip())
    for key in ("model name", "hardware", "processor", "cpu model", "model"):
        value = fields.get(key)
        if value and not value.isdigit():
            return " ".join(value.split())
    return platform.machine() or ""


def read_memory(proc_root: Path) -> tuple[int, int]:
    """Retorna (bytes totais, bytes usados) conforme MemTotal/MemAvailable."""
    values: dict[str, int] = {}
    for line in _read_text(proc_root / "meminfo").splitlines():
        key, separator, rest = line.partition(":")
        if not separator:
            continue
        parts = rest.split()
        if not parts:
            continue
        try:
            values[key.strip()] = int(parts[0]) * 1024
        except ValueError:
            continue
    total = values.get("MemTotal", 0)
    available = values.get("MemAvailable")
    if available is None:
        available = sum(
            values.get(key, 0)
            for key in ("MemFree", "Buffers", "Cached", "SReclaimable")
        )
    if total <= 0:
        return 0, 0
    return total, max(0, min(total, total - available))


def read_disk(path: str = "/") -> tuple[int, int]:
    """Retorna (bytes totais, bytes usados) do sistema de arquivos de ``path``."""
    try:
        stats = os.statvfs(path)
    except OSError:
        return 0, 0
    total = stats.f_blocks * stats.f_frsize
    free = stats.f_bfree * stats.f_frsize
    if total <= 0:
        return 0, 0
    return total, max(0, total - free)


def _net_interfaces(sys_root: Path) -> set[str]:
    physical: set[str] = set()
    try:
        entries = list((sys_root / "class" / "net").iterdir())
    except OSError:
        return physical
    for entry in entries:
        try:
            if (entry / "device").exists():
                physical.add(entry.name)
        except OSError:
            continue
    return physical


def read_net_counters(proc_root: Path, sys_root: Path) -> NetCounters | None:
    """Soma rx/tx das interfaces físicas (ou de todas as não-loopback)."""
    lines = _read_text(proc_root / "net" / "dev").splitlines()
    rows: dict[str, tuple[int, int]] = {}
    for line in lines:
        name, separator, rest = line.partition(":")
        if not separator:
            continue
        fields = rest.split()
        if len(fields) < 9:
            continue
        try:
            rows[name.strip()] = (int(fields[0]), int(fields[8]))
        except ValueError:
            continue
    if not rows:
        return None
    physical = _net_interfaces(sys_root)
    selected = rows.keys() & physical
    if not selected:
        selected = rows.keys() - {"lo"}
    return NetCounters(
        received=sum(rows[name][0] for name in selected),
        sent=sum(rows[name][1] for name in selected),
    )


def net_rates(
    previous: NetCounters | None,
    current: NetCounters | None,
    elapsed: float,
) -> tuple[float, float]:
    """Taxas em bytes/s; -1 quando não há amostra anterior válida."""
    if previous is None or current is None or elapsed <= 0:
        return -1.0, -1.0
    received = max(0, current.received - previous.received)
    sent = max(0, current.sent - previous.sent)
    return round(received / elapsed, 1), round(sent / elapsed, 1)


def _sensor_score(name: str, label: str) -> int:
    name = name.lower().replace("-", "_")
    if name not in CPU_SENSOR_NAMES and not re.fullmatch(r"cpu[0-9]+_thermal", name):
        # An ACPI/SoC zone or a board/GPU/NVMe channel isn't proof of CPU
        # temperature. The label alone does not identify its hardware.
        return 0
    first_word = label.lower().partition(" ")[0].rstrip(":")
    return 5 if first_word in CPU_SENSOR_LABELS else 3


def read_temperature(sys_root: Path) -> float:
    """Temperatura da CPU em °C; prioriza hwmon/thermal ligados à CPU."""
    candidates: list[tuple[int, float]] = []
    try:
        hwmons = sorted((sys_root / "class" / "hwmon").glob("hwmon*"))
    except OSError:
        hwmons = []
    for hwmon in hwmons:
        name = _read_text(hwmon / "name").strip()
        if not _sensor_score(name, ""):
            continue
        for input_path in sorted(hwmon.glob("temp*_input")):
            try:
                celsius = int(_read_text(input_path).strip()) / 1000.0
            except ValueError:
                continue
            if not -20.0 <= celsius <= 150.0:
                continue
            label = _read_text(input_path.with_name(
                input_path.name.replace("_input", "_label")
            )).strip()
            candidates.append((_sensor_score(name, label), celsius))
    try:
        zones = sorted((sys_root / "class" / "thermal").glob("thermal_zone*"))
    except OSError:
        zones = []
    for zone in zones:
        kind = _read_text(zone / "type").strip()
        score = _sensor_score(kind, "")
        if not score:
            continue
        try:
            celsius = int(_read_text(zone / "temp").strip()) / 1000.0
        except ValueError:
            continue
        if not -20.0 <= celsius <= 150.0:
            continue
        candidates.append((score, celsius))
    if not candidates:
        return -1.0
    best_score = max(score for score, _ in candidates)
    return round(max(celsius for score, celsius in candidates if score == best_score), 1)


def read_uptime(proc_root: Path) -> float:
    parts = _read_text(proc_root / "uptime").split()
    if not parts:
        return 0.0
    try:
        return round(max(0.0, float(parts[0])), 1)
    except ValueError:
        return 0.0


def take_counters(proc_root: Path, sys_root: Path) -> tuple[CpuTimes | None, NetCounters | None]:
    return read_cpu_times(proc_root), read_net_counters(proc_root, sys_root)


def build_sample(
    proc_root: Path,
    sys_root: Path,
    disk_path: str,
    previous: tuple[CpuTimes | None, NetCounters | None],
    current: tuple[CpuTimes | None, NetCounters | None],
    elapsed: float,
) -> dict[str, object]:
    """Monta o objeto do contrato a partir de duas leituras de contadores."""
    memory_total, memory_used = read_memory(proc_root)
    disk_total, disk_used = read_disk(disk_path)
    down, up = net_rates(previous[1], current[1], elapsed)
    return {
        "cpu": cpu_percent(previous[0], current[0]),
        "memory": round(100.0 * memory_used / memory_total, 1) if memory_total else -1.0,
        "disk": round(100.0 * disk_used / disk_total, 1) if disk_total else -1.0,
        "memoryUsed": round(memory_used / GIB, 2) if memory_total else -1.0,
        "memoryTotal": round(memory_total / GIB, 2) if memory_total else -1.0,
        "diskUsed": round(disk_used / GIB, 2) if disk_total else -1.0,
        "diskTotal": round(disk_total / GIB, 2) if disk_total else -1.0,
        "down": down,
        "up": up,
        "temperature": read_temperature(sys_root),
        "uptime": read_uptime(proc_root),
        "cpuName": read_cpu_name(proc_root),
    }


def collect(
    proc_root: Path,
    sys_root: Path,
    disk_path: str,
    sample_seconds: float,
) -> dict[str, object]:
    """Faz duas leituras separadas por ``sample_seconds`` e devolve a amostra."""
    previous = take_counters(proc_root, sys_root)
    started = time.monotonic()
    time.sleep(max(0.0, sample_seconds))
    current = take_counters(proc_root, sys_root)
    return build_sample(
        proc_root,
        sys_root,
        disk_path,
        previous,
        current,
        time.monotonic() - started,
    )


def _write_sample(sample: dict[str, object]) -> bool:
    line = json.dumps(sample, ensure_ascii=False, separators=(",", ":"))
    try:
        sys.stdout.write(line + "\n")
        sys.stdout.flush()
    except (BrokenPipeError, OSError):
        return False
    return True


def _stream(
    proc_root: Path,
    sys_root: Path,
    disk_path: str,
    interval: float,
) -> int:
    previous: tuple[CpuTimes | None, NetCounters | None] = (None, None)
    previous_at: float | None = None
    while True:
        started = time.monotonic()
        current = take_counters(proc_root, sys_root)
        elapsed = started - previous_at if previous_at is not None else 0.0
        sample = build_sample(proc_root, sys_root, disk_path, previous, current, elapsed)
        if not _write_sample(sample):
            return 0
        previous, previous_at = current, started
        remaining = interval - (time.monotonic() - started)
        if remaining > 0:
            time.sleep(remaining)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Métricas locais de CPU, memória, disco, rede e temperatura.",
    )
    parser.add_argument("--stream", action="store_true", help="emite continuamente")
    parser.add_argument("--interval", type=float, default=1.5,
                        help="segundos entre amostras no modo --stream (padrão: 1.5)")
    parser.add_argument("--sample-ms", type=float, default=120.0,
                        help="janela de medição da linha avulsa, em ms (padrão: 120)")
    parser.add_argument("--proc-root", default="/proc", help="raiz de /proc")
    parser.add_argument("--sys-root", default="/sys", help="raiz de /sys")
    parser.add_argument("--disk-path", default="/", help="ponto de montagem medido")
    args = parser.parse_args(argv)
    if not math.isfinite(args.interval) or args.interval <= 0:
        parser.error("--interval deve ser maior que zero")
    if not math.isfinite(args.sample_ms) or args.sample_ms <= 0:
        parser.error("--sample-ms deve ser maior que zero")
    proc_root = Path(args.proc_root)
    sys_root = Path(args.sys_root)
    sample_seconds = args.sample_ms / 1000.0
    if args.stream:
        try:
            return _stream(
                proc_root, sys_root, args.disk_path, args.interval
            )
        except KeyboardInterrupt:
            return 0
    return 0 if _write_sample(collect(
        proc_root, sys_root, args.disk_path, sample_seconds
    )) else 0


if __name__ == "__main__":
    raise SystemExit(main())
