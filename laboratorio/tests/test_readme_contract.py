"""README contract: Stage 3 Jay removal and current storage/theme documentation."""
from pathlib import Path
import re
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

    def test_phase1_and_ci_are_complete_and_workflow_exists(self):
        pt_prefixes = ("- [x] Tornar o foco", "- [x] Manter os controles acessíveis",
                       "- [x] **Hardening do Hyprland para uso diário:**")
        en_prefixes = ("- [x] Make focus", "- [x] Keep controls within reach",
                       "- [x] **Hyprland daily-driver hardening:**")
        for prefix in pt_prefixes:
            bullet = next((line for line in self.pt.splitlines() if line.startswith(prefix)), None)
            self.assertIsNotNone(bullet, prefix)
            self.assertTrue(bullet.endswith("*(concluído em `main`)*"), bullet)
        for prefix in en_prefixes:
            bullet = next((line for line in self.en.splitlines() if line.startswith(prefix)), None)
            self.assertIsNotNone(bullet, prefix)
            self.assertTrue(bullet.endswith("*(completed on `main`)*"), bullet)
        for marker in (
            "- [x] Automatizar testes de regressão em CI (GitHub Actions rodando `contrato --puro`, checagens de script e validação do instalador). *(concluído em `main`)*",
            "- [x] Ampliar o convidado isolado para cobrir `Windows 8.1 Revamped`, atalhos personalizados e apps padrões, e verificar atualizações e estabilidade em Hyprland, Niri, MangoWC e labwc. *(implementado no fixture isolado; rodada nativa opt-in)*",
            "A rodada nativa é opt-in: exige `ANANTA_TEST_PREFIX` e infraestrutura isolada",
            "- [ ] Validar bloqueio, portais e múltiplos monitores em logins físicos.",
        ):
            self.assertIn(marker, self.pt)
        for marker in (
            "- [x] Automate regression tests in CI (GitHub Actions running `contrato --puro`, script syntax checks and installer validation). *(completed on `main`)*",
            "- [x] Extend the isolated guest suite to cover `Windows 8.1 Revamped`, custom shortcuts and default apps, and verify updates and stability across Hyprland, Niri, MangoWC and labwc. *(implemented in the isolated guest fixture; native run opt-in)*",
            "Native runs are opt-in: they require `ANANTA_TEST_PREFIX` and isolated infrastructure",
            "- [ ] Verify session locking, portals and multi-monitor behavior on physical logins.",
        ):
            self.assertIn(marker, self.en)
        self.assertLess(self.pt.index("### 5B. Novos compositores (Niri, MangoWC e labwc)"), self.pt.index("### 6."))
        self.assertIn("rc.xml", self.pt)
        self.assertLess(self.en.index("### 5B. Additional compositors (Niri, MangoWC and labwc)"), self.en.index("### 6."))
        self.assertIn("rc.xml", self.en)
        workflow = ROOT / ".github" / "workflows" / "ci.yml"
        self.assertTrue(workflow.is_file())
        text = workflow.read_text(encoding="utf-8")
        for marker in ("contrato --puro", "permissions:", "bash -n", "installer-matrix"):
            self.assertIn(marker, text)

    def test_phase2_installer_is_complete_and_ci_validates_matrix(self):
        pt_prefixes = (
            "- [x] Tornar a detecção de distribuição e pacotes resiliente",
            "- [x] Permitir escolher o(s) compositor(es) suportados",
            "- [x] Guiar a configuração inicial no fluxo de instalação",
            "- [x] Validar o instalador (TUI, `--plan`, `--yes`, `--local`, `--nix`)",
        )
        en_prefixes = (
            "- [x] Keep distribution and package detection resilient",
            "- [x] Let users pick supported target compositor(s)",
            "- [x] Guide initial setup during install",
            "- [x] Validate the installer (TUI, `--plan`, `--yes`, `--local`, `--nix`)",
        )
        for prefix in pt_prefixes:
            bullet = next((line for line in self.pt.splitlines() if line.startswith(prefix)), None)
            self.assertIsNotNone(bullet, prefix)
            self.assertTrue(bullet.endswith("*(concluído em `main`)*"), bullet)
        for prefix in en_prefixes:
            bullet = next((line for line in self.en.splitlines() if line.startswith(prefix)), None)
            self.assertIsNotNone(bullet, prefix)
            self.assertTrue(bullet.endswith("*(completed on `main`)*"), bullet)
        for marker in (
            "--compositor",
            "--keyboard",
            "--teclado",
            "--no-session-services",
            "--sem-servicos-sessao",
        ):
            self.assertIn(marker, self.pt)
            self.assertIn(marker, self.en)
        text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        for marker in (
            "test_installer_matrix",
            "test_installer_terminal",
            '"3.11"',
            '"3.12"',
            '"3.13"',
            "doctor --json",
            "--local",
        ):
            self.assertIn(marker, text)


    def test_phase4_themes_is_complete(self):
        pt_prefixes = (
            "- [x] Levar a disposição e os controles de cada tema",
            "- [x] Revisar espaçamento, contraste e encaixe dos textos",
        )
        en_prefixes = (
            "- [x] Carry each theme’s layout and controls",
            "- [x] Check spacing, contrast and text fit",
        )
        for prefix in pt_prefixes:
            bullet = next((line for line in self.pt.splitlines() if line.startswith(prefix)), None)
            self.assertIsNotNone(bullet, prefix)
            self.assertTrue(bullet.endswith("*(concluído em `main`)*"), bullet)
        for prefix in en_prefixes:
            bullet = next((line for line in self.en.splitlines() if line.startswith(prefix)), None)
            self.assertIsNotNone(bullet, prefix)
            self.assertTrue(bullet.endswith("*(completed on `main`)*"), bullet)
        self.assertIn("### 4. Detalhes dos temas", self.pt)
        self.assertIn("### 4. Theme details", self.en)

    def test_phase5_motion_is_complete(self):
        pt_prefixes = (
            "- [x] Abrir cada painel a partir do botão que o acionou",
            "- [x] Animar abertura e fechamento das janelas",
            "- [x] Animar as mudanças nas notificações e na dock",
            "  - [x] **Hyprland:** presets de curvas e molas",
        )
        en_prefixes = (
            "- [x] Open panels from their triggers",
            "- [x] Animate opening and closing of shell windows",
            "- [x] Animate notification and dock changes",
            "  - [x] **Hyprland:** curve and spring presets",
        )
        for prefix in pt_prefixes:
            bullet = next((line for line in self.pt.splitlines() if line.startswith(prefix)), None)
            self.assertIsNotNone(bullet, prefix)
            self.assertTrue(bullet.endswith("*(concluído em `main`)*"), bullet)
        for prefix in en_prefixes:
            bullet = next((line for line in self.en.splitlines() if line.startswith(prefix)), None)
            self.assertIsNotNone(bullet, prefix)
            self.assertTrue(bullet.endswith("*(completed on `main`)*"), bullet)
        self.assertIn("- [x] **Perfil de movimento unificado entre compositores", self.pt)
        self.assertIn("- [x] **Unified cross-compositor motion profile", self.en)
        self.assertIn("  - [x] **Niri, MangoWC e labwc:**", self.pt)
        self.assertIn("  - [x] **Niri, MangoWC and labwc:**", self.en)
        self.assertIn("Niri e MangoWC usam configurações nativas", self.pt)
        self.assertIn("labwc usa as transições da shell", self.pt)
        self.assertIn("Niri and MangoWC use native configuration", self.en)
        self.assertIn("labwc uses shell transitions", self.en)
        self.assertIn("- [ ] Validar bloqueio, portais e múltiplos monitores em logins físicos.", self.pt)
        self.assertIn("- [ ] Verify session locking, portals and multi-monitor behavior on physical logins.", self.en)

    def test_phase8_themes_are_complete(self):
        pt_prefixes = (
            "- [x] Usar o editor visual para criar um tema",
            "- [x] Completar o tema oficial **Windows 8.1 Revamped",
        )
        en_prefixes = (
            "- [x] Build a signature Ananta theme",
            "- [x] Complete the official **Windows 8.1 Revamped",
        )
        for prefix in pt_prefixes:
            bullet = next((line for line in self.pt.splitlines() if line.startswith(prefix)), None)
            self.assertIsNotNone(bullet, prefix)
            self.assertTrue(bullet.endswith("*(concluído em `main`)*"), bullet)
        for prefix in en_prefixes:
            bullet = next((line for line in self.en.splitlines() if line.startswith(prefix)), None)
            self.assertIsNotNone(bullet, prefix)
            self.assertTrue(bullet.endswith("*(completed on `main`)*"), bullet)
        for name in ("ananta-noite.webp", "ananta-aurora.webp", "metro-revamped.webp"):
            art = LAB / "paisagem" / name
            self.assertTrue(art.is_file(), name)
            self.assertGreater(art.stat().st_size, 0, name)

    def test_update_channels_notes_and_roadmap_are_documented(self):
        pt_channel = (
            "- [ ] Oferecer canais de atualização estável, beta e nightly com notas de lançamento no atualizador. "
            "*(implementação no atualizador; ShellUpdateProbe.qml verificado em ambiente offscreen; "
            "falta publicar as branches remotas beta/nightly e o RELEASE_NOTES.md)*"
        )
        en_channel = (
            "- [ ] Offer stable, beta and nightly update channels with release notes in the updater. "
            "*(implemented in the updater; ShellUpdateProbe.qml verified in the offscreen environment; "
            "remote beta/nightly branches and RELEASE_NOTES.md still need to be published)*"
        )
        self.assertIn(pt_channel, self.pt)
        self.assertIn(en_channel, self.en)
        self.assertNotIn("- [x] Oferecer canais de atualização", self.pt)
        self.assertNotIn("- [x] Offer stable, beta and nightly update channels", self.en)
        pt_markers = (
            "ShellUpdateProbe.qml",
            "verificado em ambiente offscreen",
            "falta publicar as branches remotas beta/nightly",
            "RELEASE_NOTES.md",
            "stable",
            "beta",
            "nightly",
            "8192",
            "64 KiB",
            "NOTES_READ_LIMIT",
            "notesTruncated",
            "update-channel",
            "nochannel",
        )
        en_markers = (
            "ShellUpdateProbe.qml",
            "verified in the offscreen environment",
            "remote beta/nightly branches",
            "RELEASE_NOTES.md",
            "stable",
            "beta",
            "nightly",
            "8192",
            "64 KiB",
            "NOTES_READ_LIMIT",
            "notesTruncated",
            "update-channel",
            "nochannel",
        )
        for marker in pt_markers:
            self.assertIn(marker, self.pt)
        for marker in en_markers:
            self.assertIn(marker, self.en)
        for text in (self.pt, self.en):
            self.assertIn("### 9.", text)  # keep the stable-release roadmap section
            self.assertIn("Rust", text)  # preserve the Rust compositor roadmap marker
            self.assertIn("guia" if text is self.pt else "guided", text)

    def test_update_ui_contract_accessibility_and_offline_rollback(self):
        page = (LAB / "ShellUpdatePage.qml").read_text(encoding="utf-8")
        service = (LAB / "ShellUpdateService.qml").read_text(encoding="utf-8")
        notes = re.search(r'objectName:\s*"shell-update-notes-text"[\s\S]*?\n\s*\}', page)
        self.assertIsNotNone(notes)
        self.assertIn("textFormat: Text.PlainText", notes.group(0))
        self.assertNotIn("Accessible.name", notes.group(0))
        self.assertNotIn("RichText", page)
        self.assertNotIn("AutoText", page)
        self.assertRegex(service, r'action === "channel" \|\| action === "check" \|\|\s*action === "apply"')
        self.assertIn('{revision:"", notes:"", notesTruncated:false}', service)
        self.assertIn("notesLimited: info?.notesTruncated === true", service)
        self.assertIn("visible: !page.notesBusy && page.service.notesLimited", page)

    def test_readme_keeps_other_plan_markers(self):
        for marker in (
            "- [x] **Perfil de movimento unificado entre compositores",
            "- [ ] **Fechamento da 1.0 — núcleo Rust de integração com compositores:**",
            "- [ ] Maturar Hyprland, Niri, MangoWC e labwc para uso diário estável",
            "- [ ] Oferecer canais de atualização estável, beta e nightly com notas de lançamento no atualizador.",
            "- [x] Oferecer recuperação guiada e modo seguro para restaurar uma configuração funcional.",
            "- [x] Ampliar o convidado isolado para cobrir `Windows 8.1 Revamped`, atalhos personalizados e apps padrões",
        ):
            self.assertIn(marker, self.pt)
        for marker in (
            "- [x] **Unified cross-compositor motion profile",
            "- [ ] **1.0 closer — Rust compositor integration core:**",
            "- [ ] Mature Hyprland, Niri, MangoWC and labwc for stable daily use",
            "- [ ] Offer stable, beta and nightly update channels with release notes in the updater.",
            "- [x] Provide guided recovery and a safe mode to restore a working configuration.",
            "- [x] Extend the isolated guest suite to cover `Windows 8.1 Revamped`, custom shortcuts and default apps",
        ):
            self.assertIn(marker, self.en)

    def test_guided_recovery_ui_probe_and_documentation_are_complete(self):
        pt_bullet = (
            "- [x] Oferecer recuperação guiada e modo seguro para restaurar uma configuração funcional. "
            "*(implementação concluída e verificada em ambiente offscreen com RecoveryProbe.qml)*"
        )
        en_bullet = (
            "- [x] Provide guided recovery and a safe mode to restore a working configuration. "
            "*(implementation complete and verified in the offscreen environment with RecoveryProbe.qml)*"
        )
        self.assertIn(pt_bullet, self.pt)
        self.assertIn(en_bullet, self.en)
        self.assertNotIn("- [ ] Oferecer recuperação guiada", self.pt)
        self.assertNotIn("- [ ] Provide guided recovery", self.en)
        for marker in (
            "RecoveryProbe.qml",
            "Recuperação guiada",
            "Modo seguro",
            "recuperar --json",
            "recuperar --aplicar <passo>",
            "recuperar --aplicar profile",
            "modo-seguro",
            "restore_profile",
            "MAFU_NESTED",
            "ANANTA_GUEST",
            "nunca apaga",
            "dados pessoais",
            "teclado/foco/Esc",
        ):
            self.assertIn(marker, self.pt)
        for marker in (
            "RecoveryProbe.qml",
            "Guided recovery",
            "Safe mode",
            "recuperar --json",
            "recuperar --aplicar <passo>",
            "recuperar --aplicar profile",
            "modo-seguro",
            "restore_profile",
            "MAFU_NESTED",
            "ANANTA_GUEST",
            "never deletes",
            "personal data",
            "keyboard/focus/Esc",
        ):
            self.assertIn(marker, self.en)
        self.assertNotIn("`recuperar --aplicar` registra esse passo como pulado", self.pt)
        self.assertNotIn("`recuperar --aplicar` records that step as skipped", self.en)
        service = (LAB / "RecoveryService.qml").read_text(encoding="utf-8")
        shell = (LAB / "shell.qml").read_text(encoding="utf-8")
        page = (LAB / "ShellUpdatePage.qml").read_text(encoding="utf-8")
        self.assertIn("RecoveryService {", shell)
        self.assertIn("shellRecovery", shell)
        recovery_block = shell[shell.index("RecoveryService {"):]
        recovery_block = recovery_block[:recovery_block.index("}")]
        for marker in ("MAFU_NESTED", "WAYLAND_SOCKET", "ANANTA_GUEST", "ANANTA_LAB_PIN", "lockService.locked"):
            self.assertIn(marker, recovery_block)
        for marker in (
            "recuperar", "--json", "--aplicar", "function read(", "function apply(",
            "function validReport(", "function validApplyResult(",
            "validApplyForStep(", "data.after",
            "available", "busy", "completed", "report",
            "diagnostic",
        ):
            self.assertIn(marker, service)
        self.assertNotIn("--aplicar\"])", service)
        self.assertNotIn('["recuperar", "--json", "--aplicar"]', service)
        self.assertNotIn('error = "explicit"', service)
        for marker in (
            "Recuperação guiada", "Modo seguro", "recovery-step-", "recovery-cancel",
            "recovery-confirm", "recovery-empty", "recovery-error", "recovery-success",
            "recovery-busy", "Keys.onEscapePressed", "forceActiveFocus", "Accessible.role",
            "ProgressBar", "profile.motion", "dados pessoais", "I18n.t",
            "recoveryStepReady", "!page.recoveryBusy",
            "recovery-diagnostic", "recoveryDiagnosticText",
            "Modo seguro: diagnóstico incompleto", "Diagnóstico incompleto",
            "availableRecoverySteps", "onBusyChanged", "activeFocusOnTab",
        ):
            self.assertIn(marker, page)
        self.assertNotIn("RichText", page)
        self.assertNotIn('key !== "profile"', page)
        probe = (LAB / "tests" / "RecoveryProbe.qml").read_text(encoding="utf-8")
        fixture = (LAB / "tests" / "recovery_fixture.py").read_text(encoding="utf-8")
        validator = (LAB / "tests" / "validar_paineis.py").read_text(encoding="utf-8")
        for marker in (
            "step-rollback", "step-repair", "step-profile", "activeFocus", "Recovery unavailable",
            "import QtTest", "TestEvent", "Key_Escape", "Key_Return", "keyClick",
        ):
            self.assertIn(marker, probe)
        self.assertIn('assert os.environ["MAFU_NESTED"] and os.environ["ANANTA_UI_TEST"]', fixture)
        self.assertIn("recovery-requests", fixture)
        self.assertIn('"after": healthy_report', fixture)
        self.assertIn('"warnings"', fixture)
        self.assertIn('["recuperar", "--json", "--aplicar", "profile"]', validator)
        self.assertIn('["recuperar", "--json", "--aplicar", "rollback"]', validator)
        self.assertIn('["recuperar", "--json", "--aplicar", "repair"]', validator)
        self.assertNotIn('requests.count(\'["recuperar", "--json", "--aplicar"]\')', validator)
        self.assertIn('if os.environ.get("ANANTA_RECOVERY_TEST") == "1"', validator)


if __name__ == "__main__":
    unittest.main()
