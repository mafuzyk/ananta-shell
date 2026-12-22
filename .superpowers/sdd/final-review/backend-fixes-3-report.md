# Relatório — bloqueio de instalação gerenciada e diagnóstico seguro

- Branch: `feat/close-roadmap`
- Commit de implementação: `0120256fbd76f4d174dd81df97047e3b3ccdc900` — `fix(recovery): block managed installations`
- Skills aplicadas: TDD, `ponytail`, `systematic-debugging` e `verification-before-completion`; `using-superpowers` carregada, com o fluxo de subagente dispensado pela própria skill.

## Alterações

- `laboratorio/user_install.py`: espelha o gate gerenciado (`sem ananta-hyprland` + `bin/jay` + `SHA256SUMS`) no relatório, aplicação e restauração de perfil. O CLI retorna exatamente `{"ok": false, "reason": "managed"}` em JSON, ou mensagem clara em texto, com exit 1.
- `laboratorio/user_install.py`: erros no diagnóstico agora selecionam `safeMode="diagnostic"`, resumo explícito e todas as ações indisponíveis. A verificação read-only detecta também blocos simultâneos em `hyprland.lua` e `hyprland.conf`, que o inspector existente reduz a fallback.
- `ananta-hyprland`: ajuda PT/EN documenta os parâmetros de passo e os aliases `safe-mode`/`modo-seguro`.
- `laboratorio/tests/test_user_install.py`: cobre gate gerenciado e variantes CLI sem escrita, condições para não bloquear instalação não gerenciada, estados symlink/inválido, journal malformado e conflito de blocos.
- Stage de implementação limitado aos três arquivos acima. A revisão concorrente de UI/docs (`8995398`) ficou fora desse commit.

## Verificação

- RED: os testes novos falharam antes da implementação: o estado inválido retornava `reinstall`, as chamadas gerenciadas não produziam `reason=managed`/exit 1, e a ajuda não mostrava `<step>`/`<passo>`.
- GREEN, executado de `laboratorio/` com HOME/XDG descartáveis e ambiente limpo:
  `env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/tmp/opencode/ananta-shell-tests/home XDG_CONFIG_HOME=/tmp/opencode/ananta-shell-tests/config XDG_DATA_HOME=/tmp/opencode/ananta-shell-tests/data XDG_STATE_HOME=/tmp/opencode/ananta-shell-tests/state LANG=pt_BR.UTF-8 PYTHONPATH=tests python3 -B -m unittest test_user_install test_recovery`
- Saída: `Ran 87 tests ... OK` (exit code 0). Há mensagens de CLI esperadas impressas por testes.
- `git diff --check` nos arquivos próprios: exit 0, sem saída.

## Decisões e concerns

- O guard de perfil mantém a recusa pré-existente para root/ambiente convidado antes de informar que a instalação é gerenciada; não substitui o guard de ambiente pela condição de `ROOT`.
- A detecção de conflito de blocos é local e somente leitura, porque `inspect_compositor_target()` captura o conflito e devolve fallback sem propagá-lo ao relatório.
- Não foi executada descoberta completa nem teste de UI/README. Nenhum arquivo QML/README/fixture UI, `shell_update.py`, rede, push ou merge foi alterado/executado.
