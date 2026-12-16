# Ananta Shell

A Ananta é uma shell em Quickshell para Hyprland e Jay, na versão `0.1.0-beta.1`. O caminho principal é o Hyprland, com instalação por terminal e sessão diária. O Jay fica em um caminho separado, para prévia em janela e sessão dedicada.

## Requisitos

A Ananta precisa de Python 3.11 ou mais recente, Quickshell com os módulos Qt usados pela interface e, no caminho principal, Hyprland. O Jay é necessário para a prévia e para a sessão dedicada. O diagnóstico lista o que falta e separa os requisitos essenciais dos recursos opcionais.

```sh
./ananta-hyprland diagnostico
./ananta-hyprland diagnostico --json
```

A validação usou Quickshell 0.3.2, Jay 1.15.0 e Python 3.11 ou posterior. A janela de prévia do Jay precisa de uma sessão Wayland e de `dbus-run-session`.

### Dependências por recurso

| Recurso | Componentes usados |
| --- | --- |
| Ajudantes nativos | Compilador C, pkg-config, wayland-scanner e wayland-client. |
| Cores dinâmicas | Matugen. |
| Captura de tela | grim, wl-copy e Cairo. JPEG e WebP exigem ImageMagick. |
| Histórico com imagens | wl-copy, ffmpeg com libwebp e ffprobe. |
| Papel de parede em vídeo | Qt Multimedia, ffprobe e FFmpeg com libx264 e AAC. VA-API é opcional. |
| Brilho | ddcutil para DDC/CI e sysfs ou brightnessctl no painel interno. |
| Miniaturas de janela | libpng e os protocolos de captura por janela do Wayland. |
| Exportar ícone em SVG | FFmpeg com librsvg. |

## Hyprland

### Instalação

Na pasta do projeto, execute `./instalar`. O instalador interativo roda no terminal, mostra o plano, pede confirmação e deixa a transação de pacotes com o gerenciador da distribuição. O script [instalar](instalar) chama [ananta-hyprland](ananta-hyprland) por baixo. Python 3.11 ou mais recente é obrigatório.

| Comando | O que faz |
| --- | --- |
| `./instalar` | Abre o instalador interativo no terminal. |
| `./instalar --plano` | Mostra as mudanças e os pacotes sem instalar nada. |
| `./instalar --nix` | Imprime o módulo de pacotes para NixOS. |
| `./instalar --local` | Copia só a Ananta e os atalhos, sem instalar pacotes do sistema. |
| `./instalar --sim` | Pula a interface do instalador e mantém a confirmação do gerenciador de pacotes. |

O instalador também aceita `--minimo`, `--com-jay`, `--sem-cor`, `--json` e `--origem PASTA`. Em NixOS, gere e aplique o módulo com `./instalar --nix` antes de continuar.

### Comandos

Todos os comandos ficam em [ananta-hyprland](ananta-hyprland), na raiz da pasta.

| Comando | O que faz |
| --- | --- |
| `./ananta-hyprland diagnostico [--json]` | Confere os programas disponíveis sem abrir a sessão. |
| `./ananta-hyprland servir [--brilho]` | Inicia a interface em um Hyprland sem outra shell. |
| `./ananta-hyprland verificar` | Confere se a sessão end4-pC aceita a troca. |
| `./ananta-hyprland testar [--brilho]` | Troca temporariamente o end4-pC pela Ananta. |
| `./ananta-hyprland estado` | Consulta o estado da troca ou da sessão independente. |
| `./ananta-hyprland voltar` | Encerra a troca atual ou a sessão independente. |
| `./ananta-hyprland fixar` | Configura o início automático da Ananta. |
| `./ananta-hyprland desfazer` | Remove o início automático configurado. |
| `./ananta-hyprland atualizar [--origem PASTA]` | Aplica a versão desta pasta, ou da pasta indicada, na próxima abertura. |
| `./ananta-hyprland reverter` | Volta para a versão instalada anteriormente. |
| `./ananta-hyprland remover` | Remove a instalação local e mantém o perfil. |
| `./ananta-hyprland versao` | Mostra a versão e o identificador dos arquivos. |
| `./ananta-hyprland personalizar` | Abre o editor de preferências persistentes. |
| `./ananta-hyprland previa` | Abre uma janela descartável com Jay. |

## Hyprland sozinho ou com end4-pC

### Hyprland sozinho

Sem outra shell configurada, `./ananta-hyprland servir [--brilho]` inicia a Ananta diretamente no Hyprland. O comando funciona em Hyprland padrão ou com configuração Lua, sem exigir end4-pC. Com a sessão independente ativa, `fixar` configura o início automático no próximo login e `desfazer` remove essa configuração. `voltar` encerra a sessão independente.

O brilho, o gamma e a luz noturna só são carregados com `--brilho`, e dependem do monitor e do auxiliar nativo. Em sessões com `QT_QPA_PLATFORMTHEME=kde` e aplicativos KDE 6, defina `KDE_SESSION_VERSION=6` no ambiente da sessão e do D-Bus para evitar texto escuro sobre fundo escuro no Dolphin.

### Com end4-pC

Se a sessão atual usa end4-pC, `./ananta-hyprland verificar` confere Hyprland, end4, bloqueador, bandeja e notificações sem alterar nada. `./ananta-hyprland testar [--brilho]` substitui a interface do end4-pC pela Ananta dentro do mesmo Hyprland, com aplicativos e compositor abertos. `./ananta-hyprland voltar` devolve o end4-pC.

O teste temporário encerra a interface do end4-pC. Salve antes qualquer dado guardado só nela, inclusive históricos temporários. Depois de conferir o teste, `./ananta-hyprland fixar` define a Ananta para o próximo login. `desfazer` devolve o próximo login ao end4-pC.

## Prévia com Jay

O Jay é um compositor separado e continua disponível como caminho de prévia. `./ananta-hyprland previa` abre uma janela descartável e equivale a `./abrir.sh --janela`. A janela usa um Jay aninhado com perfil, tela, barramento de sessão e área de transferência próprios. Ao fechar, o perfil da prévia e as capturas salvas nele são descartados. Atalhos globais que o compositor externo interceptar podem não chegar à janela, então use os botões da barra.

| Comando | O que faz |
| --- | --- |
| `./abrir.sh` | Abre o editor de preferências persistentes. |
| `./abrir.sh --janela` | Abre a prévia em janela com Jay aninhado. |
| `./abrir.sh --janela --miniaturas` | Ativa miniaturas experimentais na Visão geral e no Alt+Tab da prévia. |
| `./abrir.sh --sessao` | Inicia o Jay dedicado em um TTY, usando o perfil da Ananta. |
| `./abrir.sh --diagnostico` | Confere as ferramentas e o ambiente sem iniciar a sessão nem alterar o perfil. |

O Jay é procurado em `MAFU_JAY`, nas raízes confiáveis do sistema e no `PATH`.

## Uso diário

Os Ajustes concentram a personalização. O editor Material reúne estilos, cores dinâmicas do Matugen com nove esquemas em modo claro e escuro, animações, posição da barra, widgets e perfis. Perfis exportam e importam a aparência do desktop, e notas, tarefas, favoritos do lançador e opções de miniaturas ficam de fora.

No Dashboard, Exportar prévia gera uma página local com o papel de parede e as nove paletas do Matugen. A exportação usa Python e o Matugen instalado, sem exigir Node.js.

O editor e a sessão dedicada guardam o perfil em `$XDG_STATE_HOME/jay-preview`, com `~/.local/state/jay-preview` como padrão. A prévia exportada fica em `$XDG_CACHE_HOME/jay-preview/dashboard.html`, com `~/.cache/jay-preview/dashboard.html` como padrão. O histórico de vídeos preparados para papel de parede fica em `~/.cache/ananta/wallpapers`.

A shell reúne lançador, Visão geral, barra, dock, bandeja, tela de bloqueio, menu de energia, captura de tela congelada com anotações, histórico da área de transferência, papel de parede em vídeo e exportação de temas para aplicativos KDE. Em Ajustes, todos os campos podem ser pesquisados por nome.

## Validação

Os testes automatizados usam dados sintéticos, e as sessões isoladas de Hyprland, Jay e máquina virtual Arch não substituem a verificação no seu hardware, como login pelo gerenciador de sessão, PAM, suspensão real, brilho físico e vários monitores.

Para conferir a instalação local, use `./ananta-hyprland diagnostico`. Os testes unitários ficam em `laboratorio/tests` e podem ser executados com os comandos abaixo.

```sh
python3 -B -m unittest discover -s laboratorio/tests
node --test laboratorio/tests/*.mjs
```

## Licença e créditos

O código próprio e a arte original da Ananta são de Mafu e distribuídos sob a GNU GPL versão 3 ou posterior (`GPL-3.0-or-later`). O texto da licença está em [LICENSE](LICENSE). Componentes de terceiros mantêm as licenças e os créditos originais, listados em [TERCEIROS.md](TERCEIROS.md).

Quickshell, Qt, Hyprland, Jay e as ferramentas de mídia são programas separados e não acompanham a distribuição.
