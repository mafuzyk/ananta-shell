"""Terminal messages only. Package IDs, config keys and commands stay unchanged."""
from __future__ import annotations

import os
import re

# Set at CLI entry, before argparse handles --help. A running TUI can change it.
language = "pt"


def normalize(value):
    return re.split(r"[-_.@:]", value.lower(), maxsplit=1)[0]


def detect(env=None):
    env = os.environ if env is None else env
    for key in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
        if env.get(key):
            return "pt" if normalize(env[key]) == "pt" else "en"
    return "en"


def tr(source):
    return EN.get(source, source) if language == "en" else source


def parser_message(message):
    """Localize argparse's diagnostics without translating user values or option names."""
    if language != "pt":
        return message
    if message.startswith("unrecognized arguments: "):
        return "Argumentos não reconhecidos: " + message.removeprefix("unrecognized arguments: ")
    if not message.startswith("argument "):
        return message
    option, _, detail = message.removeprefix("argument ").partition(": ")
    if detail == "expected one argument":
        return f"A opção {option} exige um valor."
    if detail.startswith("not allowed with argument "):
        other = detail.removeprefix("not allowed with argument ")
        return f"A opção {option} não pode ser usada com {other}."
    if detail.startswith("ignored explicit argument "):
        return f"A opção {option} não aceita valor."
    if detail.startswith("invalid choice: "):
        return "Use install ou update."
    return f"{option}: {detail}"


EN = {
    "habilita brilho e gama no Hyprland com --local --repair": "enable brightness and gamma on Hyprland with --local --repair",
    "--brightness exige --local --repair --compositor hyprland": "--brightness requires --local --repair --compositor hyprland",
    "escolhe o compositor (C para abrir a lista no instalador)": "choose the compositor (C to open the list in the installer)",
    "Escolha o compositor": "Choose a compositor",
    "C  Trocar": "C  Change",
    "Em qual sessão você quer usar a Ananta?": "Which session should run Ananta?",
    "(automático)": "(automatic)",
    "O plano inclui pacotes, atalhos e início automático para a sessão escolhida.": "The plan includes packages, shortcuts and autostart for the selected session.",
    "↑↓  Mover   Enter  Avançar   Esc  Sair": "↑↓  Move   Enter  Continue   Esc  Exit",
    "Comando: ~/.local/bin/ananta-{name}": "Command: ~/.local/bin/ananta-{name}",
    "Configura atalhos e início automático em {name} sem reiniciar a sessão.": "Configure shortcuts and autostart for {name} without restarting the session.",
    "O início automático não será alterado.": "Autostart will be left unchanged.",
    "Configurando a sessão {name}": "Configuring the {name} session",
    "Na sessão {name}, use ~/.local/bin/ananta-{name} start ou doctor.": "In the {name} session, use ~/.local/bin/ananta-{name} start or doctor.",
    "Instalar": "Install",
    "Atualizar": "Update",
    "Recursos": "Features",
    "Revisão": "Review",
    "Escolha os recursos": "Choose features",
    "{n} de {total}": "{n} of {total}",
    "{n} de {total} pacotes detectados": "{n} of {total} packages found",
    "Módulo do NixOS": "NixOS module",
    "Dependências manuais": "Manual setup",
    "ver aviso": "see note",
    "pronto": "ready",
    "base": "core",
    "Ananta e Hyprland": "Ananta and Hyprland",
    "Quickshell, Qt, portais XDG, bloqueio e serviços da sessão.": "Quickshell, Qt, XDG portals, screen lock and session services.",
    "Música e vídeo": "Music and video",
    "Som, visualizador e papéis de parede animados.": "Audio, music visualizer and video wallpapers.",
    "Captura e gravação": "Screen capture",
    "Recorte congelado, anotações e gravação de tela.": "Freeze the screen, annotate a screenshot or record a video.",
    "Telas e histórico": "Displays and history",
    "Brilho, luz noturna e histórico da área de transferência.": "Brightness, night light and clipboard history.",
    "Integrações": "Integrations",
    "Cores do fundo, carteira, Polkit, QR, rede, bateria e Bluetooth.":
        "Wallpaper colors, wallet, Polkit, QR, network, battery and Bluetooth.",
    "1 pacote para baixar": "1 package to download",
    "{n} pacotes para baixar": "{n} packages to download",
    "NixOS usa um módulo de configuração": "NixOS uses a configuration module",
    "Instalação manual das dependências": "Install dependencies manually",
    "Fora do catálogo": "Missing from catalog",
    "Indisponível": "Unavailable",
    "Pacotes selecionados já disponíveis": "All selected packages are available",
    "↑↓  Mover    Espaço  Alternar    Enter  Revisar    Esc  Sair":
        "↑↓  Move    Space  Toggle    Enter  Review    Esc  Exit",
    "↑↓ Mover   Espaço Marcar   Enter →   Esc": "↑↓ Move  Space Toggle  Enter Review  Esc",
    "Recursos selecionados": "Selected features",
    "Instalar nesta conta": "Install for this account",
    "Atualizar nesta conta": "Update for this account",
    "Comando em ~/.local/bin/ananta-hyprland e dois atalhos no menu de aplicativos.":
        "Command at ~/.local/bin/ananta-hyprland and two application menu shortcuts.",
    "Configura o início automático no Hyprland (use --no-autostart para pular); a sessão atual não muda.":
        "Configures Hyprland autostart (use --no-autostart to skip); your current session is unchanged.",
    "Fora do catálogo local": "Missing from the local package catalog",
    "Disponibilize os pacotes indicados e tente de novo. Nenhum pacote será instalado.":
        "Make the listed packages available and try again. No packages will be installed.",
    "O gerenciador vai pedir confirmação": "Your package manager will ask for confirmation",
    "Use ./install --nix para gerar o módulo. Aplique-o antes de continuar.":
        "Run ./install --nix to generate the module. Apply it before continuing.",
    "Nenhum pacote para baixar.": "No packages to download.",
    "Sem gerenciador compatível. Confira as dependências com ./ananta-hyprland doctor.":
        "No supported package manager found. Check dependencies with ./ananta-hyprland doctor.",
    "Amplie para 42 × 13.": "Resize to at least 42 × 13.",
    "Esc para sair.": "Press Esc to exit.",
    "Rolar": "Scroll",
    "←  Voltar    Esc  Sair": "←  Back    Esc  Exit",
    "↓  Ver todo o plano    ←  Voltar    Esc": "↓  Read full plan    ←  Back    Esc",
    "Dependências do sistema": "System packages",
    "No NixOS, gere e aplique o módulo com ./install --nix antes de continuar.":
        "On NixOS, generate the module with ./install --nix and apply it first.",
    "Conferindo a instalação": "Checking dependencies",
    "Preparando os atalhos e a versão local": "Creating shortcuts and installing Ananta",
    "Configurando a sessão Hyprland": "Configuring Hyprland session",
    "Entre na sessão Hyprland para usar a Ananta, ou rode ~/.local/bin/ananta-hyprland start agora.":
        "Log in to the Hyprland session to use Ananta, or run ~/.local/bin/ananta-hyprland start now.",
    "Recursos selecionados ainda sem ferramenta detectada": "Tools still missing for the selected features",
    "Recursos sem pacote disponível nesta distribuição": "Packages unavailable on this distribution",
    "Para iniciar a Ananta no Hyprland, execute ~/.local/bin/ananta-hyprland start":
        "To start Ananta on Hyprland, run ~/.local/bin/ananta-hyprland start",
    "Para começar no Hyprland sem outra shell, execute ~/.local/bin/ananta-hyprland start":
        "To start Ananta on Hyprland with no other shell running, run ~/.local/bin/ananta-hyprland start",
    "Se você já usa end4-pC, comece por ~/.local/bin/ananta-hyprland check":
        "If you use end4-pC, start with ~/.local/bin/ananta-hyprland check",
    "Instalação cancelada. Nenhuma alteração.": "Installation canceled. No changes made.",
    "Instalação interrompida.": "Installation interrupted.",
    "Abra o instalador na sua conta, sem sudo.": "Run the installer as your own user without sudo.",
    "Abra ./install em um terminal ou use --plan para ver os pacotes.":
        "Run ./install in a terminal or use --plan to see the packages.",
    "Faltam no catálogo local {packages}.": "Missing from the local package catalog: {packages}.",
    "Para instalar os pacotes, disponibilize sudo e {manager}.":
        "You need sudo and {manager} to install packages.",
    "O gerenciador saiu com código {code}. Confira a mensagem acima.":
        "The package manager exited with code {code}. Check the message above.",
    "Ainda falta {tools}. Consulte o diagnóstico.":
        "Still missing: {tools}. Run ./ananta-hyprland doctor for details.",

    # Errors shared with the release manager. Translate at the CLI boundary.
    "A pasta de instalação precisa ser direta.": "The installation directory cannot be a symbolic link.",
    "Vínculo de outra conta em {path}.": "The link at {path} belongs to another account.",
    "Arquivo ausente.": "File not found.",
    "Arquivo indireto ou inseguro em {path}.": "The file at {path} is a link or has unsafe permissions.",
    "O arquivo mudou durante a instalação. Confira {path}.": "The file changed during installation. Check {path}.",
    "Conteúdo inesperado em {path}. O arquivo foi preservado.": "Unexpected contents at {path}. The file was kept.",
    "O caminho do diretório pessoal não é compatível com atalhos de desktop.":
        "The home directory path contains characters that desktop shortcuts cannot use.",
    "O registro da instalação não confere. Nenhum arquivo foi removido.":
        "The installation record is invalid. No files were removed.",
    "Use o mesmo XDG_DATA_HOME da instalação original.": "Use the same XDG_DATA_HOME as the original installation.",
    "Remova primeiro o início automático com ananta-hyprland disable.":
        "Disable autostart first with ananta-hyprland disable.",
    "Encerre a Ananta com ananta-hyprland stop antes de remover.":
        "Stop Ananta with ananta-hyprland stop before uninstalling.",
    "A cópia em {folder} mudou e foi preservada.": "The copy in {folder} has changed and was kept.",
    "Há arquivos adicionais em {folder}. A pasta foi preservada.": "Extra files found in {folder}. The folder was kept.",
    "Feche o editor da Ananta antes de remover.": "Close the Ananta editor before uninstalling.",
    "Registro de atualização inválido.": "Invalid update record.",
    "O registro mudou após a interrupção. Os arquivos foram preservados.":
        "The installation record changed after the interruption. Your files were kept.",
    "Uma alteração externa em {path} impede a recuperação.": "Another program changed {path}. Recovery stopped.",
    "Use a sua conta, sem sudo.": "Use your own account without sudo.",
    "A Ananta já está desinstalada nesta conta.": "Ananta is already uninstalled for this account.",
    "Já existe uma instalação. Use update.": "Ananta is already installed. Run ananta-hyprland update.",
    "Instale a Ananta antes de usar esse comando.": "Install Ananta before using this command.",
    "Há um arquivo diferente em {path}. Ele foi preservado.": "A different file exists at {path}. It was kept.",
    "Ananta removida. O perfil, os dados e as cópias de recuperação foram mantidos.":
        "Ananta removed. Your profile, data and backups were kept.",
    "Ainda não há uma versão anterior.": "There is no previous version yet.",
    "A versão anterior mudou. A instalação foi mantida.": "The previous version changed. Your installation was kept.",
    "Ananta {version} em {launcher}. A sessão atual e o início automático continuam como estavam.":
        "Ananta {version} installed at {launcher}. Your current session and autostart settings are unchanged.",
    "Ananta {version} em {launcher}. O início automático foi atualizado e a sessão atual continua como estava.":
        "Ananta {version} at {launcher}. Autostart was updated and the current session stays as it is.",
    "Consulte ananta-hyprland help.": "Run ananta-hyprland help for help.",
    "Caminho da versão inválido.": "Invalid release directory.",
    "Metadados indiretos na versão.": "Release metadata cannot be a symbolic link.",
    "Arquivo indireto ou inesperado na versão.": "The release contains a link or an unexpected file.",
    "A versão está incompleta.": "The release is incomplete.",
    "Iniciador ausente ou não executável.": "The launcher is missing or is not executable.",
    "Item inesperado na versão.": "Unexpected item in the release.",
    "Caminho de usuário ausente, indireto ou gravável por terceiros.":
        "A user directory is missing, is a link or is writable by others.",
    "A versão mudou após a entrada. Teste a versão nova antes de fixar.":
        "The release changed since startup. Test the new version before enabling autostart.",
    "Os arquivos mudaram durante a cópia.": "Files changed during the copy.",
    "A cópia instalada não corresponde à versão testada.": "The installed files do not match the tested release.",
    "Trava inválida.": "Invalid lock file.",
    "O arquivo mudou durante a leitura.": "The file changed while it was being read.",
    "Arquivo inválido.": "Invalid file.",

    # Command-line help and validation.
    "erro": "error",
    "uso: ": "usage: ",
    "opções": "options",
    "Instala a Ananta para a sua conta.": "Install Ananta for your account.",
    "Troque o idioma com F2 sem perder a seleção.": "Press F2 to switch languages without losing your selection.",
    "Comandos: install | update (aliases: instalar | atualizar). Exemplo: ./install --plan":
        "Commands: install | update (Portuguese aliases: instalar | atualizar). Example: ./install --plan",
    "mostra esta ajuda e sai": "show this help and exit",
    "idioma do instalador (padrão: sistema)": "installer language (default: system)",
    "mostra as mudanças sem instalar": "show the plan without installing anything",
    "imprime o plano em JSON, sem instalar": "print the plan as JSON without installing anything",
    "imprime o módulo de pacotes para NixOS": "print the NixOS package module",
    "pula a TUI e mantém a confirmação do gerenciador": "skip the menu but keep package manager confirmation",
    "copia só a Ananta e os atalhos, sem instalar pacotes": "install only Ananta and its shortcuts, without system packages",
    "seleciona apenas os componentes básicos": "select only the essentials",
    "usa o tema monocromático": "use a monochrome theme",
    "PASTA": "DIR",
    "usa PASTA como origem ao instalar ou atualizar": "install or update from DIR",
    "--local não altera os pacotes do sistema": "--local cannot change system packages",
    "não configura o início automático da sessão": "do not configure session autostart",
    "--no-autostart não pode ser usada com --repair": "--no-autostart cannot be used with --repair",
    "Escolha en, pt ou auto.": "Choose en, pt or auto.",

    # Safe upgrade and repair of existing autostart setups.
    "atualiza um início automático já configurado para a nova versão":
        "update an already configured autostart setup to the new version",
    "hyprland.lua sem bloco da Ananta": "hyprland.lua without an Ananta block",
    "atalho Super ausente em hyprland.conf": "missing Super shortcut in hyprland.conf",
    "serviço apontando para versão antiga": "service pointing to an older version",
    "Início automático de versão anterior detectado ({reason}). Rode ~/.local/bin/ananta-hyprland repair (ou ./install --local --repair) para atualizar.":
        "Older autostart setup detected ({reason}). Run ~/.local/bin/ananta-hyprland repair (or ./install --local --repair) to update.",
    "A configuração de início automático mudou. Confira a sessão.":
        "The autostart setup changed. Check your session.",
    "A configuração do Hyprland mudou durante a preparação.":
        "The Hyprland configuration changed during preparation.",
    "O arquivo de portais do Hyprland mudou durante a preparação.":
        "The Hyprland portal file changed during preparation.",
    "Há um início automático legado da Ananta em execs.lua. Use ananta-hyprland disable antes de fixar o modo independente.":
        "Ananta has a legacy autostart entry in execs.lua. Run ananta-hyprland disable before switching to standalone mode.",
    "Há um início automático legado da Ananta em execs.lua. Use ananta-hyprland disable antes de reparar o modo independente.":
        "Ananta has a legacy autostart entry in execs.lua. Run ananta-hyprland disable before repairing standalone mode.",
    "Há blocos da Ananta em hyprland.lua e hyprland.conf. Remova um deles antes de continuar.":
        "Ananta blocks exist in both hyprland.lua and hyprland.conf. Remove one before continuing.",
    "Instalação conferida. O início legado em execs.lua foi preservado.":
        "Installation checked. The legacy autostart entry in execs.lua was preserved.",
    "Início automático atualizado em {target} para a versão {version}. Saia e entre novamente no Hyprland para aplicar.":
        "Autostart updated in {target} to version {version}. Log out and back into Hyprland to apply it.",
    "Instalação e perfil conferidos (versão {version}). Para ativar o início automático, execute ananta-hyprland start e depois ananta-hyprland enable.":
        "Installation and profile checked (version {version}). To enable autostart, run ananta-hyprland start and then ananta-hyprland enable.",
    "Sessão end4-pC detectada; o início automático foi preservado. Use ananta-hyprland check para testar.":
        "end4-pC session detected; autostart was preserved. Run ananta-hyprland check to test.",
    "Sessão Hyprland configurada em {target} (versão {version}). Ao entrar no Hyprland, a Ananta iniciará automaticamente.":
        "Hyprland session configured in {target} (version {version}). When you log in to Hyprland, Ananta will start automatically.",

    # Resilient distribution detection, repository hints and setup options.
    "No Fedora, ative um COPR ou repositório extra para Hyprland e Quickshell (veja ./ananta-hyprland doctor).":
        "On Fedora, enable a COPR or extra repository for Hyprland and Quickshell (see ./ananta-hyprland doctor).",
    "No Ubuntu/Debian, instale Quickshell e Matugen por PPA ou compilação local (veja ./ananta-hyprland doctor).":
        "On Ubuntu/Debian, install Quickshell and Matugen via a PPA or local build (see ./ananta-hyprland doctor).",
    "No Arch, use um auxiliar AUR (yay ou paru) ou os repositórios Chaotic-AUR/CachyOS para os pacotes ausentes.":
        "On Arch, use an AUR helper (yay or paru) or the Chaotic-AUR/CachyOS repositories for the missing packages.",
    "No NixOS, use ./install --nix para gerar o módulo de pacotes antes de continuar.":
        "On NixOS, run ./install --nix to generate the package module before continuing.",
    "Confira as dependências e o diagnóstico com ./ananta-hyprland doctor.":
        "Check dependencies and diagnostics with ./ananta-hyprland doctor.",
    "Sessão detectada": "Detected session",
    "A configuração existente será salva em backup antes de qualquer alteração.":
        "The existing configuration will be backed up before any change.",
    "{n} atalho personalizado será preservado.": "{n} custom shortcut will be preserved.",
    "{n} atalhos personalizados serão preservados.": "{n} custom shortcuts will be preserved.",
    "Teclado: {keyboard}": "Keyboard: {keyboard}",
    "Serviços opcionais da sessão serão pulados (--no-session-services).":
        "Optional session services will be skipped (--no-session-services).",
    "Próximos passos: rode ~/.local/bin/ananta-hyprland doctor; ajuste teclado/ABNT2 e aplicativos padrão em Settings; use update, rollback ou uninstall para manter a instalação.":
        "Next steps: run ~/.local/bin/ananta-hyprland doctor; set keyboard/ABNT2 and default apps in Settings; use update, rollback or uninstall to maintain your installation.",
    "O compositor {name} está planejado para a Fase 9. No momento, os compositores suportados são hyprland (ou none).":
        "The {name} compositor is planned for Phase 9. Currently supported compositors are hyprland (or none).",
    "Compositor inválido: {value}. Use auto, hyprland, none, niri, mangowc ou labwc.":
        "Invalid compositor: {value}. Use auto, hyprland, none, niri, mangowc or labwc.",
    "Teclado inválido: {value}. Exemplos: {examples}.":
        "Invalid keyboard: {value}. Examples: {examples}.",
    "escolhe o compositor (auto, hyprland ou none)":
        "choose the compositor (auto, hyprland or none)",
    "define o layout do teclado (ex.: br-abnt2, us, pt)":
        "set the keyboard layout (e.g. br-abnt2, us, pt)",
    "pula a configuração opcional dos serviços da sessão (portal, Polkit, KWallet)":
        "skip optional session services setup (portal, Polkit, KWallet)",
    "--compositor none não pode ser usado com --repair":
        "--compositor none cannot be used with --repair",
}
