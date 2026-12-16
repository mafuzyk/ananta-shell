#!/usr/bin/env python3
"""Summarize unfiltered MEDIDAS lines produced by validar_jay.py --medir."""
import argparse
import json
import math
from pathlib import Path
from statistics import mean, median

GROUPS = ("menu", "dashboard", "wallpaper", "icons", "photos")


def read(paths):
    runs = []
    for path in paths:
        lines = [line[8:] for line in path.read_text(encoding="utf-8").splitlines()
                 if line.startswith("MEDIDAS ")]
        if not lines:
            raise ValueError(f"Sem sessão completa em {path}")
        for line in lines:
            run = json.loads(line)
            if set(run["ciclos"]) != set(GROUPS) or any(len(c) != 8 for c in run["ciclos"].values()):
                raise ValueError(f"Ciclos incompletos em {path}")
            runs.append(run)
    if len({(r["apps"], r["hz"]) for r in runs}) != 1:
        raise ValueError("Não misture contagens de apps ou resoluções de CPU diferentes")
    return runs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", type=Path, nargs="+")
    runs = read(parser.parse_args().logs)
    print(f"{len(runs)} sessões completas; {runs[0]['apps']} apps; {runs[0]['hz']} ticks/s")
    for label in ("inicial", "final"):
        idle = [r[label] for r in runs]
        cpu = 100 * sum(i["cpu"] for i in idle) / sum(i["s"] for i in idle)
        print(f"{label}: PSS {median(i['Pss'] for i in idle):.2f} MiB, "
              f"RSS {median(i['Rss'] for i in idle):.2f} MiB, CPU {cpu:.3f}%")
    print("ciclo: 1ª chamada; p50/p95 quentes; CPU média própria+filhos (ms); PSS aberto/fechado (MiB)")
    for name in GROUPS:
        groups = [r["ciclos"][name] for r in runs]
        warm = [c for g in groups for c in g[1:]]
        times = sorted(c["ms"] for c in warm)
        p95 = times[math.ceil(.95 * len(times))-1]
        print(f"{name}: {median(g[0]['ms'] for g in groups):g}; {median(times):g}/{p95}; "
              f"{1000*mean(c['cpu'] for c in warm):.1f}+{1000*mean(c['filhos'] for c in warm):.1f}; "
              f"{median(c['aberto'] for c in warm):.2f}/{median(c['fechado'] for c in warm):.2f}")


if __name__ == "__main__":
    main()
