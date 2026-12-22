<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/ananta-mark-inverse.svg">
  <img src=".github/assets/ananta-mark.svg" width="132" alt="Serpente enrolada da Ananta em meio-tom">
</picture>

<h1>Ananta Shell</h1>

<p><a href="README.md">English</a> · Português (Brasil)</p>

<p>Uma área de trabalho em Quickshell para Hyprland. Escolha um papel de parede, organize a tela e salve o conjunto como um estilo.</p>

<p><a href="#instalação"><strong>Instalação</strong></a> · <a href="#personalização">Personalização</a> · <a href="#atalhos">Atalhos</a> · <a href="#atualizações-e-recuperação">Atualizações e recuperação</a> · <a href="#roadmap">Roadmap</a></p>

<a href=".github/assets/Ananta-Hyprland-V3.mp4?raw=true">
  <img src=".github/assets/desktop.webp" width="960" alt="Ananta no Hyprland com visualizador de áudio, lançador radial, prévia da tela de bloqueio e seletor de estilos">
</a>

<p><sub><a href=".github/assets/Ananta-Hyprland-V3.mp4?raw=true"><strong>Ver demonstração com som</strong></a> · Hyprland · 1:06 · MP4 em 1080p · 19 MB</sub></p>

</div>

**[0.1.0-beta.1](VERSION)** · Hyprland, com suporte experimental a Niri, MangoWC e labwc.

## Instalação

Você vai precisar do Git e do Python 3.11 ou mais recente. Execute os comandos com a sua conta de usuário. A opção `--plan` mostra o que falta antes de abrir o instalador.

```sh
git clone https://github.com/mafuzyk/ananta-shell.git
cd ananta-shell
./install --plan
./install
```

Se o idioma do sistema for português, o instalador abre em português do Brasil. Nos demais idiomas, abre em inglês. Pressione **F2** para trocar de idioma sem perder suas escolhas. Para escolher ao iniciar, use `./install --lang pt` ou `./install --lang en`. A opção `--lang auto` segue o idioma do sistema.

Navegue com **↑ ↓**, marque ou desmarque recursos com **Espaço** e pressione **Enter** para revisar o plano. Role até o fim e pressione **I** para instalar ou **Esc** para cancelar. Só o gerenciador de pacotes do sistema precisa de privilégios de administrador.

Na primeira tela do `./install`, escolha **Hyprland, Niri, MangoWC ou labwc** com **↑ ↓** e confirme com **Enter**. A opção automática segue a sessão atual e usa Hyprland se não a reconhecer. Na tela de recursos, **C** ou **←** reabre a lista sem perder suas escolhas.

Também é possível indicar o compositor no comando. Por exemplo, `./install --compositor niri --keyboard br-abnt2` instala o compositor e as dependências, salva uma cópia da configuração existente e adiciona atalhos e início automático para o próximo login no Niri. Repita para `mangowc` (também aceita `mango`) ou `labwc`. A sessão atual continua aberta. Use `--no-autostart` para pular a configuração.

Execute `~/.local/bin/ananta-niri doctor` para verificar dependências, `repair` para restaurar os blocos gerenciados ou `disable` para removê-los. Nas outras sessões, use `ananta-mangowc` ou `ananta-labwc`. Eles compartilham a instalação com `~/.local/bin/ananta-hyprland`. Encerre outras barras e serviços de notificações antes de iniciar a Ananta. `--local --repair` configura a sessão sem instalar pacotes.

<details>
<summary>Prévia do instalador, distribuições e pacotes opcionais</summary>

<img src=".github/assets/installer.png" width="860" alt="Instalador no aerynOS com cinco grupos de recursos e dois pacotes que faltam nesta máquina">

O instalador inclui listas de pacotes para aerynOS, Arch Linux, Fedora e Ubuntu. A disponibilidade depende da distribuição e dos repositórios habilitados. Se faltar um pacote essencial no catálogo local, o instalador para antes de modificar o sistema. No NixOS, execute `./install --nix` e aplique primeiro o módulo gerado.

| Na pasta do projeto | O que faz |
| --- | --- |
| `./install --minimal` | Começa só com os recursos essenciais para o compositor escolhido. |
| `./install --local` | Instala apenas a shell e os atalhos se você já tiver as dependências. |
| `./install --yes` | Pula o menu. O gerenciador de pacotes ainda pede confirmação. |
| `./install --compositor hyprland` | Escolhe `auto`, `hyprland`, `niri`, `mangowc`, `labwc` ou `none`. |
| `./install --keyboard br-abnt2` | Define o layout do teclado (`--teclado` em português; padrões como `br-abnt2`, `us` e `pt`). |
| `./install --no-session-services` | Pula os serviços opcionais da sessão (`--sem-servicos-sessao`; portal Wayland, Polkit e KWallet). |
| `./ananta-hyprland doctor` | Verifica as ferramentas essenciais e opcionais sem iniciar uma sessão. |

A interface usa Quickshell e Qt. O Matugen extrai as cores do papel de parede. Fundos em vídeo usam Qt Multimedia, FFmpeg e ffprobe. A captura de tela usa grim, Cairo e wl-copy, além do ImageMagick para JPEG e WebP. A gravação de tela usa wf-recorder.

</details>

## Ajustes do compositor

Abra **Configurações** na sessão em uso e selecione **Hyprland**, **Niri**, **MangoWC** ou **labwc**. Apenas a aba do compositor ativo aparece. Nos três novos compositores também é possível abrir a aba diretamente, por exemplo com `~/.local/bin/ananta-niri action compositor`.

Em Niri, MangoWC e labwc, use **Aplicar** (`Ctrl+S`) para validar e gravar as alterações ou **Descartar** para limpar o rascunho. **Recarregar** lê as mudanças feitas por outro programa. **Restaurar cópia** recupera o arquivo da gravação anterior, salvo ao lado do original com o sufixo `.ananta-previous`. Essa cópia é separada do backup de instalação. O editor usa os caminhos padrão e recusa arquivos indiretos ou alterados durante a edição.

No Niri e no MangoWC, confirme alterações de monitor em até 15 segundos ou elas serão revertidas. No labwc, o editor preserva áreas de trabalho nomeadas e impede reduzir a quantidade abaixo do número de nomes existentes. As opções de menus controlam os ícones e o comportamento do clique.

## Como iniciar no Hyprland

Se **nenhuma outra shell gráfica estiver em execução**, abra um terminal no Hyprland e inicie a Ananta.

```sh
~/.local/bin/ananta-hyprland start
```

Acrescente `--brightness` para habilitar os controles de brilho, gama e luz noturna em equipamentos compatíveis. Para encerrar a Ananta, use `~/.local/bin/ananta-hyprland stop`.

<details>
<summary>Já usa o end4-pC?</summary>

Salve antes o que quiser manter do histórico temporário do end4-pC. O primeiro comando verifica a sessão sem alterá-la. Se a verificação passar, o segundo fecha a interface do end4-pC e inicia a Ananta. O Hyprland e seus aplicativos continuam abertos.

```sh
~/.local/bin/ananta-hyprland check && ~/.local/bin/ananta-hyprland try
```

Para voltar ao end4-pC, execute `~/.local/bin/ananta-hyprland stop`. Para testar os controles de tela durante a troca, acrescente `--brightness` ao comando `try`.

</details>

**Iniciar no login.** O `./install` configura o início automático no Hyprland, criando `~/.config/hypr/hyprland.lua` (preferido) ou `hyprland.conf` a partir de `/usr/share/hypr/` em instalações novas que ainda não têm configuração do Hyprland. Use `--no-autostart` para pular essa etapa, ou `--local` para instalar apenas a shell e os atalhos. Uma configuração existente do end4-pC é preservada. Você pode gerenciar o início automático manualmente com `~/.local/bin/ananta-hyprland enable` e `disable`: o `enable` adiciona um bloco gerenciado a um `hyprland.lua` existente (preferido quando existe) ou ao `hyprland.conf`; sem nenhum desses arquivos, ele usa um serviço de usuário do systemd e precisa de uma sessão que inicie `graphical-session.target`. Ao atualizar de uma instalação anterior, execute `./install --repair` ou `~/.local/bin/ananta-hyprland repair` para atualizar com segurança um início automático existente.

## Personalização

As duas imagens mostram a Ananta no Hyprland. Ao trocar de estilo, o lançador, a barra e a dock mudam juntos. Você também pode manter a disposição dos elementos e trocar só as cores.

| macOS Sonoma · Launchpad e dock de vidro | KDE Plasma 6 · Kickoff e painel flutuante |
| :---: | :---: |
| [![Grade de aplicativos em tela cheia sobre a dock centralizada](.github/assets/launchpad.webp)](.github/assets/launchpad.webp) | [![Menu por categorias acima do painel inferior ao pôr do sol](.github/assets/kickoff.webp)](.github/assets/kickoff.webp) |

**Comece pelo papel de parede.** Escolha uma paleta fixa ou deixe o Matugen extrair as cores da imagem. **Exportar prévia** abre uma página local para comparar as nove paletas com o mesmo fundo.

**Experimente um estilo.** Em **Estilos**, escolha **Completo** para aplicar o papel de parede, a paleta e as imagens de perfil junto com o layout. Escolha **Só layout** para manter suas imagens e cores. Se mudar de ideia durante o download, escolha outro estilo. A Ananta aplica sua última escolha.

**Tema Ananta.** O estilo **Ananta** usa os papéis de parede próprios `ananta-noite.webp` e `ananta-aurora.webp`, barra côncava, dock em vidro e o ritmo Ananta de animação. Ajuste o conjunto pelo editor visual e salve como novo estilo; a tela de boas-vindas também oferece o atalho para experimentá-lo.

**Windows 8.1 Revamped (Metro + Fluent).** Escolha o estilo em **Estilos** ou na tela de boas-vindas. O Iniciar abre em tela cheia com grupos horizontais de blocos dinâmicos e Dashboard integrado. Use Tab para trocar de grupo, as setas para navegar e Enter para abrir um bloco. Digite para pesquisar. Esc volta da busca ou do Dashboard aos blocos. Por padrão, a barra inferior começa à esquerda.

Os estilos nativos aceitam os modos claro e escuro. O Metro combina `metro-revamped.webp` com superfícies Fluent claras (`#eef2f6`) ou escuras (`#14181f`).

**Aplicativos na área de trabalho.** Em **Estilos**, adicione ou remova até 32 atalhos nos temas nativos. No Metro, também dá para clicar com o botão direito no bloco de um aplicativo. Os atalhos ficam no computador ao exportar perfis. Ao iniciar, a shell procura os aplicativos exportados pelo Flatpak tanto na conta quanto no sistema.

**Brilho no Hyprland.** Selecione **Telas e histórico** na instalação. Se as dependências já estiverem instaladas, execute `./install --local --repair --brightness --compositor hyprland` e entre novamente na sessão. O controle físico requer uma tela com retroiluminação compatível ou DDC/CI e permissão de acesso ao dispositivo.

**Salve o layout.** Mova a barra, experimente a opção **Côncavas** e organize os widgets. Ao sair do formato côncavo, a barra recupera a distância anterior da borda. Em **Estilos**, escolha **Salvar como novo** para manter os dois layouts. Suas notas, tarefas e favoritos do lançador ficam no computador ao exportar um perfil.

**Papel de parede em vídeo.** Os vídeos começam sem som. Em **Ajustes finos**, você pode ativar o áudio, ajustar o volume separadamente e pausar o vídeo quando estiver na bateria ou com um aplicativo em tela cheia.

**Capture o momento certo.** Ao iniciar uma captura de região, a tela congela. Selecione a área com calma e faça anotações antes de copiar ou salvar a imagem.

## Atalhos

Ao adicionar atalhos ao `hyprland.lua` ou ao `hyprland.conf`, o comando `enable` pula as combinações que já estão em uso nesses arquivos. Em outras configurações, use os [nomes dos atalhos do Quickshell](laboratorio/daily_install.py#L54-L74) para definir suas combinações.

| Teclas | Ação |
| --- | --- |
| Super | Abrir o lançador |
| Super + I | Abrir os ajustes |
| Super + W | Escolher o papel de parede |
| Super + Alt + T | Alternar entre os modos claro e escuro |
| Super + Tab | Mostrar as áreas de trabalho |
| Super + V | Abrir o histórico da área de transferência |
| Super + M | Abrir os controles de mídia |
| Super + Shift + S | Congelar a tela e selecionar uma região |
| Super + Alt + R | Abrir a gravação de tela |

Na primeira vez que pressionar **Super + V**, escolha **Só texto** ou **Texto e imagens**. A Ananta lembra sua escolha neste computador. O histórico fica na memória mesmo se você reiniciar ou atualizar a shell durante a mesma sessão. Bloquear a tela, sair da sessão ou escolher **Desativar e limpar** apaga todos os itens, inclusive os fixados. Pause o histórico antes de copiar dados privados.

## Atualizações e recuperação

Abra **Ajustes → Atualizações** e escolha **Verificar atualizações**. A Ananta usa o Git para comparar os arquivos instalados com a branch do canal escolhido no GitHub. Confira a versão e o commit antes de escolher **Instalar atualização → Baixar e instalar**. Se você iniciou a Ananta pela pasta do projeto, escolha **Instalar nesta conta** para criar uma instalação local.

**Canais de atualização.** Em **Ajustes → Atualizações**, escolha entre `stable`, `beta` e `nightly`. O canal fica em `~/.local/state/ananta/update-channel` (respeitando `XDG_STATE_HOME`) e só muda após confirmação explícita e resposta do atualizador; a oferta anterior é descartada e é preciso verificar novamente. O canal `stable` aponta provisoriamente para `main`, enquanto `beta` e `nightly` usam as branches de mesmo nome. As branches remotas precisam ser publicadas no GitHub para o funcionamento de ponta a ponta.

**Notas de lançamento.** Quando o release inclui um `RELEASE_NOTES.md` na raiz, a página mostra até 8192 bytes como texto puro, sem interpretar HTML. Se o arquivo tiver entre 8192 bytes e 64 KiB (`NOTES_READ_LIMIT`), o atualizador marca `notesTruncated` e a página avisa que as notas foram limitadas; um arquivo acima de 64 KiB (`NOTES_READ_LIMIT`) é rejeitado como resposta inválida e a página mostra o erro sem alterar arquivos. Sem o arquivo, a página informa que não há notas; se o canal não existir no GitHub, aparece o erro `nochannel` e a restauração offline continua disponível.

A nova versão entra em uso na próxima vez que você abrir a Ananta pelo iniciador. A sessão atual, o perfil e os pacotes do sistema permanecem intactos. Para voltar, escolha **Restaurar versão anterior**. Essa opção funciona mesmo sem internet.

**Recuperação guiada e modo seguro.** Em **Ajustes → Atualizações**, o cartão **Recuperação guiada** lê o estado com `ananta-hyprland recuperar --json` (aliases `recover`, `modo-seguro` e `safe-mode`) de forma somente leitura: não cria pastas, não altera arquivos nem toca na sessão. Ele mostra o resumo, o **Modo seguro** recomendado e os passos disponíveis: **Finalizar atualização interrompida**, **Voltar à versão anterior**, **Reparar configuração da sessão** e **Restaurar último perfil** quando houver um backup válido. O botão de aplicar só age após confirmação explícita e depois chama `recuperar --aplicar <passo> --json` para o passo escolhido (`finish`, `rollback`, `repair` ou `profile`); sem confirmação nada muda, e um erro preserva o plano anterior visível para conferência.

O modo seguro só usa reparos reversíveis e nunca apaga notas, tarefas, cidade, fusos, histórico ou pastas locais. Seus dados pessoais são preservados e a sessão aberta não é reiniciada. A restauração de perfil acontece somente pelo passo explícito `recuperar --aplicar profile` (ou pela função `restore_profile`); `recuperar --aplicar` sem passo não restaura o perfil automaticamente. A recuperação fica bloqueada em sessão bloqueada, em ambiente convidado ou aninhado (`MAFU_NESTED`, `ANANTA_GUEST`, `WAYLAND_SOCKET`, `ANANTA_LAB_PIN`) e quando a instalação é gerenciada pelo sistema. O probe offscreen `RecoveryProbe.qml` cobre leitura sem escrita, protocolo JSON validado, confirmação e cancelamento, teclado/foco/Esc, perfil restaurável, PT/EN e estados vazio, ocupado, erro e sucesso, sempre com HOME/XDG descartáveis.

Se a Ananta já inicia automaticamente, escolha **Usar no próximo login** para atualizar essa cópia também. Seus atalhos e ajustes de tela serão mantidos. A lista de pacotes do sistema nos ajustes rápidos é independente das atualizações da Ananta.

**Usa uma versão antiga?** Se a página de atualizações não aparecer ou faltarem dependências, execute o instalador na pasta do projeto.

```sh
git pull --ff-only
./install
```

Execute `~/.local/bin/ananta-hyprland help` para ver a lista completa. Os comandos em português continuam funcionando.

| Comando | O que faz |
| --- | --- |
| `settings` | Abre os ajustes da Ananta. |
| `version` | Mostra a versão e o hash do conteúdo. |
| `status` | Verifica a sessão em execução. |
| `stop` | Encerra a Ananta ou traz o end4-pC de volta. |
| `enable` | Inicia a versão em execução no próximo login. |
| `disable` | Desativa o início automático. |
| `update --source DIR` | Instala a partir de uma cópia local do código novo. |
| `rollback` | Volta a usar a versão instalada anteriormente. |
| `recover --json` (`recuperar --json`) | Mostra o plano de recuperação somente leitura; `--aplicar <passo>` aplica um único passo (`finish`, `rollback`, `repair` ou `profile`), inclusive `--aplicar profile` para restauração explícita; o alias `modo-seguro` é equivalente. |
| `uninstall` | Remove a Ananta e mantém o perfil. Antes, encerre a shell, desative o início automático e feche o editor. |

<details>
<summary>Onde ficam os ajustes e como rodar os testes</summary>

A sessão do Hyprland salva os ajustes em `~/.local/state/ananta/daily/shell.json`. O editor independente usa `~/.local/state/ananta/editor/` (com migração automática de mão única a partir do antigo `jay-preview/shell.json`, se existir; `jay-preview/config.toml` é mantido intacto). A prévia de paletas exportada fica em `~/.cache/ananta/preview/dashboard.html` e os vídeos preparados ficam em `~/.cache/ananta/wallpapers/`. A Ananta respeita `XDG_STATE_HOME` e `XDG_CACHE_HOME`.

```mermaid
flowchart LR
    H[Hyprland] --> D[Sessão de uso diário]
    E[Editor independente] --> B[ananta/editor]
    D --> A[ananta/daily]
```

Para rodar os testes de Python e JavaScript, use Python 3.11 ou mais recente e Node.js na raiz do repositório.

```sh
python3 -B -m unittest discover -s laboratorio/tests
node --test laboratorio/tests/test_*.mjs
```

Para rodar os contratos sem `systemd-run`, cgroup ou GPU:

```sh
python3 testar-portabilidade.py contrato --puro
```

O convidado isolado também cobre Windows 8.1 Revamped (`lookId=system:windows81`), atalhos personalizados e aplicativos padrões em estado descartável. A rodada nativa é opt-in: exige `ANANTA_TEST_PREFIX` e infraestrutura isolada, e registra `unavailable` com o motivo quando um compositor, prefixo ou display não está disponível. O convidado bloqueia atualizações com `MAFU_NESTED`, `ANANTA_GUEST` ou `WAYLAND_SOCKET`; login físico e atualização remota continuam fora do convidado.

Ao relatar problemas de hardware, informe o compositor, a distribuição, a configuração dos monitores e a saída de `./ananta-hyprland doctor`. Confira se há caminhos pessoais antes de publicar.

</details>

## Roadmap

Marcamos cada item quando ele chega a uma versão publicada e incluímos o link para as notas de lançamento. As etapas seguem a ordem de prioridade.

- [x] [**v0.1.0-beta.1**](https://github.com/mafuzyk/ananta-shell/releases/tag/v0.1.0-beta.1) — Primeira beta pública com cinco temas, instalador bilíngue e atualizador integrado.

### 1. Uso diário (Hyprland)

- [x] Tornar o foco, a navegação pelo teclado e o fechamento previsíveis em painéis, menus e diálogos. *(concluído em `main`)*
- [x] Manter os controles acessíveis em telas pequenas e em configurações com vários monitores e escalas diferentes. *(concluído em `main`)*
- [x] **Hardening do Hyprland para uso diário:** estabilidade de sessão, atalhos gerenciados, layout de teclado/ABNT2, apps padrões/XDG e serviços de sessão (KWallet, polkit e portal Wayland). *(concluído em `main`)*

### 2. Instalador

- [x] Tornar a detecção de distribuição e pacotes resiliente (aerynOS, Arch e derivados via `ID_LIKE`, Fedora, Ubuntu/Debian e NixOS), com fallback por gerenciador de pacotes e diagnóstico claro quando faltar repositório ou ferramenta opcional. *(concluído em `main`)*
- [x] Permitir escolher o(s) compositor(es) suportados na instalação (Hyprland e, conforme suportados, Niri, MangoWC e labwc), gravando blocos gerenciados com backup (`hyprland.lua`, `hyprland.conf`, `config.kdl`, `config.conf`, `rc.xml`/`autostart`, etc.) sem sobrescrever atalhos existentes sem confirmação. *(concluído em `main`)*
- [x] Guiar a configuração inicial no fluxo de instalação e no `doctor`: layout de teclado (ex.: ABNT2), apps padrões e ativação opcional de serviços de sessão (polkit, KWallet/Secret Service), com `update`, `rollback` e `uninstall` previsíveis. *(concluído em `main`)*
- [x] Validar o instalador (TUI, `--plan`, `--yes`, `--local`, `--nix`) em matriz automatizada de distribuições e versões do Python. *(concluído em `main`)*

### 3. Descontinuação e remoção do Jay

O Jay ainda não oferece a maturidade necessária para o nível de uso diário e experiência integrada que a Ananta busca. Em vez de manter dois caminhos, o suporte será removido em etapas seguras:

- [x] **Congelar e marcar como legado:** interromper novos recursos para o Jay, sinalizar o modo de prévia/sessão Jay como descontinuado na documentação e retirar `--with-jay` do fluxo recomendado do instalador. *(concluído em `main`)*
- [x] **Desacoplar código e caminhos compartilhados:** tornar o editor nativo de compositor agnóstico (`CompositorSettings.qml`/`SettingsCompositor.qml` e `SessionContext`) e migrar estado/cache compartilhados (`~/.local/state/ananta/editor` e `~/.cache/ananta/preview`) para caminhos próprios da Ananta sem quebrar usuários do Hyprland. *(concluído em `main`)*
- [x] **Remover backend, sessão e testes exclusivos do Jay:** retirar `sessao/ananta-jay`, `laboratorio/adapters/jay/`, `jay.json`, `jay_config.py`, `bindings.py`, os modos Jay em `session.py`, campos de exportação exclusivos do Jay em perfis, o grupo de pacotes `jay` e os testes exclusivos (`validar_jay.py`, `atalhos_jay.py`, etc.). *(concluído em `main`)*

### 4. Detalhes dos temas

- [x] Levar a disposição e os controles de cada tema ao lançador, aos ajustes rápidos e às notificações. *(concluído em `main`)*
- [x] Revisar espaçamento, contraste e encaixe dos textos nos modos claro e escuro de Material, KDE Plasma, Windows, macOS e Ubuntu, além do tema oficial Windows 8.1 Revamped (Metro + Fluent). *(concluído em `main`)*

### 5. Animações

- [x] Abrir cada painel a partir do botão que o acionou e permitir que a animação mude de direção sem saltos. *(concluído em `main`)*
- [x] Animar abertura e fechamento das janelas, diálogos e apps internos da shell (Ajustes, Studio, Notas, Bloco de notas e popups) e as transições entre abas e páginas. *(concluído em `main`)*
- [x] Animar as mudanças nas notificações e na dock (incluindo feedback de abertura de apps e indicador de janela ativa), respeitando a opção de reduzir movimentos. *(concluído em `main`)*
- [x] **Perfil de movimento unificado entre compositores (sem alterar o código dos compositores):** presets Ananta, Ágil, Suave e Movimento reduzido nos editores e nas configurações nativas. *(concluído em `main`)*
  - [x] **Hyprland:** presets de curvas e molas para abrir, fechar e mover aplicativos, áreas de trabalho e camadas (`windowsIn`, `windowsOut`, `windowsMove`, `workspaces`, `layers`) alinhados ao `Motion.js`. *(concluído em `main`)*
  - [x] **Niri, MangoWC e labwc:** Niri e MangoWC usam configurações nativas; labwc usa as transições da shell via `layer-shell`, sem campo fictício de animação nativa. *(concluído em `main`)*

### 5B. Novos compositores (Niri, MangoWC e labwc)

- [x] Instalar dependências, configurar atalhos e iniciar a Ananta pelo `config.kdl` do Niri, `~/.config/mango/config.conf` ou `config.toml` do MangoWC e `rc.xml` e `autostart` do labwc.
- [x] Listar e focar janelas via `wlr-foreign-toplevel` e trocar áreas de trabalho pelo IPC do Niri, pelas tags do MangoWC e por `ext-workspace-v1` no labwc. O protocolo de janelas não informa a área de cada janela.
- [ ] Validar bloqueio, portais e múltiplos monitores em logins físicos. As animações usam ajustes nativos quando disponíveis e transições da shell no labwc. No Niri, a captura e a gravação via grim e wf-recorder ficam desativadas.

### 5C. Editores dos compositores

- [x] Exibir a aba da sessão ativa nos cinco estilos de configurações, mantendo o editor do Hyprland.
- [x] Editar colunas, layout, animações, monitores e atalhos no Niri; tags, layouts, regras, efeitos e atalhos no MangoWC; decoração, foco, áreas de trabalho, menus e atalhos no labwc.

### 6. Desempenho e estabilidade

- [x] Criar contrato de métricas, executor isolado por compositor e recuperação limitada da shell com backoff. *(base inicial concluída em `main`)*
- [x] Repetir as mesmas medições em Hyprland, Niri, MangoWC e labwc no prefixo privado de fase 6. A rodada longa de 600 segundos está em `/tmp/opencode/phase6-performance.json`; o ensaio comparável de curta duração está em `/tmp/opencode/phase6-trial.json`. MangoWC exige a biblioteca wlroots compatível usada no ensaio.

- [x] Medir o uso de CPU em repouso, o consumo de memória em sessões longas e o tempo de abertura do lançador e dos ajustes. A medição inclui a árvore de processos e marca amostras inválidas como indisponíveis.
- [x] Liberar o decodificador do papel de parede quando o Iniciar Metro cobre a tela e recuperar serviços com falha sem reiniciar a área de trabalho.
- [x] Expor `status --json` com estados da shell, do monitor de métricas, tentativas e próximos horários de recuperação.
- [ ] Confirmar bloqueio, portais, múltiplos monitores e controle físico de brilho em logins reais.

### 7. Edição visual

- [x] O editor de widgets existente agora mantém histórico local de desfazer/refazer durante o rascunho, com atalhos `Ctrl+Z`, `Ctrl+Shift+Z` e `Ctrl+Y`. *(fundação inicial concluída em `main`)*
- [x] Personalizar barra e dock permite reordenar, remover e adicionar itens em um rascunho antes de concluir. *(fundação inicial concluída em `main`)*
- [x] Reordenar itens da barra e do dock também pode ser feito arrastando a alça do item, com aplicação ao concluir. *(concluído em `main`)*
- [x] Entrar no modo de edição pelo menu de contexto da área de trabalho. Arrastar e redimensionar widgets com encaixe e guias de alinhamento.
- [x] Adicionar, remover e reorganizar itens da barra e da dock diretamente na área de trabalho.
- [x] Ver as mudanças de aparência em tempo real, com opções para desfazer, refazer, aplicar e cancelar.
- [x] Recriar os cinco estilos originais pelo editor e compartilhar presets completos com suas imagens via exportação de perfis.

### 8. Tema próprio da Ananta e Windows 8.1 Revamped

- [x] Usar o editor visual para criar um tema com layout, controles, animações e papéis de parede próprios da Ananta. *(concluído em `main`)*
- [x] Completar o tema oficial **Windows 8.1 Revamped (Metro + Fluent)** — lançador em grade de *Live Tiles* compactos, acabamento Metro na barra, nos controles rápidos e nas notificações, papel de parede próprio e presença na tela de boas-vindas (releitura para Hyprland/Quickshell, não clone do Explorer/Win32). *(concluído em `main`)*

### 9. Versão estável

- [ ] Maturar Hyprland, Niri, MangoWC e labwc para uso diário estável: paridade de recursos, sessão, recuperação e atualização. É pré-requisito para a 1.0 stable.
- [ ] Melhorar a responsividade das keybinds: resposta imediata, sem atraso perceptível, perda ou disparo duplicado em Super, toques, combinações e atalhos personalizados.
- [ ] Amadurecer a Shell como um todo: barra, lançador e animações de abertura consistentes, responsivas e acessíveis nos estilos suportados.
- [ ] Reformular o instalador com fluxo guiado e recuperação segura. É pré-requisito para a 1.0 stable.
- [ ] **Fechamento da 1.0 — núcleo Rust de integração com compositores:** portar identidade da sessão, observação, comandos e aplicação segura de configuração para Rust nos quatro compositores, preservando QML, instalador e testes e mantendo o Python atual como referência de paridade. Plano em `docs/superpowers/plans/2026-12-22-rust-compositor-core.md`.
- [ ] Definir e implementar o diferencial da 1.0 stable após concluir as pesquisas em andamento; o fechamento da stable permanece fora deste ciclo.
- [ ] Oferecer canais de atualização estável, beta e nightly com notas de lançamento no atualizador. *(implementação no atualizador; ShellUpdateProbe.qml verificado em ambiente offscreen; falta publicar as branches remotas beta/nightly e o RELEASE_NOTES.md)*
- [x] Oferecer recuperação guiada e modo seguro para restaurar uma configuração funcional. *(implementação concluída e verificada em ambiente offscreen com RecoveryProbe.qml)*
- [x] Automatizar testes de regressão em CI (GitHub Actions rodando `contrato --puro`, checagens de script e validação do instalador). *(concluído em `main`)*
- [x] Ampliar o convidado isolado para cobrir `Windows 8.1 Revamped`, atalhos personalizados e apps padrões, e verificar atualizações e estabilidade em Hyprland, Niri, MangoWC e labwc. *(implementado no fixture isolado; rodada nativa opt-in)*

## Créditos e licença

Criada por [Mafu](https://github.com/mafuzyk). Partes do sistema de animações e oito esquemas de cores vêm do [end4-pC](https://github.com/pctrade/end4-pC). [Serpantinum](https://github.com/ilyamiro/serpantinum) e [Caelestia](https://github.com/caelestia-dots/caelestia) inspiraram a tela de boas-vindas e o instalador de terminal, respectivamente.

O código e a arte originais seguem a licença [GPL-3.0-or-later](LICENSE). Consulte os [créditos de terceiros](TERCEIROS.md) para ver as fontes, os ícones, as bibliotecas e os protocolos incluídos.
