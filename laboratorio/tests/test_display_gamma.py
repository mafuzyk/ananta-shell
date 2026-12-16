"""Curvas puras e negações do helper de gamma, sem abrir conexão Wayland.

O binário é compilado em um diretório descartável em /tmp e sempre executado
com ambiente sanitizado (XDG_RUNTIME_DIR/WAYLAND_DISPLAY apontando para um
diretório temporário sem compositor). Nenhum teste daqui fala com o desktop.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
import unittest

LAB = Path(__file__).resolve().parents[1]
SOURCE = LAB / "display_gamma.c"
PROTOCOL_XML = LAB / "protocols" / "wlr-gamma-control-unstable-v1.xml"
TOOL_PATH = "/usr/bin:/bin"
EIGHTHS = (0, 1, 2, 4, 6, 7, 8)
STATE: dict[str, object] = {}


def sample_indices(size: int) -> list[int]:
    out: list[int] = []
    for eighth in EIGHTHS:
        idx = (size - 1) * eighth // 8
        if not out or out[-1] != idx:
            out.append(idx)
    return out


def round_half_away(value: float) -> int:
    return int(math.floor(value + 0.5))


def clean_env() -> dict[str, str]:
    tmp = str(STATE["tmp"])
    return {
        "PATH": TOOL_PATH,
        "LC_ALL": "C",
        "TMPDIR": tmp,
        "XDG_RUNTIME_DIR": tmp,
        "WAYLAND_DISPLAY": "ananta-sem-compositor",
    }


def setUpModule() -> None:
    for tool in ("wayland-scanner", "cc"):
        if shutil.which(tool, path=TOOL_PATH) is None:
            raise unittest.SkipTest(f"{tool} indisponível")
    root = Path(tempfile.mkdtemp(prefix="ananta-gamma-teste-", dir="/tmp"))
    os.chmod(root, 0o700)
    STATE["root"] = root
    STATE["tmp"] = root / "run"
    Path(STATE["tmp"]).mkdir(mode=0o700)
    build_env = {"PATH": TOOL_PATH, "LC_ALL": "C", "TMPDIR": str(root)}
    header = root / "wlr-gamma-control-unstable-v1-client-protocol.h"
    code = root / "wlr-gamma-control-unstable-v1-protocol.c"
    exe = root / "ananta-gamma"
    try:
        for args in (
            ["wayland-scanner", "client-header", str(PROTOCOL_XML), str(header)],
            ["wayland-scanner", "private-code", str(PROTOCOL_XML), str(code)],
            [
                "cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-O2",
                "-I", str(root), str(SOURCE), str(code),
                "-lwayland-client", "-lm", "-o", str(exe),
            ],
        ):
            subprocess.run(args, cwd=root, env=build_env, check=True,
                           capture_output=True, text=True, timeout=60)
    except Exception:
        shutil.rmtree(root, ignore_errors=True)
        raise
    exe.chmod(0o500)
    STATE["exe"] = exe


def tearDownModule() -> None:
    root = STATE.get("root")
    if root is not None:
        shutil.rmtree(root, ignore_errors=True)


def run_helper(args, env_overrides=None, cwd=None, timeout=10):
    env = clean_env()
    for key, value in (env_overrides or {}).items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    return subprocess.run(
        [str(STATE["exe"]), *args], env=env, cwd=cwd or STATE["tmp"],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout,
    )


def parse_single_json(proc) -> dict:
    lines = proc.stdout.splitlines()
    if len(lines) != 1 or not proc.stdout.endswith("\n"):
        raise AssertionError(f"esperava uma linha JSONL, veio {proc.stdout!r}")
    return json.loads(lines[0])


def curve(size: int, gamma: str, kelvin: str, dim: str) -> dict:
    proc = run_helper(["--curve", str(size), gamma, kelvin, dim])
    if proc.returncode != 0:
        raise AssertionError(f"--curve falhou: rc={proc.returncode} out={proc.stdout!r}")
    data = parse_single_json(proc)
    if data["size"] != size or data["dim"] != int(dim) or data["kelvin"] != int(kelvin):
        raise AssertionError(f"eco inesperado: {data}")
    if not math.isclose(data["gamma"], float(gamma), rel_tol=1e-9, abs_tol=1e-9):
        raise AssertionError(f"gamma inesperado: {data}")
    if [s["i"] for s in data["samples"]] != sample_indices(size):
        raise AssertionError(f"amostras inesperadas para {size}: {data}")
    return data


def failed_input(proc) -> None:
    if proc.returncode == 0:
        raise AssertionError("negação terminou com sucesso")
    if proc.stdout != '{"event":"failed","reason":"input"}\n':
        raise AssertionError(f"saída de negação inesperada: {proc.stdout!r}")


class CurveTests(unittest.TestCase):
    def test_branco_neutro_exato_em_1_6500_100(self):
        for size in (2, 16, 256, 4096):
            data = curve(size, "1", "6500", "100")
            self.assertGreaterEqual(data["gamma"], 1.0)
            self.assertLessEqual(data["gamma"], 1.0)
            for sample in data["samples"]:
                i = sample["i"]
                expected = round_half_away(65535.0 * i / (size - 1))
                self.assertEqual(sample["r"], expected, (size, i))
                self.assertEqual(sample["g"], expected, (size, i))
                self.assertEqual(sample["b"], expected, (size, i))
            self.assertEqual(data["samples"][0]["r"], 0)
            self.assertEqual(data["samples"][-1]["r"], 65535)

    def test_curvas_monotonas_e_limites(self):
        for size in (2, 17, 256):
            for gamma in ("0.5", "0.8", "1", "1.5", "2"):
                for kelvin in ("2000", "3200", "5000", "6500"):
                    for dim in ("10", "55", "100"):
                        with self.subTest(size=size, gamma=gamma, kelvin=kelvin, dim=dim):
                            data = curve(size, gamma, kelvin, dim)
                            samples = data["samples"]
                            for channel in ("r", "g", "b"):
                                values = [s[channel] for s in samples]
                                self.assertTrue(all(0 <= v <= 65535 for v in values))
                                self.assertEqual(values, sorted(values))
                            self.assertEqual(
                                (samples[0]["r"], samples[0]["g"], samples[0]["b"]),
                                (0, 0, 0),
                            )
                            top = round_half_away(65535.0 * int(dim) / 100.0)
                            self.assertEqual(samples[-1]["r"], top)
                            self.assertLessEqual(samples[-1]["g"], top)
                            self.assertLessEqual(samples[-1]["b"], top)
                            if kelvin == "6500" and dim == "100":
                                self.assertEqual(samples[-1]["g"], 65535)
                                self.assertEqual(samples[-1]["b"], 65535)

    def test_gamma_maior_clareia_medios(self):
        size = 256
        mid = (size - 1) * 4 // 8
        tops = {}
        for gamma in ("0.5", "1", "1.5", "2"):
            data = curve(size, gamma, "6500", "100")
            tops[gamma] = {s["i"]: s for s in data["samples"]}
            for s in data["samples"]:
                if s["i"] == 0 or s["i"] == size - 1:
                    continue
                expected = round_half_away(65535.0 * (s["i"] / (size - 1)) ** (1.0 / float(gamma)))
                for channel in ("r", "g", "b"):
                    self.assertEqual(s["r"], s["g"])
                    self.assertEqual(s["g"], s["b"])
                    self.assertLessEqual(abs(s[channel] - expected), 1, (gamma, s))
            self.assertEqual(tops[gamma][size - 1]["r"], 65535)
            self.assertEqual(tops[gamma][0]["r"], 0)
        mid_values = [tops[g][mid]["r"] for g in ("0.5", "1", "1.5", "2")]
        self.assertEqual(mid_values, sorted(mid_values))
        self.assertEqual(len(set(mid_values)), 4)
        self.assertGreater(mid_values[-1], 65535 // 2)
        self.assertLess(mid_values[0], mid_values[1])
        for idx in (sample_indices(size)[1], mid, sample_indices(size)[-2]):
            values = [tops[g][idx]["r"] for g in ("0.5", "1", "1.5", "2")]
            self.assertEqual(values, sorted(values))
            self.assertLess(values[0], values[-1])

    def test_temperatura_aquece_gradualmente(self):
        size = 256
        kelvins = (6500, 6400, 5500, 4500, 3500, 2700, 2000)
        rows = []
        for kelvin in kelvins:
            data = curve(size, "1", str(kelvin), "100")
            rows.append({s["i"]: s for s in data["samples"]})
        self.assertEqual({row[0]["r"] for row in rows}, {0})
        self.assertEqual({row[0]["g"] for row in rows}, {0})
        self.assertEqual({row[0]["b"] for row in rows}, {0})
        for idx in sample_indices(size)[1:]:
            reds = [row[idx]["r"] for row in rows]
            greens = [row[idx]["g"] for row in rows]
            blues = [row[idx]["b"] for row in rows]
            self.assertEqual(len(set(reds)), 1, idx)
            self.assertEqual(greens, sorted(greens, reverse=True), idx)
            self.assertEqual(blues, sorted(blues, reverse=True), idx)
            for a, b in zip(greens, greens[1:]):
                self.assertGreater(a, b, idx)
            for a, b in zip(blues, blues[1:]):
                self.assertGreater(a, b, idx)
            self.assertGreaterEqual(rows[0][idx]["g"], rows[0][idx]["b"], idx)
            self.assertGreaterEqual(rows[0][idx]["r"], rows[0][idx]["g"], idx)
        neutral = rows[0]
        for sample in neutral.values():
            self.assertEqual(sample["r"], sample["g"])
            self.assertEqual(sample["g"], sample["b"])
        # 6500K é o único ponto neutro da série.
        warm_top = rows[-1][size - 1]
        self.assertEqual(warm_top["r"], 65535)
        self.assertLess(warm_top["g"], warm_top["r"])
        self.assertLess(warm_top["b"], warm_top["g"])

    def test_dim_escala_os_canais(self):
        size = 256
        base = {s["i"]: s for s in curve(size, "1.25", "3800", "100")["samples"]}
        for dim in (10, 25, 60, 90):
            data = curve(size, "1.25", "3800", str(dim))
            for sample in data["samples"]:
                reference = base[sample["i"]]
                for channel in ("r", "g", "b"):
                    expected = reference[channel] * dim / 100.0
                    self.assertLessEqual(abs(sample[channel] - expected), 1.0,
                                         (dim, sample["i"], channel))
        mid = (size - 1) * 4 // 8
        dim10 = {s["i"]: s for s in curve(size, "1.25", "3800", "10")["samples"]}
        for channel in ("r", "g", "b"):
            self.assertGreater(base[mid][channel], 0)
            self.assertLess(dim10[mid][channel], base[mid][channel])
            self.assertAlmostEqual(dim10[mid][channel] / base[mid][channel], 0.10, delta=0.01)

    def test_curve_limites_validos(self):
        for args in (("2", "0.5", "2000", "10"), ("65536", "2", "6500", "100")):
            proc = run_helper(["--curve", *args])
            self.assertEqual(proc.returncode, 0, proc.stdout)
            self.assertEqual(parse_single_json(proc)["size"], int(args[0]))

    def test_curve_nao_exige_ambiente_de_ativacao(self):
        proc = run_helper(["--curve", "16", "1", "6500", "100"])
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout.count("\n"), 1)
        self.assertEqual(parse_single_json(proc)["samples"][-1]["r"], 65535)

    def test_curve_argumentos_invalidos(self):
        cases = [
            ["--curve"],
            ["--curve", "16", "1", "6500"],
            ["--curve", "16", "1", "6500", "100", "sobra"],
            ["--curve", "0", "1", "6500", "100"],
            ["--curve", "1", "1", "6500", "100"],
            ["--curve", "65537", "1", "6500", "100"],
            ["--curve", "16.0", "1", "6500", "100"],
            ["--curve", "abc", "1", "6500", "100"],
            ["--curve", "16", "0.49", "6500", "100"],
            ["--curve", "16", "2.01", "6500", "100"],
            ["--curve", "16", "nan", "6500", "100"],
            ["--curve", "16", "inf", "6500", "100"],
            ["--curve", "16", "1,5", "6500", "100"],
            ["--curve", "16", "1", "1999", "100"],
            ["--curve", "16", "1", "6501", "100"],
            ["--curve", "16", "1", "2700.0", "100"],
            ["--curve", "16", "1", "6500", "9"],
            ["--curve", "16", "1", "6500", "101"],
            ["--curve", "16", "1", "6500", "50.5"],
        ]
        for args in cases:
            with self.subTest(args=args):
                failed_input(run_helper(args))


class GateTests(unittest.TestCase):
    def valid_env(self):
        return {"JAY_SHELL_SESSION": "1", "ANANTA_GAMMA_HELPER": str(STATE["exe"])}

    def test_negado_sem_ambiente_de_ativacao(self):
        for extra in (
            {},
            {"JAY_SHELL_SESSION": "1"},
            {"ANANTA_GAMMA_HELPER": str(STATE["exe"])},
        ):
            with self.subTest(extra=extra):
                failed_input(run_helper(["--output", "DP-1"], extra))

    def test_negado_sessao_diferente_de_1(self):
        for session in ("0", "true", "", "1 ", "yes", "2"):
            with self.subTest(session=session):
                env = self.valid_env()
                env["JAY_SHELL_SESSION"] = session
                failed_input(run_helper(["--output", "DP-1"], env))

    def test_negado_helper_que_nao_e_o_proprio_executavel(self):
        root = Path(STATE["root"])
        copy = root / "copia-gamma"
        shutil.copy2(STATE["exe"], copy)
        copy.chmod(0o500)
        other_link = root / "atalho-para-outro"
        if not other_link.exists():
            other_link.symlink_to("/bin/true")
        bad = (
            "ananta-gamma",  # relativo, mesmo com cwd no diretório do binário
            str(STATE["exe"]) + "/",
            "/bin/true",
            str(other_link),
            str(copy),
            str(root / "nao-existe"),
            str(STATE["tmp"]),
            " " + str(STATE["exe"]),
        )
        for value in bad:
            with self.subTest(helper=value):
                failed_input(run_helper(
                    ["--output", "DP-1"],
                    {"JAY_SHELL_SESSION": "1", "ANANTA_GAMMA_HELPER": value},
                    cwd=STATE["root"],
                ))

    def test_helper_symlink_para_o_proprio_executavel_usa_realpath(self):
        link = Path(STATE["root"]) / "atalho-gamma"
        if not link.exists():
            link.symlink_to(STATE["exe"])
        env = self.valid_env()
        env["ANANTA_GAMMA_HELPER"] = str(link)
        proc = run_helper(["--output", "DP-1"], env)
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(parse_single_json(proc),
                         {"event": "failed", "reason": "disconnected"})

    def test_negado_argumentos_de_saida(self):
        cases = [
            [],
            ["--output"],
            ["--output", ""],
            ["--out", "DP-1"],
            ["--output", "DP-1", "extra"],
            ["--output", "DP-1", "--output", "DP-2"],
            ["--curvex", "16", "1", "6500", "100"],
            ["--output", "DP\n1"],
            ["--output", "DP\t1"],
            ["--output", "A" * 257],
        ]
        for args in cases:
            with self.subTest(args=args):
                failed_input(run_helper(args, self.valid_env()))

    def test_negacao_nao_abre_conexao_com_o_socket_do_compositor(self):
        tmp = str(STATE["tmp"])
        name = "wayland-ananta-negado"
        sock_path = os.path.join(tmp, name)
        if os.path.exists(sock_path):
            os.unlink(sock_path)
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(server.close)
        server.bind(sock_path)
        server.listen(4)
        server.setblocking(False)
        base = clean_env()
        base["WAYLAND_DISPLAY"] = name
        denied = [
            ([], {}),
            (["--output", "DP-1"], {}),
            (["--output", "DP-1"], {"JAY_SHELL_SESSION": "1"}),
            (["--output", "DP-1"], {"JAY_SHELL_SESSION": "1", "ANANTA_GAMMA_HELPER": "/bin/true"}),
            (["--output", "DP-1"], {"JAY_SHELL_SESSION": "0", "ANANTA_GAMMA_HELPER": str(STATE["exe"])}),
            (["--output", ""], {"JAY_SHELL_SESSION": "1", "ANANTA_GAMMA_HELPER": str(STATE["exe"])}),
        ]
        for args, extra in denied:
            with self.subTest(args=args, extra=extra):
                env = dict(base)
                env.update(extra)
                proc = subprocess.run(
                    [str(STATE["exe"]), *args], env=env, cwd=tmp, stdin=subprocess.DEVNULL,
                    capture_output=True, text=True, timeout=10,
                )
                failed_input(proc)
                with self.assertRaises(BlockingIOError):
                    server.accept()
        os.unlink(sock_path)

    def test_sem_compositor_falha_disconnected_sem_bloquear(self):
        env = self.valid_env()
        started = time.monotonic()
        proc = run_helper(["--output", "DP-1"], env, timeout=5)
        elapsed = time.monotonic() - started
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, '{"event":"failed","reason":"disconnected"}\n')
        self.assertLess(elapsed, 3.0)

    def test_hyprland_daily_opt_in_gate_accepts_full_contract_and_rejects_partial(self):
        base = {
            "ANANTA_DAILY": "1",
            "ANANTA_HARDWARE": "1",
            "ANANTA_SESSION_BACKEND": "hyprland",
            "ANANTA_SESSION_ROLE": "attached",
            "ANANTA_DESKTOP": "1",
            "ANANTA_GAMMA_HELPER": str(STATE["exe"]),
        }
        proc = run_helper(["--output", "HDMI-A-1"], base, timeout=5)
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(parse_single_json(proc),
                         {"event": "failed", "reason": "disconnected"})
        for key in ("ANANTA_DAILY", "ANANTA_HARDWARE", "ANANTA_SESSION_BACKEND",
                    "ANANTA_SESSION_ROLE", "ANANTA_DESKTOP", "ANANTA_GAMMA_HELPER"):
            broken = dict(base)
            broken.pop(key)
            with self.subTest(missing=key):
                failed_input(run_helper(["--output", "HDMI-A-1"], broken))
        for bad_key, bad_val in (("MAFU_NESTED", "1"), ("WAYLAND_SOCKET", "3"),
                                 ("JAY_SHELL_SESSION", "1"), ("ANANTA_SESSION_ROLE", "lab"),
                                 ("ANANTA_SESSION_BACKEND", "jay")):
            broken = dict(base, **{bad_key: bad_val})
            with self.subTest(bad=bad_key):
                failed_input(run_helper(["--output", "HDMI-A-1"], broken))


class ProtocolContractTests(unittest.TestCase):
    def test_qml_envia_linha_com_prefixo_gamma_aceito_pelo_helper(self):
        qml = (LAB / "DisplayDevice.qml").read_text()
        self.assertIn('ramp.write("GAMMA " + gamma.toFixed(2) + " " + kelvin + " " + dim + "\\n")', qml)
        helper = SOURCE.read_text()
        self.assertIn('strcmp(cmd, "GAMMA") != 0', helper)
        line = "GAMMA " + format(1.2, ".2f") + " " + str(3800) + " " + str(80) + "\n"
        self.assertEqual(line, "GAMMA 1.20 3800 80\n")
        self.assertEqual(len(line.split()), 4)


if __name__ == "__main__":
    unittest.main()
