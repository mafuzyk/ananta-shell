# Fase 6 — Desempenho e estabilidade Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Medir e melhorar o custo de CPU, memória e latência da Ananta em Hyprland, Niri, MangoWC e labwc, mantendo a sessão recuperável quando um serviço falhar.

**Architecture:** Um executor Python cria sessões descartáveis, coleta amostras de `/proc`, tempos de abertura e estados do compositor, e grava resultados JSON versionados. Um módulo separado calcula estatísticas robustas e compara os quatro backends. O supervisor existente ganha recuperação limitada por serviço, com backoff, limite de tentativas e estado observável.

**Tech Stack:** Python 3.11+, biblioteca padrão, `unittest`, Quickshell IPC, processos Wayland descartáveis, `/proc` e `/sys`.

**Spec:** `README.pt-BR.md`, seção “6. Desempenho e estabilidade”.

## Global Constraints

- Medir Hyprland, Niri, MangoWC e labwc com o mesmo protocolo e os mesmos cenários.
- Medir CPU em repouso, memória em sessão longa e tempo de abertura do lançador e dos ajustes.
- Não tocar na sessão real durante os testes; usar `ANANTA_TEST_PREFIX` e diretórios descartáveis.
- Falha de um serviço deve ser recuperada sem reiniciar a área de trabalho inteira.
- Sem dependências Python externas e sem alterar o comportamento do Hyprland existente.
- Amostras indisponíveis devem ser marcadas como indisponíveis, nunca convertidas em zero.

## Review Focus

- Compositor ausente ou incapaz de iniciar: o relatório deve registrar `unavailable` e continuar com os demais.
- Processo que encerra durante a coleta: o executor deve fechar subprocessos e preservar o relatório parcial.
- CPU e memória com valores inválidos ou `/proc` incompleto: a amostra deve ser rejeitada com motivo explícito.
- Serviço que falha repetidamente: deve respeitar backoff e limite, sem loop de reinício infinito.
- Abertura lenta ou IPC indisponível: latência deve ter timeout e estado `timeout`, sem travar a shell.

---

### Task 1: Contrato de métricas e estatísticas

**Files:**
- Create: `laboratorio/performance_metrics.py`
- Test: `laboratorio/tests/test_performance_metrics.py`

**Interfaces:**
- Produces `Sample`, `summarize(samples)`, `compare(reports)` e `write_report(path, report)`.
- Cada relatório contém backend, cenário, amostras, média, mediana, p95, mínimo, máximo e motivos de indisponibilidade.

- [ ] Escrever testes para amostras válidas, dados ausentes, p95 determinístico, comparação entre backends e JSON estável.
- [ ] Rodar `python3 -m unittest laboratorio.tests.test_performance_metrics` e confirmar falhas iniciais.
- [ ] Implementar o módulo sem dependências externas e rejeitar NaN, infinito e percentuais fora dos limites.
- [ ] Rodar os testes novamente e confirmar aprovação.
- [ ] Commitar `feat: add performance metrics contract`.

### Task 2: Executor comparável dos quatro compositores

**Files:**
- Create: `laboratorio/measure_performance.py`
- Modify: `testar-portabilidade.py`
- Test: `laboratorio/tests/test_measure_performance.py`

**Interfaces:**
- `run_measurement(backend, scenario, env, clock=...) -> dict`.
- CLI `python3 measure_performance.py --backend all --output <json>`.

- [ ] Testar comandos simulados, compositor ausente, timeout, encerramento antecipado e limpeza de processos.
- [ ] Implementar cenários `idle`, `launcher`, `settings` e `long_session`, com o mesmo warm-up e duração em cada backend.
- [ ] Coletar CPU/memória do processo da shell e seus filhos, além dos tempos de abertura via IPC.
- [ ] Adicionar `contrato --performance` opt-in, sem executar compositores no contrato puro.
- [x] Executar uma rodada real com `ANANTA_TEST_PREFIX` e salvar relatório em `/tmp/opencode/phase6-performance.json`.
- [ ] Commitar `feat: add isolated compositor performance runner`.

### Task 3: Otimização guiada por baseline

**Files:**
- Modify: `laboratorio/system_stats.py`
- Modify: componentes QML que aparecem no perfil
- Test: testes específicos dos componentes alterados

**Interfaces:**
- Manter o contrato existente de `system_stats.py`.
- Alterar somente caminhos comprovados pelo relatório da Task 2.

- [ ] Identificar os três maiores custos por cenário e registrar os valores antes da alteração.
- [ ] Escrever testes de regressão para polling, processos e carregamento envolvidos.
- [ ] Aplicar a menor otimização que preserve atualização visual e acessibilidade.
- [ ] Reexecutar o mesmo protocolo e exigir redução mensurável sem regressão de latência.
- [ ] Commitar `perf: reduce measured compositor session cost`.

### Task 4: Recuperação de serviços

**Files:**
- Modify: `laboratorio/daily_session.py`
- Modify: `laboratorio/SessionContext.qml`
- Test: `laboratorio/tests/test_daily_session.py` e testes QML relacionados

**Interfaces:**
- Supervisor expõe `serviceState`, `restartCount`, `lastFailure` e `nextRetryAt` no status IPC.
- Recuperação aceita somente serviços pertencentes à sessão atual, com no máximo três tentativas e backoff de 1, 2 e 4 segundos.

- [ ] Escrever testes para falha única, falhas consecutivas, processo substituído, lock ativo e serviço não pertencente à sessão.
- [ ] Implementar recuperação por serviço com pidfd/ownership check, backoff e cancelamento no logout.
- [ ] Expor estado no diagnóstico e no status da shell sem reiniciar o desktop completo.
- [ ] Rodar testes unitários e uma sessão isolada encerrando um serviço controlado.
- [ ] Commitar `feat: recover failed session services safely`.

### Task 5: Verificação final e documentação

**Files:**
- Modify: `README.md`
- Modify: `README.pt-BR.md`
- Modify: `testar-portabilidade.py`

- [ ] Rodar contrato puro, testes Node, testes Python afetados e quatro smoke tests nativos.
- [ ] Comparar relatório antes/depois e verificar que todos os backends têm estado explícito.
- [ ] Documentar comando, formato do relatório, limites da medição e pré-requisitos físicos ainda não comprovados.
- [ ] Rodar `git diff --check` e revisar arquivos alterados.
- [ ] Commitar `docs: document phase six performance validation`.

