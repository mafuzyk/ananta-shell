# Pesquisa de movimento: Caelestia e Noctalia

Data: 2026-12-20

Fontes fixadas (não alteradas fora do repositório):

## Caelestia (`caelestia-dots/shell`)

- Commit: `2b5eb204`
- `components/Anim.qml`: enum de tipos de animação. Durações padrão de
  `200/400/600/1000 ms`; animações espaciais de `350/500/650 ms`; efeitos
  expressivos de `150/200/300 ms`.
- `plugin/src/Caelestia/Config/tokens.hpp`: curvas `emphasized`, `standard*`,
  `expressiveFastSpatial`, `expressiveDefaultSpatial`,
  `expressiveSlowSpatial` e as três curvas `expressive*Effects`, incluindo
  `expressiveFastEffects` e `expressiveSlowEffects`:
  - `expressiveFastEffects`: `[0.31, 0.94, 0.34, 1, 1, 1]`
  - `expressiveSlowEffects`: `[0.34, 0.88, 0.34, 1, 1, 1]`

## Noctalia (`noctalia-dev/noctalia-shell`)

- Commit: `e56a9db5`
- `Commons/Style.qml`: escada de durações `75/150/300/450/750 ms`
  dividida por `animationSpeed`; duração zero quando animação está desligada
  ou em modo desempenho; transições de UI com `OutCubic`/`InCubic` pareadas.

## Decisão de adaptação

- Manter `Motion.js` como fonte única de curvas e tokens, sem criar uma flag
  própria de movimento como no Noctalia; reutilizar `prefs.motion` e
  `animationSpeed` já existentes (velocidade limitada a 50..200, duração zero
  com movimento desligado).
- Adicionar a `Motion.CURVES` as curvas ausentes do Caelestia
  (`expressiveFastEffects` e `expressiveSlowEffects`) e a `Motion.TOKENS` os
  seis tokens expressivos/standard correspondentes, preservando os valores
  exatos já existentes.
- Migrar os `Behavior`s manuais de `AppDock.qml`, `AppStrip.qml`,
  `ConnectionPicker.qml` e `ShellTip.qml` para os wrappers
  `MotionNumber`/`MotionColor`, trocando `Easing.OutCubic` ad-hoc pelas curvas
  tokenizadas (`standardDecel`, `expressiveDefaultSpatial`,
  `expressiveFastEffects`) e mantendo as durações-base atuais.
