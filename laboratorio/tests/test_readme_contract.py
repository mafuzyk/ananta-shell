"""README contract: Stage 3 Jay removal and current storage/theme documentation."""
from pathlib import Path
import unittest

LAB = Path(__file__).resolve().parents[1]
ROOT = LAB.parent


class ReadmeContract(unittest.TestCase):
    def setUp(self):
        self.pt = (ROOT / "README.pt-BR.md").read_text(encoding="utf-8")
        self.en = (ROOT / "README.md").read_text(encoding="utf-8")

    def test_readmes_drop_windows_roadmap_and_document_windows81_theme(self):
        for text in (self.pt, self.en):
            self.assertNotIn("### 2.5. Ananta", text)
            self.assertNotIn("Ananta para Windows", text)
            self.assertNotIn("Ananta for Windows", text)
            self.assertNotIn("quickshell-windows", text)
            self.assertIn("Windows 8.1 Revamped", text)
            self.assertIn("#eef2f6", text)
            self.assertIn("#14181f", text)
            self.assertIn("python3 testar-portabilidade.py contrato --puro", text)
            self.assertIn("laboratorio/daily_install.py#L54-L74", text)
        self.assertIn("Metro + Fluent", self.pt)
        self.assertIn("Metro + Fluent", self.en)

    def test_readmes_document_ananta_storage_paths(self):
        for text in (self.pt, self.en):
            self.assertIn("~/.local/state/ananta/editor/", text)
            self.assertIn("~/.cache/ananta/preview/dashboard.html", text)

    def test_readmes_drop_recommended_with_jay_and_removed_sections(self):
        for text in (self.pt, self.en):
            self.assertNotIn("| `./install --with-jay` |", text)
        self.assertNotIn("## Teste em uma janela", self.pt)
        self.assertNotIn("## Try it in a window", self.en)

    def test_stage3_phase_is_complete_in_both_languages(self):
        for marker in (
            "- [x] **Congelar e marcar como legado:**",
            "- [x] **Desacoplar código e caminhos compartilhados:**",
            "- [x] **Remover backend, sessão e testes exclusivos do Jay:**",
        ):
            self.assertIn(marker, self.pt)
        for marker in (
            "- [x] **Freeze and mark legacy:**",
            "- [x] **Decouple shared code and paths:**",
            "- [x] **Remove Jay-only backend, session and tests:**",
        ):
            self.assertIn(marker, self.en)


if __name__ == "__main__":
    unittest.main()
