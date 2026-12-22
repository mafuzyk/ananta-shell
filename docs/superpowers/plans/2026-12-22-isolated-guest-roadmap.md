# Convidado isolado do roadmap — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ampliar o convidado isolado para cobrir Windows 8.1 Revamped, atalhos personalizados e apps padrões, e tornar explícita a matriz de estabilidade/atualização para Hyprland, Niri, MangoWC e labwc sem tocar na sessão real.

**Architecture:** Primeiro tornam-se puros e testáveis o plano de cenários e o gate de atualização (que continua bloqueando `MAFU_NESTED`/`ANANTA_GUEST`). Depois o Probe/guest real ganha os cenários novos e a matriz nativa passa a reportar estados explícitos `ok`/`unavailable` em vez de silêncio. Testes puros rodam sempre; cenários que exigem prefixo nativo/display continuam opt-in e são reportados separadamente.

**Tech Stack:** Python 3.11+ (`unittest`), Quickshell/QML de teste, `testar-portabilidade.py`, fixtures descartáveis.

**Spec:** `README.pt-BR.md`/`README.md` seção 9 (incluindo novos pré-requisitos 1.0), `docs/superpowers/plans/2026-12-21-phase6-performance-stability.md`, `laboratorio/tests/hyprland/guest.py`, `validar_hyprland.py`, `testar-portabilidade.py`.

## Global Constraints

- Nunca usar HOME/sessão/config real; usar `ANANTA_TEST_PREFIX`, `MAFU_NESTED`, cgroups privados e diretórios descartáveis.
- `updates.py` e `shell_update.py` devem continuar recusando execução real dentro do convidado (`MAFU_NESTED`/`ANANTA_GUEST`) — o teste deve afirmar esse bloqueio, não contorná-lo.
- Sem dependências externas e sem rede em testes puros.
- Não alterar comportamento de produção para fazer testes passarem, exceto helpers de testabilidade puros e explícitos.
- Preservar os testes existentes de instalador, perfis, atalhos e sessão; qualquer rodada nativa indisponível deve registrar motivo, nunca zero silencioso.
- Nenhum commit/push fora da branch de trabalho; atualizar READMEs somente após os cenários unitários e de harness estarem verdes.

## Review Focus

- Um cenário que exige compositor/rede/display ausente deve retornar `unavailable` com motivo explícito, sem lançar exceção nem apagar resultados dos demais.
- Windows 8.1 precisa ser exercitado como `lookId=system:windows81` (não apenas `barTheme=fluent`), verificando a barra/estado Metro no Probe.
- Atalhos personalizados devem cobrir adicionar/editar/remover e persistir no arquivo de estado isolado, sem escrever binds do host.
- Apps padrões devem usar stubs de `xdg-mime`/`xdg-settings` no convidado e verificar `shell.json` descartável; nunca executar helpers do host.
- O gate de atualização deve recusar `MAFU_NESTED`, `ANANTA_GUEST` e `WAYLAND_SOCKET` antes de qualquer subprocesso/rede.

---

### Task 1: Matriz explícita e contrato puro do convidado

**Files:**
- Create: `laboratorio/guest_matrix.py` (puro, sem I/O)
- Test: `laboratorio/tests/test_guest_matrix.py`
- Modify: `testar-portabilidade.py` (modo `--matrix`/relatório explícito, sem rodar compositores no contrato puro)
- Modify: `laboratorio/tests/test_shell_update.py` (assertiva do gate já existente se faltar)

**Interfaces:**
- `BACKENDS = ("hyprland", "niri", "mangowc", "labwc")`
- `SCENARIOS = ("metro", "shortcuts", "default_apps", "updates", "stability")`
- `plan(available: Mapping[str, bool], env: Mapping[str, str]) -> list[dict]`: uma linha por backend/cenário com `backend`, `scenario`, `status` em `ok|unavailable`, `reason`; sem I/O e determinístico. `available` indica presença de binário/prefixo/display; ausência gera `unavailable` com motivo específico (`binary`, `prefix`, `guest`, `network`).
- `summary(rows) -> dict`: contagens e estados nunca omitem linhas.
- `testar-portabilidade.py` aceita opção opt-in para emitir essa matriz (ex.: `--matriz`/`--matrix`) sem executar compositor quando o ambiente não tem prefixo; saída JSON estável ou linhas explícitas, código 0 quando apenas planeja, documentado no help.
- Testes do gate de atualização: `shell_update.request`/`updates.handle` com `MAFU_NESTED`/`ANANTA_GUEST` retornam bloqueio sem chamar `_git`/subprocesso.

- [ ] **Step 1: Escrever testes falhando** em `test_guest_matrix.py` cobrindo cada backend/cenário, ambiente vazio/parcial, motivo explícito, determinismo, contagens e o gate de atualização (sem rede, mockando subprocess/git).
- [ ] **Step 2: Rodar e confirmar RED:** `python3 -B -m unittest laboratorio.tests.test_guest_matrix laboratorio.tests.test_shell_update`.
- [ ] **Step 3: Implementar `guest_matrix.py` e a opção opt-in no `testar-portabilidade.py`**, mantendo `contrato --puro` sem executar compositores/rede.
- [ ] **Step 4: Rodar e confirmar GREEN**, incluindo `node --test laboratorio/tests/*.mjs` se o help/CLI for verificado por teste existente.
- [ ] **Step 5: Commit local na branch de trabalho** somente com os arquivos da task.

### Task 2: Cenários novos no convidado e documentação do roadmap

**Files:**
- Modify: `laboratorio/tests/hyprland/Probe.qml.in`
- Modify: `laboratorio/tests/hyprland/guest.py`
- Modify: `laboratorio/tests/hyprland/daily.py` se necessário para o roteiro diário
- Test: `laboratorio/tests/test_guest_probe_contract.py` (contrato puro de strings/helpers extraídos)
- Modify: `README.pt-BR.md`, `README.md`, `laboratorio/tests/test_readme_contract.py`

**Interfaces:**
- Probe aceita novo passo `windows81`/`metro` que aplica `{lookId:"system:windows81", barTheme:"fluent", settingsTheme:"fluent"}` (via `root.profile`) e verifica barra Metro renderizada; `guest.py` inclui `system:windows81` nos laços de skins/estilos sem removê-lo do laço existente.
- Novo cenário de atalhos personalizados no Probe/guest: abrir editor Hyprland, grupo de atalhos, adicionar um atalho `kind:"action"` ou `kind:"app"` seguro, salvar em estado descartável, verificar bind gerado e remover; sem `exec`/comandos livres.
- Novo cenário de apps padrões: abrir `HyprDefaultApps`, selecionar app stub presente no ambiente descartável, confirmar `shell.json` com `defaultApps`; `xdg-mime`/`xdg-settings` devem ser stubs no guest (nunca executar binários do host).
- `test_guest_probe_contract.py` valida por helpers puros/extração que os roteiros incluem os três cenários e que o gate de update está coberto; o teste não deve se limitar a regex vaga sem semântica sempre que um helper puro puder ser extraído.
- READMEs: atualizar o marcador do item de convidado somente se Task 1/2 verdes; explicar que a rodada nativa real é opt-in e que login físico/update remoto continuam fora do convidado. Manter unchecked os itens físicos.
- `test_readme_contract.py` atualizado para o novo texto/marcador e continua exigindo os itens físicos pendentes.

- [ ] **Step 1: Escrever testes falhando** de contrato do Probe/guest e README; rodar e confirmar RED.
- [ ] **Step 2: Implementar os passos QML/guest e stubs descartáveis**, preservando isolamento (`MAFU_NESTED`, cgroup, bwrap, sem `/home`/`/run/user`/`/dev/input`/rede).
- [ ] **Step 3: Rodar testes puros** `python3 -B -m unittest laboratorio.tests.test_guest_matrix laboratorio.tests.test_guest_probe_contract laboratorio.tests.test_shell_update laboratorio.tests.test_readme_contract` e confirmar GREEN.
- [ ] **Step 4: Tentar a rodada nativa opt-in somente se `ANANTA_TEST_PREFIX` e infraestrutura isolada estiverem disponíveis**; se indisponível, registrar comando, motivo e não marcar a validação física/compositor real como executada.
- [ ] **Step 5: Commit local na branch de trabalho** somente com os arquivos da task, se autorização de branch se aplicar.

---

## Verification

- `python3 -B -m unittest laboratorio.tests.test_guest_matrix laboratorio.tests.test_guest_probe_contract laboratorio.tests.test_shell_update laboratorio.tests.test_readme_contract`
- `python3 testar-portabilidade.py --help` e `python3 testar-portabilidade.py contrato --puro` (sem rede/sessão real)
- `python3 -B -m unittest discover -s laboratorio/tests -p 'test_*.py'`
- Revisão independente somente leitura com Neon; corrigir findings confirmados.
- Relatório final separa: (a) cobertura pura/harness implementada e testada; (b) rodada nativa/guest que exigiu ambiente ausente; (c) login físico/update remoto impossíveis sem ambiente real.
