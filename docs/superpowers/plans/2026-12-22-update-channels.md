# Canais de atualização e notas de lançamento — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Oferecer canais `stable`, `beta` e `nightly` no atualizador da Ananta, persistindo a escolha com segurança e exibindo notas de lançamento ao usuário.

**Architecture:** `shell_update.py` valida e persiste o canal em arquivo de estado estrito, escolhe a branch remota correspondente e busca notas de um `RELEASE_NOTES.md` opcional no topo do release. `ShellUpdateService.qml` e `ShellUpdatePage.qml` expõem seleção acessível, confirmação e notas em PT/EN, sem mudar o fluxo de instalação/rollback/pin. O design/UI é responsabilidade do Helium; testes puros mockam Git/rede e usam HOME/XDG descartáveis.

**Tech Stack:** Python 3.11+ (`unittest`), QML/Quickshell, `ShellUpdateProbe.qml`, Node (`test_i18n.mjs`), Markdown de release.

**Spec:** `README.pt-BR.md`/`README.md` seção 9 e `docs/superpowers/plans/2026-12-21-settings-editor-reliability.md`; novos pré-requisitos 1.0 registrados em 22/12/2026.

## Global Constraints

- Não tocar na sessão real, rede real, HOME real ou autostart; testes puros devem simular Git/processos e usar pastas descartáveis.
- Preservar instalação, rollback, pin de login, backup/rollback de configuração e contrato `ShellUpdateService` existentes.
- `MAFU_NESTED`, `ANANTA_GUEST`, `WAYLAND_SOCKET` e `ANANTA_LAB_PIN` continuam bloqueando o atualizador real; o convidado só pode testar UI/gate.
- Sem dependências externas; entradas novas validadas estritamente (canal, notas UTF-8 limitadas, arquivo regular do dono, sem symlink).
- UI deve ser acessível por teclado/leitor de tela, caber em 456 px e 946 px sem clipping, respeitar `prefs.motion`, e ter copy PT/EN no catálogo.
- Nenhum commit/push fora da branch de trabalho; atualizar marcador do roadmap apenas com testes verdes.

## Review Focus

- Canal selecionado deve persistir somente se o `key` da instalação ainda bate; arquivo adulterado/symlink/valor inválido deve falhar sem escrita nem rede.
- `check` deve clonar a branch do canal escolhido (não sempre `main`), retornar `channel` e `notes` seguras, e `apply`/`rollback` devem manter a chave/revisão e nunca baixar outra branch silenciosamente.
- Notas ausentes, longas, com bytes inválidos ou tentativa de HTML/controle devem ser tratadas como texto puro truncado/seguro, nunca executadas ou injetadas em QML.
- Erros de rede/canal inexistente mantêm rollback offline disponível e não deixam oferta obsoleta.
- Fluxo de teclado/Esc/foco em `ShellUpdatePage.qml` continua sem prender foco ou confirmar sem intenção; PT/EN e todos os estados visuais existentes permanecem legíveis.

---

### Task 1: Backend de canais, branch e notas de release (Luna 6, `xhigh`)

**Files:**
- Modify: `laboratorio/shell_update.py`
- Modify: `laboratorio/tests/test_shell_update.py`
- Add: `RELEASE_NOTES.md` (notas iniciais PT/EN ou seção curta; opcional no protocolo)

**Interfaces:**
- `CHANNELS = ("stable", "beta", "nightly")`, `CHANNEL_BRANCHES = {"stable": "main", "beta": "beta", "nightly": "nightly"}`, `DEFAULT_CHANNEL = "stable"`, `RELEASE_NOTES_FILE = "RELEASE_NOTES.md"`, `NOTES_LIMIT = 8192`.
- `_channel(env) -> str` lê `ananta_state.state_home(env)/ananta/update-channel` (default `stable`; valida regular/UID/sem symlink/valor); `_set_channel(env, expected_state, channel)` grava atômico com lock/checagem.
- `_remote(folder, expected="", channel="stable")`: valida canal, clona `--branch` mapeado; `_manifest` permite `RELEASE_NOTES.md` opcional (100644, sem path traversal) **sem incluí-lo em `files`** ou `deploy.RELEASE_FILES`; `_remote` remove/pop de `files` antes de comparar `_blobs(target)` (notas diferentes com código idêntico não podem marcar `different=true`). `_notes(folder)` lê conteúdo via Git (`show HEAD:RELEASE_NOTES.md` quando listado), decodifica UTF-8, limita a 8192 bytes, remove controles perigosos/rejeita inválido, devolve string simples. Branch inexistente deve ser classificada como `UpdateError("nochannel")` (via `ls-remote --heads` ou classificação segura do stderr), não como `network`.
- `request(args, env)` acrescenta ação `("channel", 3)` (`channel`, `key`, `novo_canal`), exige `key == info["key"]`, persiste sob a mesma trava de armazenamento da instalação (`daily_install._storage_lock`) para evitar corrida e retorna info atualizada; `info` inclui `channel`; `check`/`apply` incluem `channel` e `notes`; `apply` usa o mesmo canal da oferta e preserva `revision`, `key`, rollback e pin. Ação/entrada inválida nunca chama clone/rede.
- Persistência: `state_home` pode vir relativo; exigir caminho absoluto, diretório `0700`, arquivo regular do dono sem symlink e gravação atômica `0600`.

- [ ] **Step 1: Testes falhando** em `test_shell_update.py` para: default stable e cada canal escolhe a branch certa no `clone`; branch ausente vira `nochannel`; persistência sob trava, permissões 0600, rejeição de key errada/canal inválido/arquivo symlink/owner errado; notes válidas/ausente/muito longa/UTF-8 inválido/controle; **regressão crítica: notas diferentes com código idêntico => `different == false`**; `info` e `check` retornam campos novos; `apply`/`rollback`/`pin` preservam comportamento e chave; gate nested/guest continua bloqueando.
- [ ] **Step 2: Confirmar RED:** `cd laboratorio && PYTHONPATH=tests python3 -B -m unittest test_shell_update`.
- [ ] **Step 3: Implementar backend mínimo** com escrita atômica/segura e atualizar fixture para incluir/omitir notas quando necessário; `RELEASE_NOTES.md` curto com o formato aceito.
- [ ] **Step 4: Confirmar GREEN** no teste focado e no contrato amplo relevante.

### Task 2: UI de canais/notas no atualizador (Helium, `high`, design/UI incluído)

**Files:**
- Modify: `laboratorio/ShellUpdateService.qml`
- Modify: `laboratorio/ShellUpdatePage.qml`
- Modify: `laboratorio/tests/ShellUpdateProbe.qml`
- Modify: `laboratorio/Translations.js`
- Modify: `laboratorio/tests/test_i18n.mjs` se necessário
- Modify: `README.pt-BR.md`, `README.md`, `laboratorio/tests/test_readme_contract.py`

**Interfaces:**
- Serviço valida `channel` em `CHANNELS` e `notes` como texto limitado; expõe `channels` e método `setChannel(name)` (ou equivalente) que só envia `channel key nome` quando `info.key` existe e há mudança; `start(action)` continua compatível com info/check/apply/rollback/pin. `apply` usa o `info.channel` da oferta (não a seleção pendente); `canInstall` exige canal da oferta compatível; troca de canal não é otimista e só muda após resposta OK. `nochannel` entra no vocabulário de erro.
- Página mostra canal atual, seletor acessível de três canais, confirmação antes de trocar, descrição/aviso do canal e bloco de notas de lançamento em texto puro (`textFormat: Text.PlainText`), incluindo estados vazio/erro/ocupado; em `check`/`apply`, atualiza notas e canal sem perder rollback offline.
- `ShellUpdateProbe.qml` cobre escolha de canal, confirmação de troca, verificação/check com notas, estados de erro e PT/EN; preserva os passos existentes de install/pin/rollback/offline/managed.

- [ ] **Step 1: Testes/probe falhando** para o contrato QML e i18n (novos campos/controles/notas/canais) e atualizar expectativas do probe sem quebrar passos antigos.
- [ ] **Step 2: Implementar serviço e página com design acessível/consistente nos cinco estilos**, atualizando traduções e documentação.
- [ ] **Step 3: Verificação:** `node --test laboratorio/tests/test_i18n.mjs laboratorio/tests/test_launcher_ui.mjs`; rodar `ShellUpdateProbe.qml` em ambiente virtual/offscreen se disponível (atualizar fixture/contagem em `validar_paineis.py`) e registrar se indisponível, sem usar sessão real.
- [ ] **Step 4: Confirmar GREEN dos testes puros e atualizar `test_readme_contract.py`/READMEs** somente após aceite; commit local na branch.

---

## Verification

- `cd laboratorio && PYTHONPATH=tests python3 -B -m unittest test_shell_update test_updates test_shell_profile`
- `node --test laboratorio/tests/test_i18n.mjs laboratorio/tests/test_launcher_ui.mjs`
- `python3 testar-portabilidade.py contrato --puro`
- `python3 -B -m unittest discover -s laboratorio/tests -p 'test_*.py'`
- Revisão independente somente leitura com **Neon**; corrigir findings confirmados e registrar evidências.

## Notas de escopo

- `stable → main` preserva o comportamento atual, mas `main` está à frente da beta pública; documentar que o rótulo é provisório até existirem branches/releases estáveis de verdade. As branches `beta`/`nightly` e o `RELEASE_NOTES.md` precisam ser publicados no remoto para o item operar de ponta a ponta; o código e os testes podem ficar prontos sem fingir que as refs existem.
