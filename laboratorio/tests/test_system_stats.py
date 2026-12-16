#!/usr/bin/env python3
"""Testes do serviço local de métricas do Dashboard.

Execute de qualquer lugar com:

    python3 -m unittest discover -s laboratorio/tests -v

Os testes usam árvores sintéticas de ``/proc`` e ``/sys`` em diretórios
temporários.  Um caso final lê o sistema real apenas para conferir o contrato;
nada é escrito fora de ``tempfile``.
"""

from __future__ import annotations

import json
import select
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

LAB = Path(__file__).resolve().parents[1]
SCRIPT = LAB / "system_stats.py"
if str(LAB) not in sys.path:
    sys.path.insert(0, str(LAB))

import system_stats  # noqa: E402

CHAVES = {
    "cpu",
    "memory",
    "disk",
    "memoryUsed",
    "memoryTotal",
    "diskUsed",
    "diskTotal",
    "down",
    "up",
    "temperature",
    "uptime",
    "cpuName",
}


def escrever(caminho: Path, conteudo: str) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(conteudo, encoding="utf-8")


class Fixture:
    """Árvore mínima de /proc e /sys para exercitar o parser sem o sistema real."""

    def __init__(self, base: Path) -> None:
        self.proc = base / "proc"
        self.sys = base / "sys"
        escrever(self.proc / "stat", (
            "cpu  100 20 30 500 50 10 5 5 0 0\n"
            "cpu0 100 20 30 500 50 10 5 5 0 0\n"
        ))
        escrever(self.proc / "meminfo", (
            "MemTotal:        8000000 kB\n"
            "MemFree:         1000000 kB\n"
            "MemAvailable:    6000000 kB\n"
            "Buffers:          100000 kB\n"
            "Cached:          2000000 kB\n"
        ))
        escrever(self.proc / "uptime", "12345.67 99999.00\n")
        escrever(self.proc / "cpuinfo", (
            "processor\t: 0\n"
            "model name\t: AMD Ryzen 7 de Teste\n"
            "cpu MHz\t\t: 3200.000\n"
        ))
        escrever(self.proc / "net" / "dev", (
            "Inter-|   Receive                                                |  Transmit\n"
            " face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets\n"
            "    lo:    5000      10    0    0    0     0          0         0     5000      10\n"
            "  eth0:    1000      10    0    0    0     0          0         0     2000      10\n"
            "  wg0:     9000      10    0    0    0     0          0         0     9000      10\n"
        ))
        # eth0 é física; wg0 não tem o link "device" e deve ficar de fora.
        (self.sys / "class" / "net" / "eth0" / "device").mkdir(parents=True)
        (self.sys / "class" / "net" / "wg0").mkdir(parents=True)
        hwmon = self.sys / "class" / "hwmon" / "hwmon0"
        escrever(hwmon / "name", "coretemp\n")
        escrever(hwmon / "temp1_label", "Tctl\n")
        escrever(hwmon / "temp1_input", "55000\n")
        gpu = self.sys / "class" / "hwmon" / "hwmon1"
        escrever(gpu / "name", "amdgpu\n")
        escrever(gpu / "temp1_label", "edge\n")
        escrever(gpu / "temp1_input", "40000\n")
        escrever(self.sys / "class" / "thermal" / "thermal_zone0" / "type",
                 "x86_pkg_temp\n")
        escrever(self.sys / "class" / "thermal" / "thermal_zone0" / "temp",
                 "60000\n")


class TestSistema(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.fx = Fixture(self.base)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_le_cpu_agregada_e_ignora_linhas_por_nucleo(self) -> None:
        tempos = system_stats.read_cpu_times(self.fx.proc)
        self.assertIsNotNone(tempos)
        # 100+20+30+500+50+10+5+5 = 720; ocioso = idle + iowait = 550.
        self.assertEqual(tempos.total, 720)
        self.assertEqual(tempos.idle, 550)

    def test_percentual_de_cpu_usa_delta(self) -> None:
        antes = system_stats.CpuTimes(total=720, idle=550)
        depois = system_stats.CpuTimes(total=920, idle=700)
        self.assertEqual(system_stats.cpu_percent(antes, depois), 25.0)

    def test_cpu_indisponivel_ou_sem_delta_devolve_menos_um(self) -> None:
        iguais = system_stats.CpuTimes(total=720, idle=550)
        self.assertEqual(system_stats.cpu_percent(None, iguais), -1.0)
        self.assertEqual(system_stats.cpu_percent(iguais, iguais), -1.0)

    def test_memoria_usa_memavailable(self) -> None:
        total, usado = system_stats.read_memory(self.fx.proc)
        self.assertEqual(total, 8_000_000 * 1024)
        self.assertEqual(usado, 2_000_000 * 1024)

    def test_memoria_sem_memavailable_usa_fallback(self) -> None:
        escrever(self.fx.proc / "meminfo", (
            "MemTotal:        8000 kB\n"
            "MemFree:         1000 kB\n"
            "Buffers:          100 kB\n"
            "Cached:           400 kB\n"
            "SReclaimable:     200 kB\n"
        ))
        total, usado = system_stats.read_memory(self.fx.proc)
        self.assertEqual(total, 8000 * 1024)
        self.assertEqual(usado, (8000 - 1700) * 1024)

    def test_disco_le_sistema_de_arquivos_real_temporario(self) -> None:
        total, usado = system_stats.read_disk(str(self.base))
        self.assertGreater(total, 0)
        self.assertGreaterEqual(usado, 0)
        self.assertLessEqual(usado, total)

    def test_rede_soma_apenas_interface_fisica(self) -> None:
        contadores = system_stats.read_net_counters(self.fx.proc, self.fx.sys)
        self.assertIsNotNone(contadores)
        self.assertEqual(contadores.received, 1000)
        self.assertEqual(contadores.sent, 2000)

    def test_rede_sem_sys_cai_para_todas_as_nao_loopback(self) -> None:
        contadores = system_stats.read_net_counters(self.fx.proc, self.base / "vazio")
        self.assertIsNotNone(contadores)
        self.assertEqual(contadores.received, 10_000)
        self.assertEqual(contadores.sent, 11_000)

    def test_taxa_de_rede_em_bytes_por_segundo(self) -> None:
        antes = system_stats.NetCounters(received=500, sent=1000)
        depois = system_stats.NetCounters(received=2500, sent=2000)
        self.assertEqual(system_stats.net_rates(antes, depois, 0.5), (4000.0, 2000.0))

    def test_taxa_de_rede_invalida_devolve_menos_um(self) -> None:
        contadores = system_stats.NetCounters(received=1, sent=1)
        self.assertEqual(system_stats.net_rates(None, contadores, 1.0), (-1.0, -1.0))
        self.assertEqual(system_stats.net_rates(contadores, contadores, 0), (-1.0, -1.0))

    def test_temperatura_prefere_sensor_da_cpu(self) -> None:
        self.assertEqual(system_stats.read_temperature(self.fx.sys), 55.0)

    def test_temperatura_sem_sensores_devolve_menos_um(self) -> None:
        self.assertEqual(system_stats.read_temperature(self.base / "vazio"), -1.0)

    def test_temperatura_nao_confunde_nvme_gpu_ou_zona_generica_com_cpu(self) -> None:
        sys_root = self.base / "sem-cpu"
        for index, (name, label) in enumerate((("nvme", "Composite"), ("amdgpu", "CPU edge"))):
            hwmon = sys_root / "class" / "hwmon" / f"hwmon{index}"
            escrever(hwmon / "name", name + "\n")
            escrever(hwmon / "temp1_label", label + "\n")
            escrever(hwmon / "temp1_input", "62000\n")
        for index, kind in enumerate(("acpitz", "soc-thermal", "gpu-thermal")):
            zone = sys_root / "class" / "thermal" / f"thermal_zone{index}"
            escrever(zone / "type", kind + "\n")
            escrever(zone / "temp", "73000\n")
        self.assertEqual(system_stats.read_temperature(sys_root), -1.0)

        zone = sys_root / "class" / "thermal" / "thermal_zone3"
        escrever(zone / "type", "cpu0-thermal\n")
        escrever(zone / "temp", "51500\n")
        self.assertEqual(system_stats.read_temperature(sys_root), 51.5)

    def test_nome_da_cpu_vem_do_cpuinfo(self) -> None:
        self.assertEqual(
            system_stats.read_cpu_name(self.fx.proc),
            "AMD Ryzen 7 de Teste",
        )

    def test_uptime_em_segundos(self) -> None:
        self.assertEqual(system_stats.read_uptime(self.fx.proc), 12345.7)

    def test_amostra_completa_segue_o_contrato(self) -> None:
        antes = system_stats.take_counters(self.fx.proc, self.fx.sys)
        # Simula tráfego e CPU entre as duas leituras do mesmo fixture.
        escrever(self.fx.proc / "stat", (
            "cpu  150 20 40 620 60 10 5 5 0 0\n"
        ))
        escrever(self.fx.proc / "net" / "dev", (
            "Inter-|   Receive                                                |  Transmit\n"
            " face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets\n"
            "    lo:    5000      10    0    0    0     0          0         0     5000      10\n"
            "  eth0:    1100      10    0    0    0     0          0         0     2200      10\n"
            "  wg0:     9000      10    0    0    0     0          0         0     9000      10\n"
        ))
        depois = system_stats.take_counters(self.fx.proc, self.fx.sys)
        amostra = system_stats.build_sample(
            self.fx.proc, self.fx.sys, str(self.base), antes, depois, 0.5
        )
        self.assertEqual(set(amostra), CHAVES)
        self.assertAlmostEqual(amostra["cpu"], 31.6, places=1)
        self.assertAlmostEqual(amostra["memory"], 25.0, places=1)
        self.assertAlmostEqual(amostra["memoryUsed"], 1.91, places=2)
        self.assertAlmostEqual(amostra["memoryTotal"], 7.63, places=2)
        self.assertGreaterEqual(amostra["disk"], 0)
        self.assertLessEqual(amostra["disk"], 100)
        self.assertEqual(amostra["down"], 200.0)
        self.assertEqual(amostra["up"], 400.0)
        self.assertEqual(amostra["temperature"], 55.0)
        self.assertEqual(amostra["uptime"], 12345.7)
        self.assertEqual(amostra["cpuName"], "AMD Ryzen 7 de Teste")
        json.dumps(amostra)

    def test_cli_uma_linha_json(self) -> None:
        resultado = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--proc-root", str(self.fx.proc),
                "--sys-root", str(self.fx.sys),
                "--disk-path", str(self.base),
                "--sample-ms", "10",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        linhas = [linha for linha in resultado.stdout.splitlines() if linha.strip()]
        self.assertEqual(len(linhas), 1)
        amostra = json.loads(linhas[0])
        self.assertEqual(set(amostra), CHAVES)
        self.assertEqual(amostra["cpuName"], "AMD Ryzen 7 de Teste")
        self.assertEqual(resultado.stderr, "")

    def test_cli_stream_emite_mais_de_uma_linha(self) -> None:
        processo = subprocess.Popen(
            [
                sys.executable,
                str(SCRIPT),
                "--stream",
                "--interval", "0.05",
                "--sample-ms", "10",
                "--proc-root", str(self.fx.proc),
                "--sys-root", str(self.fx.sys),
                "--disk-path", str(self.base),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            linhas = []
            for _ in range(2):
                prontos, _, _ = select.select([processo.stdout], [], [], 5)
                self.assertTrue(prontos, "o stream não produziu uma linha a tempo")
                linhas.append(processo.stdout.readline())
            for linha in linhas:
                amostra = json.loads(linha)
                self.assertEqual(set(amostra), CHAVES)
                self.assertEqual(amostra["cpuName"], "AMD Ryzen 7 de Teste")
        finally:
            processo.terminate()
            processo.communicate(timeout=5)

    def test_stream_usa_somente_amostras_consecutivas_e_tempo_monotonico(self) -> None:
        readings = [
            (system_stats.CpuTimes(100, 50), system_stats.NetCounters(400, 500)),
            (system_stats.CpuTimes(200, 125), system_stats.NetCounters(2100, 1350)),
            (system_stats.CpuTimes(400, 225), system_stats.NetCounters(2900, 2950)),
        ]
        with (
            patch.object(system_stats, "take_counters", side_effect=readings) as counters,
            patch.object(system_stats, "_write_sample", side_effect=[True, True, False]) as write,
            patch.object(system_stats.time, "monotonic", side_effect=[0.0, 0.05, 1.7, 1.8, 3.3]),
            patch.object(system_stats.time, "sleep") as sleep,
        ):
            self.assertEqual(system_stats._stream(self.fx.proc, self.fx.sys, str(self.base), 1.5), 0)
        first, second, third = (call.args[0] for call in write.call_args_list)
        self.assertEqual((first["cpu"], first["down"], first["up"]), (-1.0, -1.0, -1.0))
        self.assertEqual((second["cpu"], second["down"], second["up"]), (25.0, 1000.0, 500.0))
        self.assertEqual((third["cpu"], third["down"], third["up"]), (50.0, 500.0, 1000.0))
        self.assertEqual(counters.call_count, 3)
        self.assertEqual(sleep.call_count, 2)
        self.assertAlmostEqual(sleep.call_args_list[0].args[0], 1.45)
        self.assertAlmostEqual(sleep.call_args_list[1].args[0], 1.4)

    def test_sistema_real_respeita_o_contrato(self) -> None:
        if not Path("/proc/stat").exists():
            self.skipTest("/proc/stat não existe neste ambiente")
        amostra = system_stats.collect(Path("/proc"), Path("/sys"), "/", 0.02)
        self.assertEqual(set(amostra), CHAVES)
        self.assertGreaterEqual(amostra["cpu"], -1)
        self.assertLessEqual(amostra["cpu"], 100)
        self.assertGreaterEqual(amostra["memory"], 0)
        self.assertLessEqual(amostra["memory"], 100)
        self.assertGreater(amostra["memoryTotal"], 0)
        self.assertGreaterEqual(amostra["memoryUsed"], 0)
        self.assertGreaterEqual(amostra["disk"], 0)
        self.assertLessEqual(amostra["disk"], 100)
        self.assertGreater(amostra["diskTotal"], 0)
        self.assertGreaterEqual(amostra["down"], 0)
        self.assertGreaterEqual(amostra["up"], 0)
        self.assertGreater(amostra["uptime"], 0)
        self.assertIsInstance(amostra["cpuName"], str)
        self.assertTrue(amostra["cpuName"])


if __name__ == "__main__":
    unittest.main()
