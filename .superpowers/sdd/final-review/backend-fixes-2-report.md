# Relatório — reparo portátil parcial

- Branch: `feat/close-roadmap`
- Commit de implementação: `09c8b2fb73bf4bbfb807af2ffb6308a0e6b92af1` — `fix(recovery): record partial portable repairs`
- Skills aplicadas: `using-superpowers`, TDD, `ponytail` e `verification-before-completion`

## Alterações

- `laboratorio/user_install.py`: registra/atualiza um único item `repair` após cada compositor portátil configurado. Se um compositor posterior falhar, os resultados já aplicados continuam disponíveis para o relatório `after`.
- `laboratorio/tests/test_user_install.py`: cobre falha no segundo de dois compositores (primeiro preservado em `applied`, erro de passo e `after` presente) e o caminho feliz com ambos.
- Stage/commit limitados aos dois arquivos acima; alterações alheias de UI/fixtures permaneceram fora do stage.

## Verificação

- RED: o novo teste de falha no segundo compositor falhou antes da implementação, mostrando `applied=[]` em vez do resultado parcial esperado.
- Comando final, em HOME/XDG/TMP descartáveis e ambiente limpo, executado de `laboratorio/`:
  `env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp/opencode/ananta-recovery-tdd.a36Db5/home XDG_CONFIG_HOME=/tmp/opencode/ananta-recovery-tdd.a36Db5/config XDG_DATA_HOME=/tmp/opencode/ananta-recovery-tdd.a36Db5/data XDG_STATE_HOME=/tmp/opencode/ananta-recovery-tdd.a36Db5/state TMPDIR=/tmp/opencode/ananta-recovery-tdd.a36Db5/tmp LANG=pt_BR.UTF-8 PYTHONPATH=tests python3 -B -m unittest test_user_install test_recovery`
- Saída final: `Ran 83 tests ... OK` (exit code 0). A suíte imprime também mensagens esperadas dos testes de CLI.
- `git diff --check` dos arquivos de implementação/teste e `git diff --cached --check`: OK, sem saída.

## Decisões e concerns

- Em falha, o resultado parcial usa o formato composto existente, por exemplo `{"portable": {"niri": [...]}}`. No caminho feliz com apenas reparos portáteis, mantém-se o retorno público existente (`{"niri": [...], "mangowc": [...]}`), sem wrapper adicional.
- Os itens opcionais de ajuda do CLI e formatação textual de erro foram deixados fora; não eram necessários para o finding e não foram alterados/testados.
- Não foi executada a descoberta completa, conforme solicitado. Nenhum push, merge ou alteração em `shell_update.py` foi feito.
