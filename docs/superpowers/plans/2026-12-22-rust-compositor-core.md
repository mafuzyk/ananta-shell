# Núcleo Rust de integração com compositores — plano para fechar a 1.0

> **Para agentes:** usar `superpowers:subagent-driven-development` após aprovação deste plano. A implementação cotidiana fica com **Luna 6** (`xhigh`); arquitetura/concorrência/design de integração complexa com **Helium** (`high`/`xhigh` quando oferecido); revisão independente e bug hunting com **Neon** (`high`/`xhigh`). Usar login AGX apenas se o provedor AGX de Neon/Helium falhar.

**Goal:** Portar para Rust o código que mantém a conversa com os quatro compositores — identidade da sessão, observação, comandos e aplicação segura de configuração — como o fechamento da 1.0 stable.

**Architecture:** O núcleo Rust passa a ser a camada de integração por baixo da UI existente. `SessionContext.qml:20–25,69–75,102–109` continua sendo o contrato de estado/ações para a UI; `ToplevelManager` permanece listando/focando/fechando janelas até existir substituto validado (e não deve inventar vínculo janela↔workspace onde o protocolo não informa). O QML, o instalador, os testes, os supervisores (`user_install.py`, `shell_update.py`, `daily_session.py`/`portable_session.py`), lockers e portais permanecem no primeiro corte; o binário Rust é entregue/revertido junto da versão, sem exigir Cargo no PC do usuário. Cada backend Python atual permanece como comparação/rollback até a paridade comprovada.

**Tech Stack:** Rust (núcleo de identidade/IPC/config), QML/Quickshell existente, IPC nativo (Hyprland Lua/Hyprlang; Niri `$NIRI_SOCKET`; MangoWC `$MANGO_INSTANCE_SIGNATURE`; labwc `ext-workspace-v1`), validadores nativos, testes de paridade e sessões virtuais/descartáveis; auxiliares de configuração em Python migram um a um.

**Spec:** definição fornecida pela Mafu em 22/12/2026 (registrada abaixo e nos READMEs), `docs/superpowers/plans/2026-12-22-cross-compositor-motion.md`, `docs/superpowers/plans/2026-12-22-guided-recovery-safe-mode.md`, `docs/superpowers/plans/2026-12-22-update-channels.md`, `docs/superpowers/plans/2026-12-22-isolated-guest-roadmap.md`.

## Escopo obrigatório por compositor

| Compositor | Portar para Rust (ordem) | Preservar/observação |
|---|---|---|
| Hyprland | Primeiro os helpers `workspace.py` e `focus_window.py`; depois a conexão e as operações ao vivo de `adapters/hyprland/settings.py`. | `Quickshell.Hyprland` continua observando monitores, janelas e workspaces até haver substituto validado. Ações funcionam em Lua e Hyprlang; o editor ao vivo hoje exige Lua. Preservar a verificação do alvo e só confirmar a ação quando a UI refletir a mudança. |
| Niri | O cliente de `$NIRI_SOCKET`: eventos, lista inicial e `FocusWorkspace`. Depois, a edição de `config.kdl`: colunas, layout, animações, monitores e atalhos. | Validação pelo Niri e aplicação pela recarga automática. Não confundir portal de captura com os botões internos: a Ananta hoje desabilita o caminho grim/`wf-recorder` no Niri. |
| MangoWC | O cliente de tags via `$MANGO_INSTANCE_SIGNATURE`; depois os editores `config.conf`/`config.toml`, regras, layout, efeitos e atalhos. | Tags por monitor e reload pelo socket. Testar a troca de tags em dois monitores: hoje a UI acompanha o monitor, mas o comando envia só o número da tag. Ainda não dá para afirmar o comportamento em todas as combinações. |
| labwc | O cliente `ext-workspace-v1` de `labwc_spaces.py` e depois a edição de `rc.xml` e a integração de autostart. | Desktops globais, não tags por monitor. Preserve desktops nomeados, XML do usuário e recarga apenas da instância verificada. |

**Contrato comum:** `SessionContext.qml:20–25,69–75,102–109` entrega estado e ações à UI. Os três backends portáveis compartilham `adapters/wayland/Adapter.qml` e `Snapshot.js`. Manter `ToplevelManager` para listar, focar e fechar janelas; ele não informa a qual workspace a janela pertence — deixar isso explícito ou implementar fonte por compositor se entrar na 1.0. Não inventar o vínculo.

## O que fecha a 1.0 (critérios de aceite)

1. **Sessão e comandos:** extrair a identidade do compositor de `session_identity.py` para o núcleo Rust, junto do IPC. Preservar checagem de dono, processo e sessão; rejeitar ações atrasadas; parar com estado explícito se a conexão cair. Começar Niri → MangoWC → labwc, depois trocar as ações do Hyprland mantendo o backend atual como comparação.
2. **Configuração sem perder dados:** preservar os contratos de `adapters/wayland/settings.py:151–225`, `portable_config.py` e `daily_install.py`: editar só o que a Ananta gerencia, manter comentários, includes e atalhos existentes, validar antes de gravar, recusar edição concorrente e restaurar a configuração se o teste de monitor falhar. Parsers podem migrar um por vez, depois de provar que geram as mesmas mudanças.
3. **Instalação e recuperação:** manter `user_install.py`, `shell_update.py` e os supervisores atuais no primeiro corte. Eles entregam e revertem o binário Rust junto da versão, sem exigir Cargo no PC do usuário. A matriz precisa passar por instalar, atualizar, cancelar, reparar, reverter, desinstalar e recuperar a shell após falha. Preservar lockers e portais existentes, sem reimplementá-los.
4. **Paridade de uso real:** nos quatro compositores, teclado/ABNT2 e atalhos sem disparo duplo, foco e troca de workspace, monitores com escala diferente e hotplug, logout, bloqueio/desbloqueio após suspender, portal, captura e brilho quando suportados. O que não tiver equivalente deve aparecer como indisponível, não parecer funcionando (ex.: hoje o indicador de troca de layout ao vivo está restrito ao Hyprland em `KeyboardStatus.qml:13–21`).

## Restrições globais

- Não exigir a remoção de todo Python; QML, instalador e testes permanecem enquanto a integração muda por baixo.
- Nenhum teste toca a sessão real, HOME real, atalhos pessoais, rede ou compositores reais; usar sessões virtuais/headless e prefixos descartáveis (`ANANTA_TEST_PREFIX`, `MAFU_NESTED`, cgroups privados).
- Não reimplementar lockers/portais; preservar supervisores atuais no primeiro corte.
- Sem regressão nos contratos atuais; cada porta precisa de teste de paridade contra o backend Python antes de removê-lo.
- O fechamento operacional da 1.0 stable continua fora do ciclo atual até as pesquisas do diferencial terminarem; este plano registra e prepara a frente.

## Fases propostas (detalhar em planos executáveis após aprovação)

### Fase 1 — Núcleo Rust e identidade/observação Niri
- Estrutura Rust sem Cargo no usuário final, empacotada no payload/instalador como binário da release.
- Portar identidade/dono/processo/sessão de `session_identity.py` e o cliente `$NIRI_SOCKET` com paridade de estados/ações de `Adapter.qml`/`Snapshot.js`/`ipc_workspaces.py`.
- Testes de contrato puro + gravação/replay de eventos e ações atrasadas; sessão virtual Niri quando autorizada.

### Fase 2 — MangoWC e labwc sobre o mesmo núcleo
- Cliente de tags MangoWC por `$MANGO_INSTANCE_SIGNATURE` e `ext-workspace-v1` labwc; paridade de snapshots, foco e workspace; testes explícitos de tags em dois monitores MangoWC e desktops nomeados labwc.
- ToplevelManager preservado; vínculo de janela com workspace documentado como indisponível até fonte confiável.

### Fase 3 — Paridade Hyprland
- Portar `workspace.py`/`focus_window.py`, depois conexão e operações ao vivo de `settings.py`; manter `Quickshell.Hyprland` como observador até validação do substituto.
- Confirmar ação somente após a UI refletir a mudança; validar Lua/Hyprlang e alvo verificado.

### Fase 4 — Editores seguros de configuração
- Migrar parsers/escritores Niri (`config.kdl`), MangoWC (`config.conf`/`config.toml`), labwc (`rc.xml`/autostart) e operações Hyprland um por vez, com testes de paridade byte-a-byte/estrutural e rollback em falha de validação/teste de monitor.
- Preservar `portable_config.py`, `daily_install.py` e semântica de backup/rollback até a troca validada.

### Fase 5 — Empacotamento, atualização e matriz final
- Integrar o binário Rust ao payload de `user_install.py`/`shell_update.py`, rollback/reparo/desinstalação e matriz do convidado; provar ausência de dependência de Cargo no destino e fallback Python.
- Rodar contrato puro, Node, instalador, matriz virtual dos quatro compositores e revisão independente Neon/Helium; atualizar READMEs/roadmap somente com evidência.

## Verification

- Contratos puros Rust + Python de paridade antes de cada troca de backend.
- Sessões virtuais/headless e prefixos descartáveis; registro explícito de `unavailable` para compositor/ambiente ausente.
- Matriz de instalar/atualizar/cancelar/reparar/reverter/desinstalar/recuperar e testes de configuração concorrente/monitor.
- Revisão independente somente leitura com Neon e correção de findings confirmados.
- Itens físicos (login real, lock/portal, multi-monitor/brilho físico) continuam dependendo de validação manual e não podem ser declarados concluídos só por testes puros.
