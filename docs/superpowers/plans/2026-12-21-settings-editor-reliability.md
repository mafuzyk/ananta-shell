# Editor visual, seletor e confiabilidade do launcher — plano de continuação

> **Para agentes de implementação:** seguir os passos em ordem dentro de cada frente; manter o ciclo RED → GREEN → REFACTOR e validar tudo em sessões descartáveis.

**Goal:** Finalizar o editor visual reversível, o seletor de aplicativos e o comportamento do launcher Windows 8.1 sem tocar na sessão real.

**Architecture:** Reutilizar os componentes e skins existentes em Quickshell/QML. Dividir em três frentes independentes: editor e persistência visual; seletor e seleção única; atalhos, Dashboard incorporado e rolagem. Fazer renderização e testes contra cópias descartáveis da shell; não instalar nem reiniciar serviços do usuário.

**Tech Stack:** Quickshell/QML, JavaScript testado com `node --test`, Python `unittest`, Hyprland virtual aninhado e KWin virtual para render headless.

**Spec:** `docs/superpowers/plans/2026-12-20-ananta-shell-windows81-theme.md`, `docs/superpowers/plans/2026-12-21-metro-validation.md` e requisitos de continuação registrados na conversa de 21/12/2026.

## Restrições globais

- Preservar a sessão real, os atalhos pessoais e a configuração do compositor; testes somente em HOME/XDG descartáveis e compositor virtual.
- Um toque em `Super_L`/`Super_R` alterna o launcher; `Super + tecla` não o abre; toques rápidos não são descartados.
- A prévia visual é ao vivo, mas cancelável; só “Aplicar” persiste. Tema Material incluído; mover widget, desfazer/refazer e Esc funcionam.
- Seletor de apps precisa ter nomes/ícones legíveis, seleção inequívoca, estado fixado, teclado e rolagem.
- Scroll aceita roda e touchpad, acumula detentes, reverte e interrompe imediatamente ao arrastar/navegar/resetar; `pixelDelta` permanece direto e `prefs.motion` é respeitado.
- Não alterar `STANDARD_KEYBINDS`; não adicionar dependências nem registrar duas vezes atalhos gerenciados.

## Foco de revisão

- Pressionar `Super` com uma segunda tecla ou em sequência rápida: nenhum disparo duplicado/perdido (teste do componente real em Hyprland virtual).
- Fechar/cancelar a prévia durante e após edição Material: nenhum valor temporário chega ao perfil; aplicar, fechar e reabrir preserva os valores (perfil descartável).
- Widget invisível, arraste interrompido ou troca de layout: posição inválida não deve ser aplicada ou persistida (teste QML + render).
- Lista de apps vazia, item ausente, nome longo ou muitos apps: controles continuam alcançáveis e distinguíveis (teste/render em 800×600).
- Scroll com direção alternada, limite, resize e `motion=false`: sem salto nem animação residual (teste puro mais interação headless).
- Dashboard embutido com âncora do launcher válida e viewport curto: centralizado na área útil do Metro, sem translação de popup (render em 800×600, 1366×768 e 1920×1080).

---

### Frente A — Editor visual e salvamento reversível

**Arquivos:** `laboratorio/AppearanceEditor.qml`, `SettingsWindow.qml`, `SettingsLooks.qml`, `ThemeLab.qml`, `DesktopProfile.qml`, `DesktopWidgets.qml`, `WidgetFrame.qml`, `shell.qml`; `tests/test_shell_transitions.mjs`.

**Interfaces:** `AppearanceEditor` consome `view.prefs`, `view.host`, `view.skin` e `DesktopWidgets`; produz `preview`, `undo`, `redo`, `accept` e `cancel`. `DesktopProfile.snapshotLocal()` deve serializar `visualBase` durante a prévia.

- [ ] Acrescentar testes para editor Material, isolamento de `snapshotLocal()`, cancelar/aplicar e instância no `Loader`.
- [ ] Executar os testes antes das correções e confirmar falha pelas regras ausentes.
- [ ] Completar mínimo necessário: seleção de tema, mover widget, desfazer/refazer, Esc, cancelamento e aplicar com foco consistente.
- [ ] Validar prévia/cancelamento/aplicação em perfil descartável; fechar e reabrir a edição para confirmar persistência.
- [ ] Renderizar o editor em 800×600, 1366×768 e 1920×1080, com Material e Fluent, e corrigir sobreposição/overflow/foco.

### Frente B — Seletor de apps e seleção única

**Arquivos:** `laboratorio/DesktopAppPicker.qml`, `SettingsSidebar.qml`, testes de UI existentes (`tests/test_shell_transitions.mjs` e `tests/test_launcher_ui.mjs`).

**Interfaces:** manter as propriedades públicas do seletor usadas por `LookSettings.qml` e `SettingsLooks.qml`; seleção atual, fixação e remoção seguem `DesktopProfile`.

- [ ] Adicionar teste regressivo para somente uma página da sidebar selecionada, incluindo filhos de Personalização.
- [ ] Adicionar cobertura do popup para ícone/nome, estado fixado, seleção, foco e item ausente.
- [ ] Confirmar falha dos testes antes de alterar a implementação.
- [ ] Ajustar o delegate sem trocar a API nem a seleção única do `ComboBox`.
- [ ] Renderizar nos dois chamadores, com lista longa e viewport 800×600; verificar navegação por teclado e rolagem.

### Frente C — Atalho, Dashboard e scroll

**Arquivos:** `laboratorio/adapters/hyprland/{DailyShortcuts.qml,Shortcuts.qml,hypr_bindings.py}`, `daily_install.py`, `Dashboard.qml`, `MetroStart.qml`, `LauncherGrid.qml`, `AppBrowser.qml`, `ClassicLauncher.qml`, `WheelScroll.qml`; testes de instalação, atalhos e launcher.

**Interfaces:** `WheelScroll.move(delta, limit, pixels)` move o `target[property]`, acumula somente detentes na mesma direção, aplica pixels imediatamente e não anima com movimento reduzido. O caminho `_tap` usa `GlobalShortcut.onReleased`.

- [ ] Completar testes para o bind Lua realmente gerado, aliases Super L/R, passos rápidos, combinações e colisões.
- [ ] Acrescentar testes para acumulador, reversão, limites, pixels diretos e interrupção em reset/resize/drag.
- [ ] Confirmar falha antes de implementar cada mudança faltante; preservar o roteamento de atalhos pessoais.
- [ ] Ajustar somente a geometria `embedded` do Dashboard, sem alterar a posição/escala do popup normal.
- [ ] Renderizar Dashboard e Metro nas três resoluções e executar testes Python/Node de atalhos, scroll e transições.

### Integração e revisão

- [ ] Rodar `python3 -B -m unittest laboratorio.tests.test_hyprland_settings laboratorio.tests.test_daily_install`.
- [ ] Rodar `node --test laboratorio/tests/*.mjs`; investigar e corrigir cada falha da suíte.
- [ ] Rodar o teste de interação Super com Hyprland virtual e Quickshell real; rodar renderização headless com perfil temporário.
- [ ] Inspecionar o diff completo e revisar erros QML, persistência, acessibilidade, movimento reduzido e arquivos não rastreados.
- [ ] Pedir revisão somente leitura a Gemini Neon (AGX); corrigir findings confirmados e repetir testes relevantes.
