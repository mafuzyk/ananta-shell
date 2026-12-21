# Iniciar Metro e atalhos — critérios de aceitação

## Contrato

- Em 800×600, 1366×768 e 1920×1080, os grupos do Iniciar devem manter o mesmo eixo de leitura horizontal. O nome de um aplicativo pode usar duas linhas sem cobrir o ícone. O nome completo deve estar disponível tanto com o mouse quanto com o teclado.
- A busca lateral e o Dashboard devem devolver a seleção e a rolagem anteriores ao pressionar Esc. A busca deve aceitar espaços entre palavras e não pode deixar blocos ativos atrás da lista.
- Em Estilos, o seletor de atalhos deve identificar a área de trabalho mesmo sem espaço para o título na mesma linha. Aplicativos ausentes devem continuar identificáveis para remoção. Cada alteração deve persistir na conta local, com limite de 32 itens.
- O reparo do Hyprland deve preservar definições pessoais e atalhos delegados pela configuração antiga. Não alterar `STANDARD_KEYBINDS`. Validar os dez números e o envio para o espaço 10 em sessão descartável.

## Validação

Usar o contrato puro, provas de painel em processo isolado e capturas em Hyprland privado nos dois modos de cor. Conferir o conjunto de atalhos ativos via consulta somente leitura. Interações simuladas e medições são permitidas apenas nas sessões temporárias. A revisão visual e a verificação final são manuais.
