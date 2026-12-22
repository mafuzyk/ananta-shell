# Recuperação guiada e modo seguro — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Oferecer diagnóstico somente leitura e recuperação guiada para restaurar uma configuração funcional da Ananta (instalação interrompida, versão instalada danificada, início automático/configuração de sessão a reparar e perfil com undo disponível), sem tocar na sessão real em diagnósticos e sem apagar dados pessoais.

**Architecture:** Um planejador puro decide os passos seguros a partir de um estado coletado; `user_install.py` expõe `recovery_report(env)` (somente leitura, sem criar pastas) e `recover(env, apply=False)` com ações explícitas limitadas às primitivas existentes (`_recover`/journal, `reparar`/configure_session, `reverter`, `configure_portable`). CLI `recuperar [--json] [--aplicar]` e o alias `modo-seguro` expõem o relatório/aplicação. A UI (Helium) mostra o plano, confirmação explícita e resultado, usando protocolo JSON validado em QML; nunca aplica nada ao abrir a página.

**Tech Stack:** Python 3.11+ (`unittest`), QML/Quickshell, catálogo i18n, `ShellUpdateProbe.qml`/novo probe de recuperação.

**Spec:** `README.pt-BR.md`/`README.md` seção 9, `docs/superpowers/plans/2026-12-21-phase6-performance-stability.md` (recuperação limitada já existente), `laboratorio/user_install.py`, `laboratorio/portable_config.py`, `laboratorio/shell_profile.py`.

## Global Constraints

- `recovery_report` e o primeiro carregamento da UI são estritamente somente leitura: não criar diretórios, locks persistentes, backups nem alterar mtime.
- `recover(..., apply=False)` nunca escreve; `apply=True` só executa ações explícitas/seguras e respeita registros de propriedade, symlinks, conflitos e permissões existentes. Sem `sudo`, sem root, sem sessão real em testes.
- Nunca apagar/apenas exportar dados pessoais (notas, tarefas, cidade, fusos, histórico, pastas locais); nunca reiniciar compositor/serviços reais.
- Em ambiente `MAFU_NESTED`/convidado ou sem identidade verificada, não iniciar/alterar sessão real; UI/probe usam HOME/XDG descartáveis.
- UI acessível por teclado/leitor de tela, PT/EN, focos visíveis e confirmação antes de qualquer ação mutável; design/UI sob responsabilidade do Helium.
- Sem dependências externas; atualizar README/marcador somente após testes verdes; commits apenas na branch de trabalho.

## Review Focus

- Home inexistente/vazio, instalação ausente, journal `pendente.json` malformado, release corrompida, systemd ausente e arquivo symlink: relatório deve ser seguro e explícito, sem exceção não tratada nem escrita.
- Ação de rollback/reparo não pode rodar quando pré-requisitos não existem; ação pedida inválida deve ser recusada, e nenhuma ação pode apagar perfil pessoal.
- `modo-seguro` deve sugerir/executar apenas reparos reversíveis e preservar bypass/rollback; não pode duplicar processos nem alterar autostart silenciosamente sem comando explícito.
- Protocolo JSON rejeita campos faltando/tipos errados/strings enormes; QML não executa nada fora de confirmação, e erro mantém estado anterior visível.
- Testes nunca usam HOME real, `systemctl` real, Hyprland real ou rede.

---

### Task 1: Planejador puro + relatório/ações seguras + CLI (Luna 6, `xhigh`)

**Files:**
- Create: `laboratorio/recovery.py` (puro, sem I/O)
- Test: `laboratorio/tests/test_recovery.py`
- Modify: `laboratorio/user_install.py`
- Modify: `laboratorio/tests/test_user_install.py`
- Modify: `ananta-hyprland` (ajuda e roteamento de `recuperar`/`modo-seguro` se necessário)

**Interfaces:**
- `recovery.plan(state: dict) -> dict` puro/determinístico. Entrada contém `pending`, `installed`, `previous`, `currentVersionOk`, `pin`, `pinMatch`, `compositorMode`, `configRepairable`, `profileUndoAvailable`; saída contém `steps` (`finish`, `rollback`, `repair`, `profile` com `available`, `reason`), `safeMode` (`editor|repair|rollback|reinstall|healthy`) e `summary`. Não faz I/O.
- `user_install.recovery_report(env) -> dict`: lê instalação/journal/pin/inspect_compositor_target/undo de perfil e retorna relatório JSON-serializável sem criar arquivos; `recover(env, *, apply=False) -> dict` executa somente `finish` (journal), `repair` (Hyprland `configure_session`; portável via `portable_config.configure` dos compositores registrados), `rollback` (`install("reverter")`) mediante `apply=True`, em ordem segura, e retorna ações feitas/puladas/erros sem perder relatório anterior; `restore_profile` só via chamada explícita se existir `profile-undo.json` válido e `shell_profile.undo_profile` aceitar.
- CLI `user_install.py recuperar [--json] [--aplicar]` e aliases `recover`/`modo-seguro`/`safe-mode`: sem `--aplicar` imprime plano (texto ou JSON), com `--aplicar` só executa passos disponíveis e imprime resultado; `ananta-hyprland` encaminha esses comandos como os existentes, mantendo help PT/EN.

- [ ] **Step 1: Testes falhando** em `test_recovery.py` para todas as combinações do plano; em `test_user_install.py` para relatório vazio/sem criação de diretórios/mtime inalterado, instalação válida/anterior/pin coerente/incoerente, journal interrompido, symlink/arquivo inválido, `apply=False` sem escrita e `apply=True` com mocks das primitivas; CLI `recuperar --json` e `--aplicar` em HOME descartável.
- [ ] **Step 2: Confirmar RED:** `python3 -B -m unittest laboratorio.tests.test_recovery laboratorio.tests.test_user_install`.
- [ ] **Step 3: Implementar `recovery.py`, relatório/ações e CLI**, reutilizando primitivas e validações de propriedade existentes; não alterar sessão real.
- [ ] **Step 4: Confirmar GREEN** com os testes focados e `python3 -B -m unittest laboratorio.tests.test_daily_install laboratorio.tests.test_daily_session laboratorio.tests.test_service_recovery`.

### Task 2: UI de recuperação guiada/modo seguro (Helium, `high`, design/UI incluído)

**Files:**
- Create: `laboratorio/RecoveryService.qml`
- Modify: `laboratorio/shell.qml` (expor serviço apenas em contexto permitido)
- Modify: `laboratorio/ShellUpdatePage.qml` ou nova página de Ajustes + `SettingsCatalog.js`/`SettingsBody.qml`
- Test: `laboratorio/tests/ShellUpdateProbe.qml` ou `laboratorio/tests/RecoveryProbe.qml`
- Modify: `laboratorio/Translations.js`
- Modify: `README.pt-BR.md`, `README.md`, `laboratorio/tests/test_readme_contract.py`

**Interfaces:**
- `RecoveryService.qml`: chama somente `user_install.py recuperar --json`, valida resposta (ok, tipos, limites, passos conhecidos) e oferece `apply(step)` com confirmação; nunca chama `--aplicar` ao abrir/read; `busy/error/completed/report` observáveis; bloqueia em unavailable/managed/nested.
- Página exibe resumo e passos disponíveis (`Finalizar atualização interrompida`, `Voltar à versão anterior`, `Reparar configuração da sessão`, `Restaurar último perfil` quando aplicável), com confirmação explícita, foco/Esc/teclado, estados vazio/ocupado/erro/sucesso e copy PT/EN; modo seguro deve ser compreensível e não apagar dados pessoais.
- Probe offscreen/`MAFU_NESTED` com HOME/XDG descartáveis cobre: leitura sem escrita, selo/estado, botão só habilita com passo válido, confirmação/cancelamento, falha de protocolo, PT/EN e foco; nunca toca sessão real.
- READMEs marcam recuperação guiada/modo seguro como concluído na `main` somente após backend+UI verdes; manter itens físicos pendentes e atualizar `test_readme_contract.py`.

- [ ] **Step 1: Testes/probe falhando** para validação de protocolo, estados, confirmação, foco, traduções e documentação.
- [ ] **Step 2: Implementar serviço/página com design consistente nos cinco estilos**, sem executar ações automaticamente.
- [ ] **Step 3: Rodar testes puros/Node e probe offscreen se disponível**; registrar indisponibilidade sem fingir execução real.
- [ ] **Step 4: Confirmar GREEN e commit local na branch.**

---

## Verification

- `python3 -B -m unittest laboratorio.tests.test_recovery laboratorio.tests.test_user_install laboratorio.tests.test_daily_install laboratorio.tests.test_daily_session laboratorio.tests.test_service_recovery laboratorio.tests.test_readme_contract`
- `node --test laboratorio/tests/test_i18n.mjs laboratorio/tests/test_launcher_ui.mjs`
- `python3 testar-portabilidade.py contrato --puro`
- `python3 -B -m unittest discover -s laboratorio/tests -p 'test_*.py'`
- Revisão independente somente leitura com **Neon**; corrigir findings confirmados.
