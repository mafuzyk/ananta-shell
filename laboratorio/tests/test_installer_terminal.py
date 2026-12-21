"""Exercise the real terminal and input loop, without running the package manager."""
import os
from pathlib import Path
import select
import subprocess
import sys
import termios
import time
import unittest

LAB = Path(__file__).resolve().parents[1]
CHOOSER = """
import sys
sys.path.insert(0, sys.argv[1])
import installer
import installer_i18n as i18n
from install_packages import DEFAULT, Inventory
i18n.language = sys.argv[3]
if len(sys.argv) > 4 and sys.argv[4] == "hint":
    fixture = Inventory("ubuntu", frozenset(), frozenset({"quickshell", "matugen"}), frozenset())
else:
    fixture = Inventory("arch", frozenset(), frozenset(), frozenset())
target = None
if sys.argv[4] == 'picker':
    target = installer._parser([]).parse_args([])
    i18n.language = sys.argv[3]
    Inventory.scan = lambda *args: fixture
try:
    selection = installer.choose(fixture, DEFAULT, "Instalar", sys.argv[2] == "color", target)
except KeyboardInterrupt:
    sys.exit(130)
print("SELECTION", ",".join(sorted(selection)) if selection else "cancel", target.compositor if target else '')
"""


class TerminalTests(unittest.TestCase):
    def start(self, rows=30, cols=108, color=True, language="pt", hint=False, desktop=None):
        try:
            self.master, self.slave = os.openpty()
        except FileNotFoundError:
            self.skipTest("requer /dev/pts fora de PrivateDevices")
        self.addCleanup(os.close, self.master)
        self.addCleanup(os.close, self.slave)
        termios.tcsetwinsize(self.slave, (rows, cols))
        self.before = termios.tcgetattr(self.slave)
        self.output = bytearray()
        self.process = subprocess.Popen(
            [sys.executable, "-ISB", "-c", CHOOSER, str(LAB), "color" if color else "mono", language,
             "picker" if desktop else "hint" if hint else "plain"],
            stdin=self.slave, stdout=self.slave, stderr=self.slave,
            env={"HOME": "/nonexistent", "PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8",
                 "XDG_CURRENT_DESKTOP": desktop or ''})
        self.addCleanup(self.process.wait, timeout=3)
        self.addCleanup(self.process.kill)

    def read_until(self, marker):
        end = time.monotonic() + 4
        buf = bytearray()
        while marker.encode() not in buf:
            if not select.select([self.master], [], [], max(0, end - time.monotonic()))[0]:
                self.fail(f"Missing {marker!r}: {buf[-300:]!r}")
            chunk = os.read(self.master, 16384)
            self.assertTrue(chunk)
            buf.extend(chunk)
            self.output.extend(chunk)
        return buf

    def restored(self, code):
        self.assertEqual(self.process.wait(timeout=3), code)
        self.assertEqual(termios.tcgetattr(self.slave), self.before)
        for escape in (b"\x1b[?25h", b"\x1b[?7h", b"\x1b[?1049l"):
            self.assertIn(escape, self.output)

    def test_choose_compositor_without_flags_and_revisit(self):
        self.start(desktop='niri', color=False)
        first = self.read_until('Esc  Sair')
        for label in ('Escolha o compositor', 'Hyprland', '› Niri', 'MangoWC', 'labwc'):
            self.assertIn(label.encode(), first)
        os.write(self.master, b'\x1b[B\r')
        self.read_until('Ananta + MangoWC')
        os.write(self.master, b' \x1b[D')
        self.read_until('Escolha o compositor')
        os.write(self.master, b'\x1b[B\r\r')
        review = self.read_until('I  Instalar')
        self.assertIn(b'ananta-labwc', review)
        self.assertIn(b'swaylock', review)
        os.write(self.master, b'i')
        self.read_until('SELECTION base,capture,desktop,display labwc')
        self.restored(0)

    def test_small_compositor_picker_changes_language_and_cancels(self):
        self.start(13, 42, False, 'en', desktop='mango')
        self.assertIn('› MangoWC'.encode(), self.read_until('Esc  Exit'))
        os.write(self.master, b'\x1bOQ')
        self.assertIn('Escolha o compositor'.encode(), self.read_until('Esc  Sair'))
        os.write(self.master, b'\x1b')
        self.read_until('SELECTION cancel')
        self.restored(0)

    def test_real_arrows_back_and_selection(self):
        self.start()
        self.read_until("Esc  Sair")
        self.assertIn(b"38;2;", self.output)
        os.write(self.master, b"\x1b[B \r")
        self.read_until("I  Instalar")
        self.assertIn("dois atalhos".encode(), self.output)
        self.assertNotIn("Prévia com Jay".encode(), self.output)
        os.write(self.master, b"\x1b[D")
        self.read_until("Escolha os recursos")
        os.write(self.master, b"\x1b[A \ri")
        self.read_until("SELECTION base,desktop,display")
        self.restored(0)

    def test_small_terminal_resize_scroll_cancel_and_no_color(self):
        self.start(9, 35, False)
        self.read_until("Amplie")
        os.write(self.master, b"i\r")
        termios.tcsetwinsize(self.slave, (13, 45))
        self.read_until("Espaço")
        os.write(self.master, b"\ri")
        self.read_until("Ver todo o plano")
        os.write(self.master, b"\x1b")
        self.read_until("SELECTION cancel")
        self.assertNotIn(b"38;2;", self.output)
        self.restored(0)

    def test_termination_releases_the_terminal(self):
        self.start()
        self.read_until("Esc  Sair")
        self.process.terminate()
        self.read_until("\x1b[?1049l")
        self.restored(130)

    def test_switch_language_without_losing_focus_or_selection(self):
        self.start(language="en")
        initial = self.read_until("Esc  Exit")
        self.assertIn(b"Choose features", initial)
        self.assertIn("F2 Português".encode(), initial)
        os.write(self.master, b"\x1b[B \x1bOQ")
        pt = self.read_until("Esc  Sair")
        self.assertIn("Recorte congelado".encode(), pt)
        os.write(self.master, b"\r")
        self.read_until("I  Instalar")
        os.write(self.master, b"\x1b[12~")
        review = self.read_until("I  Install")
        self.assertIn(b"Selected features", review)
        self.assertIn(b"two application menu shortcuts", review)
        self.assertIn(b"sudo pacman -S --needed", review)
        self.assertNotIn(b"wf-recorder", review)
        self.assertNotIn(b"Jay preview", review)
        os.write(self.master, b"i")
        self.read_until("SELECTION base,desktop,display,media")
        self.restored(0)

    def test_small_english_terminal_requires_full_review(self):
        self.start(13, 42, False, "en")
        self.read_until("Space")
        os.write(self.master, b"\ri")
        self.read_until("Read full plan")
        os.write(self.master, b"\x1b[[B")
        self.read_until("Ver todo o plano")
        os.write(self.master, b"q")
        self.read_until("SELECTION cancel")
        self.restored(0)

    def test_review_renders_repository_hints(self):
        self.start(language="en", hint=True)
        self.read_until("Esc  Exit")
        os.write(self.master, b"\r")
        review = self.read_until("←  Back")
        self.assertIn(b"On Ubuntu/Debian", review)
        self.assertIn(b"PPA", review)
        os.write(self.master, b"q")
        self.read_until("SELECTION cancel")
        self.restored(0)
