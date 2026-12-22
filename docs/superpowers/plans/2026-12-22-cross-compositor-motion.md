# Perfil de movimento unificado para Niri, MangoWC e labwc — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Completar o item aberto de movimento do roadmap levando os presets `ananta`, `snappy`, `gentle` e `reduced` ao Niri e MangoWC, mantendo o labwc nas transições da shell e preservando configuração pessoal.

**Architecture:** Um módulo Python puro concentra os presets nativos de Niri e MangoWC derivados de `Motion.js`/`hypr_motion.py`. `portable_config.py` usa esse módulo para a instalação/reparo; os editores `niri_settings.py` e `mangowc_settings.py` detectam o preset efetivo e aplicam seus valores via edição cirúrgica. O labwc não possui animações nativas: suas transições continuam em `Motion.js` via layer-shell, já cobertas pelos tokens atuais.

**Tech Stack:** Python 3.11+ (stdlib, `unittest`), KDL/CLI MangoWC/XML labwc, QML/Quickshell apenas como consumidor dos campos (`PortableSettings.qml`), Node/none necessário.

**Spec:** `README.pt-BR.md`/`README.md` seção 5 e `docs/superpowers/plans/2026-12-21-settings-editor-reliability.md` (restrições globais de sessão descartável, preview/rollback e movimentos interrompíveis). Requisito novo de 22/12/2026: maturidade de Hyprland, Niri, MangoWC/labwc e reformulação do instalador são pré-requisitos da 1.0 stable.

## Global Constraints

- Preservar a sessão real, atalhos pessoais, configuração do compositor e arquivos fora de blocos geridos; testes apenas em HOME/XDG descartáveis e sem tocar em sockets/processos reais.
- Não alterar o código dos compositores; apenas configuração nativa e shell/QML existente.
- Não adicionar dependências Python externas.
- Manter os valores atuais do preset `ananta` em Niri (`NIRI_MOTION`) e MangoWC (`MANGO_MOTION`); não regredir os testes existentes de preservação, idempotência, rollback/backup e remoção de blocos.
- Toda aplicação de preset deve respeitar `animations off`/`animations=0` do usuário quando ele já desligou animações globalmente, sem reativar silenciosamente; detectar `Personalizado` quando o estado não corresponder exatamente a um preset.
- `Motion.js` continua fonte visual dos tokens da shell; o labwc não recebe campo fictício de animação nativa.
- Nenhum commit/push fora da branch de trabalho; testes não podem usar a sessão real.

## Review Focus

- Config já existente com alguns nós/curvas personalizados: reparo e aplicação de preset não podem sobrescrever valores não gerenciados nem duplicar seções.
- Alterar só uma duração ou desligar animações deve resultar em `Personalizado`, sem corromper a opção `Personalizado` no próximo salvamento.
- `animations off` (Niri) e `animations=0` (MangoWC) não podem ser revertidos apenas por rodar `configure`/reparo; selecionar preset manualmente pode atualizar apenas o perfil de movimento sem perder o estado de atalhos.
- Repetir `render` ou `configure` com os mesmos valores deve ser idempotente e manter backups/arquivos byte-a-byte quando não houver mudança.
- Valores inválidos/NaN/infinitos ou tipo errado em `motion_preset` devem falhar em português com `ValueError`/`ConfigError`, sem escrita.

---

### Task 1: Módulo de presets e integração no instalador/reparo

**Files:**
- Create: `laboratorio/compositor_motion.py`
- Test: `laboratorio/tests/test_compositor_motion.py`
- Modify: `laboratorio/portable_config.py`
- Modify: `laboratorio/tests/test_portable_config.py`

**Interfaces:**
- Produces `PRESET_IDS = ("ananta", "snappy", "gentle", "reduced")`, `NIRI_PRESETS`, `MANGO_PRESETS`, `niri_motion(preset: str) -> tuple`, `mango_motion(preset: str) -> dict`.
- `niri_motion` retorna tuplas `(nome_do_nó, tupla_de_linhas)`; `NIRI_PRESETS["ananta"]` deve ser exatamente igual ao `NIRI_MOTION` atual.
- `mango_motion` retorna cópia rasa do dicionário do preset; `MANGO_PRESETS["ananta"]` deve ser exatamente igual ao `MANGO_MOTION` atual. Curvas são listas numéricas (formato nativo TOML) e durações/booleanos/ratios têm tipos nativos.
- `portable_config.configure(env, compositor, *, enable=True, dry_run=False, keyboard=None, motion_preset="ananta")`: valida `motion_preset` para todos os compositores; para Niri/MangoWC usa o preset na geração gerenciada; para labwc não grava animação nativa (documentado no código; somente a shell cuida do movimento). `"custom"`/`None` não injetam bloco de movimento; presets desconhecidos levantam `ConfigError` antes de tocar disco.

**Presets adicionais (derivar de `Motion.js`/`hypr_motion.py`, mantendo `ananta` idêntico ao atual):**
- Niri `snappy`: spring `damping-ratio=0.906 stiffness=440 epsilon=0.0001`; `window-open` 170ms `0.38 1.21 0.22 1`; `window-close` 130ms `0.3 0 0.8 0.15`; `workspace-switch` 220ms `0.38 1.21 0.22 1`; `overview-open-close` 200ms `0.38 1.21 0.22 1`; `screenshot-ui-open` 140ms `0.34 0.8 0.34 1`; `config-notification-open-close` 160ms `0.05 0.7 0.1 1`; `exit-confirmation-open-close` 120ms `0.3 0 0.8 0.15`; `recent-windows-close` 110ms `0.3 0 0.8 0.15`.
- Niri `gentle`: spring `damping-ratio=0.868 stiffness=260 epsilon=0.0001`; `window-open` 300ms `0.05 0.7 0.1 1`; `window-close` 220ms `0.3 0 0.8 0.15`; `workspace-switch` 420ms `0.05 0.7 0.1 1`; `overview-open-close` 360ms `0.05 0.7 0.1 1`; `screenshot-ui-open` 230ms `0.34 0.8 0.34 1`; `config-notification-open-close` 280ms `0.05 0.7 0.1 1`; `exit-confirmation-open-close` 190ms `0.3 0 0.8 0.15`; `recent-windows-close` 170ms `0.3 0 0.8 0.15`.
- Niri `reduced`: sem springs; nós de movimento/resize com `duration-ms 0` e `curve "linear"`; `window-open` 120ms `0.34 0.8 0.34 1`; `window-close` 100ms `0.34 0.8 0.34 1`; `workspace-switch` 120ms `0.34 0.8 0.34 1`; `overview-open-close` 120ms `0.34 0.8 0.34 1`; `screenshot-ui-open` 120ms `0.34 0.8 0.34 1`; `config-notification-open-close` 110ms `0.34 0.8 0.34 1`; `exit-confirmation-open-close` 90ms `0.34 0.8 0.34 1`; `recent-windows-close` 90ms `0.34 0.8 0.34 1`.
- MangoWC `snappy`: `animations=1`, `layer_animations=1`, open/close `zoom`, fades 1, `tag_animation_direction=1`, `zoom_initial_ratio=0.90`, `zoom_end_ratio=1.0`, opacities 0.0/1.0, durações move/open/tag/close/focus/overview_open/overview_close/overview_move = 220/170/220/130/0/160/120/220; curvas open `[0.38,1.21,0.22,1]`, move `[0.32,0.72,0,1]`, tag `[0.38,1.21,0.22,1]`, close `[0.3,0,0.8,0.15]`, focus `[0.34,0.8,0.34,1]`, fade_out `[0.3,0,0.8,0.15]`, fade_in `[0.34,0.8,0.34,1]`, overview_open `[0.05,0.7,0.1,1]`, overview_close `[0.3,0,0.8,0.15]`, overview_move `[0.32,0.72,0,1]`.
- MangoWC `gentle`: `zoom_initial_ratio=0.92`, `zoom_end_ratio=1.0`; durações 440/300/420/220/0/280/190/440; curvas open `[0.05,0.7,0.1,1]`, move `[0.32,0.72,0,1]`, tag `[0.05,0.7,0.1,1]`, close/fade_out/overview_close `[0.3,0,0.8,0.15]`, focus/fade_in `[0.34,0.8,0.34,1]`, overview_open `[0.05,0.7,0.1,1]`, overview_move `[0.32,0.72,0,1]`.
- MangoWC `reduced`: open/close `fade`, fades 1, `tag_animation_direction=1`, `zoom_initial_ratio=1.0`, `zoom_end_ratio=1.0`, opacities 1.0/1.0, durações 0/120/120/100/0/120/90/0; todas as curvas `[0.34,0.8,0.34,1]`; `layer_animations=1`.

- [ ] **Step 1: Escrever testes falhando** em `test_compositor_motion.py` cobrindo todos os presets (chaves/tipos/curvas e igualdade exata de `ananta` com as constantes antigas), erros para preset inválido/não-string, e `portable_config.configure` em HOME descartável: geração snappy/gentle/reduced para Niri e MangoWC (conf e TOML), idempotência, `motion_preset="custom"` sem bloco, `animations off`/`animations=0` preservado, `motion_preset="bad"` falha sem criar arquivos, labwc inalterado por preset.
- [ ] **Step 2: Rodar e confirmar RED:** `python3 -B -m unittest laboratorio.tests.test_compositor_motion laboratorio.tests.test_portable_config`.
- [ ] **Step 3: Implementar o módulo e ligar `portable_config.py`** sem alterar a saída atual com preset padrão `ananta`; passar `motion_preset` nas funções internas de Niri/MangoWC e manter labwc sem configuração nativa de movimento.
- [ ] **Step 4: Rodar e confirmar GREEN** com os mesmos testes.
- [ ] **Step 5: Commit local na branch de trabalho** (`feat(motion): share cross-compositor motion presets`) se a autorização de commit da sessão estiver aplicável; caso contrário deixar o diff claro para revisão.

### Task 2: Presets no editor Niri/MangoWC, preservação no reparo e documentação

**Files:**
- Modify: `laboratorio/adapters/wayland/niri_settings.py`
- Modify: `laboratorio/adapters/wayland/mangowc_settings.py`
- Modify: `laboratorio/portable_config.py` (somente `_keep_editor_values`/integração de reparo)
- Test: `laboratorio/tests/test_niri_settings.py`
- Test: `laboratorio/tests/test_mangowc_settings.py`
- Test: `laboratorio/tests/test_wayland_settings.py`
- Modify: `laboratorio/tests/test_readme_contract.py`
- Modify: `README.pt-BR.md`, `README.md`

**Interfaces:**
- Nos dois editores, campo `ananta_motion_preset` (`type="choice"`, grupo `Animações` no Niri e `Efeitos` no MangoWC, label `"Perfil de movimento da Ananta"`), com opções localizadas `["Personalizado", "Ananta (equilibrado)", "Ágil", "Suave", "Movimento reduzido"]`; `"Personalizado"` aparece apenas quando o valor efetivo é custom (como no editor Hyprland). Valor retornado é o rótulo; `render` aceita o rótulo e traduz para preset.
- `niri_settings.fields`: detecta preset comparando todos os 11 nós de movimento do Niri; sem seção/off ou qualquer valor divergente => `"Personalizado"`.
- `mangowc_settings.fields`: inclui o campo sintético sem adicioná-lo ao `SCHEMA`; detecta preset comparando os valores efetivos de todas as chaves de movimento (`animations=0` => `"Personalizado"`), inclusive em conf e TOML.
- Renderização: escolher preset concreto reescreve os nós/chaves de movimento para o preset, preserva `off`/`slowdown`/chaves e comentários alheios e mantém idempotência. `"Personalizado"` em changes é no-op. Mudanças explícitas de duração/enabled/slowdown no mesmo lote são aplicadas depois do preset e prevalecem.
- Reparo (`_keep_editor_values`): se a configuração antiga era `"Personalizado"`, não tentar reaplicar o rótulo custom quando opções do arquivo gerado não o incluem; ainda preservar as diferenças individuais de campos. Se a configuração antiga tinha preset concreto, preservar o preset escolhido no reparo.
- Documentação: marcar em ambos os READMEs o item de perfil de movimento unificado como concluído na `main`, explicando que Niri/MangoWC usam configs nativas e labwc usa transições da shell; atualizar `test_readme_contract.py` para exigir os novos marcadores `[x]`, mantendo os itens físicos como pendentes.

- [ ] **Step 1: Escrever testes falhando** em `test_niri_settings.py` e `test_mangowc_settings.py` para: detectar os quatro presets gerados por `portable_config`; detectar custom após editar duração/desligar animações; opções condicionais (`Personalizado` ausente/ presente); aplicar cada preset via `render` (reescreve apenas movimento, preserva comentários e `off` quando aplicável, idempotência); renderizar preset seguido de campo individual; round-trip via `settings.handle`/`test_wayland_settings` e reparo com valores custom/preset; formato conf e TOML no MangoWC.
- [ ] **Step 2: Rodar e confirmar RED:** `cd laboratorio && PYTHONPATH=tests python3 -B -m unittest test_niri_settings test_mangowc_settings test_wayland_settings test_portable_config`.
- [ ] **Step 3: Implementar adaptação nos dois editores e no reparo**, mantendo validações estritas e mensagens em português, sem criar campos falsos no labwc. Garanta que o preset escolhido sobreviva ao reparo mesmo quando o bloco gerado for removido/regerado (via `_keep_editor_values` e/ou marcador de preset no bloco gerado, escolhendo o mínimo compatível); `user_install.configure_portable` deve continuar funcionando sem forçar regressão para Ananta.
- [ ] **Step 4: Atualizar READMEs e contrato de roadmap**; rodar `cd laboratorio && PYTHONPATH=tests python3 -B -m unittest test_readme_contract test_niri_settings test_mangowc_settings test_wayland_settings test_portable_config` e confirmar GREEN.
- [ ] **Step 5: Commit local na branch de trabalho** (`feat(motion): expose native motion presets in compositor editors`) se aplicável; caso contrário, manter diff para revisão.

---

## Verification

- `cd laboratorio && PYTHONPATH=tests python3 -B -m unittest test_compositor_motion test_portable_config test_niri_settings test_mangowc_settings test_wayland_settings test_readme_contract`
- `python3 -B -m unittest discover -s laboratorio/tests -p 'test_*.py'` (falhas preexistentes de idioma em `test_user_install.py` devem ser reportadas separadamente; corrigir apenas se novas)
- `node --test laboratorio/tests/*.mjs`
- `git diff --check`
- Revisão independente somente leitura com Neon e correção de findings confirmados.

## Notas de escopo

- O labwc não tem API nativa de animação de janelas; o item dele permanece coberto pelas transições da shell em `Motion.js` via layer-shell e pela preservação de `rc.xml`/`autostart` já testada. Registrar essa decisão no README e não inventar campo nativo que não altere o compositor.
- O item físico de lock/portais/múltiplos monitores/brilho continua fora de escopo por exigir login real; deve permanecer claramente pendente no relatório final.
