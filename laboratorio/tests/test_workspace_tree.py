"""Jay workspace snapshots with local fixtures and unconnected test sockets."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

LAB = Path(__file__).resolve().parents[1]
if str(LAB) not in sys.path:
    sys.path.insert(0, str(LAB))
import workspace_tree as tree


def rect(x=-200, y=50, w=200, h=100):
    return dict(x1=x, y1=y, width=w, height=h)


def window(title="Estação", **options):
    return {"type": "xdg-toplevel", "position": rect(), "title": title,
            "app_id": "org.example.App", "visible": True, **options}


def workspace(*children, **options):
    return {"type": "workspace", "workspace": "1", "children": list(children),
            "position": rect(), **options}


def desktop(*children):
    return {"type": "display", "children": [
        {"type": "output", "output": "DP-1", "position": rect(), "children": list(children)},
        {"type": "output", "output": "DP-2", "children": [workspace(window("Outro monitor"))]},
    ]}


class Geometry(unittest.TestCase):
    def test_clips_to_usable_bounds_in_logical_coordinates(self):
        snapshot = desktop(workspace(
            window("esquerda", position=rect(-220, 20, 70, 55)),
            window("direita", position=rect(-75, 90, 210, 70)),
            window("fora", position=rect(10, 90, 20, 20)),
        ))
        tiles = tree.windows(snapshot, "DP-1")
        self.assertEqual([t["title"] for t in tiles], ["esquerda", "direita"])
        self.assertEqual([tuple(t[k] for k in "xywh") for t in tiles],
                         [(0, 0, .25, .25), (.625, .4, .375, .6)])
        self.assertEqual(tree.windows(snapshot, "DP-2")[0]["title"], "Outro monitor")
        self.assertEqual(tree.windows(snapshot, "DP-3"), [])

    def test_hidden_siblings_first_with_floating_and_nested_windows(self):
        floating = {"type": "float", "children": [
            window("X11", type="x-window", app_id="", x_class="Teste", visible=False)]}
        container = {"type": "container", "children": [window("Atual"), floating]}
        a, b = tree.windows(desktop(workspace(container, workspace="Trabalho", position=None)), "DP-1")
        self.assertEqual((a["app"], a["visible"], a["space"]), ("Teste", False, "Trabalho"))
        self.assertEqual((b["title"], b["visible"]), ("Atual", True))

    def test_only_normal_workspaces_and_matching_client_windows(self):
        screen = desktop(workspace(
            {"type": "layer-surface", "children": [window("barra")]},
            window("outro espaço", workspace="3"), window("menu", type="xdg-popup"),
            window("ok", pid=123, exe="/usr/bin/test", command=["test"]), None),
            workspace(window("outro"), workspace_type="overlay"),
            workspace(window("sem nome"), workspace="\n"))
        self.assertEqual(tree.windows(screen, "DP-1"), [
            {"app": "org.example.App", "title": "ok", "visible": True, "space": "1",
             "x": 0, "y": 0, "w": 1, "h": 1}])

    def test_malformed_inputs_and_control_characters(self):
        for value in (None, [], "bad", 3, {"type": "display", "children": "bad"}, desktop(1)):
            self.assertEqual(tree.windows(value, "DP-1"), [])
        snapshot = desktop(workspace(
            window(position=rect(w=True)), window(position=rect(h=-2)),
            window(position=rect(x=10**9)), window(position={}), window(position=rect(y=50.5)),
            window("á\tb", app_id="a\0b", visible=1)))
        [item] = tree.windows(snapshot, "DP-1")
        self.assertEqual((item["title"], item["app"], item["visible"]), ("", "", False))

    def test_bounded_number_of_tiles_and_strings(self):
        nodes = [window("X" * 1025, app_id="x"*257)] * 180
        items = tree.windows(desktop(workspace(*nodes)), "DP-1")
        self.assertEqual(len(items), 160)
        self.assertEqual(items[0]["app"] + items[0]["title"], "")


class Query(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="ananta-tree-", dir="/tmp")
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.env = {"XDG_RUNTIME_DIR": tmp.name, "JAY_SHELL_SESSION": "1",
                    "WAYLAND_DISPLAY": "wayland-other", "PATH": tmp.name, "UNRELATED": "unrelated"}
        binary = self.path / "jay"
        binary.touch(mode=0o700)
        fake = patch.object(tree.subprocess, "run", return_value=subprocess.CompletedProcess(
            [], 0, stdout=json.dumps(desktop(workspace(window()))).encode()))
        self.run_jay = fake.start()
        self.addCleanup(fake.stop)

    def bind(self, name):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.addCleanup(sock.close)
        sock.bind(str(self.path / name))

    def test_one_endpoint_and_scoped_environment(self):
        self.bind("wayland-7.jay")
        self.bind("wayland-other.jay")
        (self.path / "wayland-3.jay").touch()
        (self.path / "wayland-4.jay").symlink_to("wayland-7.jay")
        self.assertEqual(len(tree.snapshot("DP-1", self.env)), 1)
        self.run_jay.assert_called_once_with(
            [str(self.path / "jay"), "--json", "tree", "query", "-r", "root"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=1.8, check=True, env={"WAYLAND_DISPLAY": "wayland-7",
            "XDG_RUNTIME_DIR": str(self.path), "LC_ALL": "C.UTF-8"})

    def test_refuses_missing_or_ambiguous_endpoints(self):
        self.assertEqual(tree.snapshot("DP-1", self.env), [])
        self.bind("wayland-1.jay")
        self.bind("wayland-2.jay")
        self.assertEqual(tree.snapshot("DP-1", self.env), [])
        self.run_jay.assert_not_called()

    def test_refuses_missing_session_ambiguous_paths_and_invalid_outputs(self):
        self.bind("wayland-1.jay")
        link = self.path / "link"
        link.symlink_to(self.path)
        for output in ("", "DP 1", "DP-1\n", "../DP-1", "A"*129):
            self.assertEqual(tree.snapshot(output, self.env), [])
        for changes in ({"JAY_SHELL_SESSION": "0"}, {"XDG_RUNTIME_DIR": "local"},
                        {"XDG_RUNTIME_DIR": str(link)}, {"XDG_RUNTIME_DIR": str(self.path / "absent")},
                        {"MAFU_JAY": str(self.path / "missing")}):
            self.assertEqual(tree.snapshot("DP-1", {**self.env, **changes}), [])
        with patch.object(os, "getuid", return_value=-1):
            self.assertEqual(tree.snapshot("DP-1", self.env), [])
        self.run_jay.assert_not_called()

    def test_prefers_own_compositor_even_when_renamed(self):
        self.bind("wayland-3.jay")
        for key in ("MAFU_JAY", "ANANTA_PREVIEW_JAY"):
            binary = self.path / key.lower()
            binary.touch(mode=0o700)
            self.env[key] = str(binary)
            self.assertEqual(len(tree.snapshot("DP-1", self.env)), 1)
            self.assertEqual(self.run_jay.call_args.args[0][0], str(binary))

    def test_rejects_oversized_response_before_decoding(self):
        self.bind("wayland-1.jay")
        self.run_jay.return_value.stdout = b"x" * (8*1024*1024 + 1)
        self.assertEqual(tree.snapshot("DP-1", self.env), [])


if __name__ == "__main__":
    unittest.main()
