# Créditos da Ananta

Mafu é o autor da Ananta Shell. O código próprio e a arte original do projeto são distribuídos sob a [GNU GPL versão 3 ou posterior](LICENSE) (`GPL-3.0-or-later`). Os componentes de terceiros mantêm as licenças e os créditos indicados abaixo.

## Componentes distribuídos

| Componente | Origem e licença |
| --- | --- |
| [Google Sans Flex](laboratorio/fontes/sans-web.woff2) | The Google Sans Flex Authors, 2015. [SIL Open Font License 1.1](laboratorio/fontes/OFL.txt). |
| [Material Symbols Rounded](laboratorio/fontes/icons.woff2) | [Google Fonts](https://github.com/google/material-design-icons). [Apache 2.0](laboratorio/fontes/Material-LICENSE). |
| [Apple](laboratorio/icons/apple.svg) e [Ubuntu](laboratorio/icons/ubuntu.svg) | Os vetores vêm do [Simple Icons](https://github.com/simple-icons/simple-icons). A cor de preenchimento foi ajustada para o seletor da barra. [CC0 1.0](laboratorio/icons/CC0.md). Os nomes e as marcas pertencem aos respectivos titulares. |
| [TOML Kit](laboratorio/vendor/tomlkit) 0.15.3 | Sébastien Eustace, 2018. [MIT](laboratorio/vendor/tomlkit-0.15.3.dist-info/licenses/LICENSE). |
| [Controle de gama](laboratorio/protocols/wlr-gamma-control-unstable-v1.xml) | Giulio Camuffo, 2015, e Simon Ser, 2018. O XML inclui o aviso e as condições de uso do protocolo. |
| [Energia das saídas de vídeo](laboratorio/protocols/wlr-output-power-management-unstable-v1.xml) | Purism SPC, 2019. O XML inclui o aviso e as condições de uso do protocolo. |

Os tempos e curvas de [Motion.js](laboratorio/Motion.js), as animações de abas e de toque e oito esquemas de [Looks.js](laboratorio/Looks.js) foram adaptados do [end4-pC](https://github.com/pctrade/end4-pC), de pctrade, baseado em [dots-hyprland](https://github.com/end-4/dots-hyprland). Consulte a [licença do end4-pC](https://github.com/pctrade/end4-pC/blob/main/LICENSE) e a [cópia da GPL v3](LICENSE).

A primeira abertura teve como referência a [Serpantinum](https://github.com/ilyamiro/serpantinum). A [Caelestia](https://github.com/caelestia-dots/caelestia) inspirou o fluxo de instalação pelo terminal.

## Arte

Mafu distribui a [marca colorida](laboratorio/icons/ananta.png), o [símbolo monocromático](laboratorio/icons/ananta-symbolic.svg) e as paisagens [Entardecer](laboratorio/paisagem/entardecer.webp), [Cerejeira](laboratorio/paisagem/cerejeira.webp), [Ananta Noite](laboratorio/paisagem/ananta-noite.webp), [Ananta Aurora](laboratorio/paisagem/ananta-aurora.webp) e [Metro Revamped](laboratorio/paisagem/metro-revamped.webp) sob a mesma licença `GPL-3.0-or-later`. A instalação inclui as duas camadas da paisagem. Só é preciso instalar Node.js e `@napi-rs/canvas` 0.1.80 para [gerá-las de novo](arte/entardecer.cjs).

## Conteúdo opcional

A [galeria](laboratorio/gallery.json) registra nomes, autores, revisões e identificadores de arquivos de [pctrade/end4-pCpresets](https://github.com/pctrade/end4-pCpresets) e [Blapples/wallpapers](https://github.com/Blapples/wallpapers). As imagens e os presets vêm desses repositórios quando solicitados.

Os [fundos de outros sistemas](laboratorio/desktop_assets.py) também são baixados separadamente. A licença da Ananta não se estende aos arquivos externos. Consulte a origem de cada imagem antes de redistribuí-la.

Quickshell, Qt, Hyprland e as ferramentas de mídia são programas separados. A distribuição de fontes da Ananta não inclui esses binários.
