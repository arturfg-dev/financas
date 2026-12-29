# Auditoria de experiência de uso

## Método

Revisão especializada do build de produção no Firefox, com banco temporário e dados sintéticos (receita, despesa com e sem categoria, dois métodos de pagamento e compra no cartão). Foram percorridos cadastro e busca de lançamentos, edição, relatórios mensais e anuais, análises por categoria e método, recorrências e planejamento. Testes de celular usam viewport de 360 × 720 px e testes desktop usam área útil de 1100 × 774 px. As posições abaixo são coordenadas verticais no documento, em pixels, para o mesmo conjunto de dados.

Prioridade P0 identifica uma tarefa bloqueada com risco grave. P1 identifica fricção relevante em uma tarefa essencial. P2 identifica aprimoramento que pode esperar. Nenhum P0 foi identificado nos fluxos exercitados. A revisão é especializada, sem estudo cronometrado com participantes.

## Problemas priorizados

| Prioridade | Tela e evidência inicial | Impacto | Correção e situação |
| --- | --- | --- | --- |
| P1 | Transações. Formulário inicial com 1.072 px de altura no desktop, conta única sem seleção e botão de salvar a 1.230 px do topo. Na largura de 360 px, o botão estava a 1.463 px. | Várias ações e rolagem para cada despesa comum, inclusive quando só existe uma conta válida. | Atalho global Lançar, histórico por padrão, formulário compacto sob demanda, seleção da única conta ativa, foco no valor e continuação com conta e método já escolhidos. **Corrigido.** |
| P1 | Categoria no formulário de despesa. O seletor aceitava categorias cadastradas ou Sem categoria, mas uma categoria inexistente exigia ir a Configurações. | Interrupção do lançamento e risco de perder o contexto. | Criar e selecionar categoria no próprio formulário, mantendo descrição, valor e demais campos. **Corrigido.** |
| P1 | Busca. O campo começava a 1.467 px no desktop e a 1.708 px no celular. Buscar o livro sintético no crédito retornou estado vazio. | Dificuldade de reencontrar e revisar uma compra. | Busca e histórico visíveis inicialmente, resultados de compras no cartão separados dos lançamentos comuns, abertura e foco na fatura correspondente, filtro ativo indicado, limpeza visível e método/categoria na linha. **Corrigido.** |
| P1 | Visão geral mensal e anual. Sete indicadores de competência e seis de caixa precediam as análises. Na tela anual, a evolução começava a 1.485 px. Na mensal móvel, as categorias começavam a 2.812 px. | Resultado principal competia com valores auxiliares. Entender tendência e destino do dinheiro exigia rolagem extensa. | Quatro indicadores principais, com definições de competência e caixa, e demais indicadores em expansão. Comparação atual/anterior em tabela, evolução anual antecipada, atalhos para categoria/método/compromissos e navegação móvel mais compacta. **Corrigido.** |
| P1 | Recorrências. Marcação de assinatura a 1.167 px; o formulário genérico ocupava 956 px no desktop. | A ação de cadastrar uma assinatura era pouco evidente. | Ação Nova assinatura pré-seleciona despesa e assinatura, foca descrição e preserva dados compatíveis já digitados. Formulário em duas colunas no desktop. **Corrigido.** |
| P1 | Planejamento. Após Simular compra, o foco permanecia no botão e a tabela aparecia abaixo da área visível. Salvar cenário estava a 2.191 px. | O usuário precisava encontrar a resposta e percorrer detalhes para agir. | Foco no título do resultado, com rolagem para a comparação, e ações de salvar/efetivar logo após tabela e calendário. **Corrigido.** |
| P2 | Seletor de categoria com lista nativa de opções, inclusive quando há muitas categorias. | Localização de categorias pouco usadas pode ficar lenta à medida que a lista cresce. | Seletor pesquisável acessível, preservando Sem categoria; pendente. |
| P2 | Campos de data nativos. No Firefox com locale do navegador em inglês, os controles exibiram 12/23/2026 embora o texto de datas do relatório estivesse em formato brasileiro. | Inconsistência de apresentação entre ambientes. | Revisar entradas de data com apoio textual localizado e compatibilidade por teclado; pendente. |

## Evidências de melhoria

| Medida | Antes | Depois |
| --- | ---: | ---: |
| Posição de Salvar despesa no desktop | 1.230 px | 874 px |
| Posição de Salvar despesa no móvel | 1.463 px | 1.019 px |
| Posição da busca padrão no desktop | 1.467 px | 410 px |
| Posição da busca padrão no móvel | 1.708 px | 574 px |
| Início de categorias no móvel | 2.812 px | 1.061 px |
| Início do método de pagamento no móvel | 3.511 px | 1.760 px |
| Início de evolução anual no desktop | 1.485 px | 818 px |
| Altura do formulário de recorrência no desktop | 956 px | 482 px |
| Posição do nome do cenário após simular | 2.191 px | 1.599 px |

O formulário de despesa ainda pode exigir rolagem em telas baixas. O foco inicial no valor e a conta única preselecionada reduzem a interação exigida. Avaliar tempo de lançamento com pessoas usuárias seria o próximo passo de pesquisa.

A edição de transações comuns manteve o foco na descrição e os filtros são preservados. Compras no cartão são localizadas pela descrição e abertas na fatura, que conserva as operações permitidas para parcelas. O detalhamento do painel continua acessível por teclado. A projeção mantém a confirmação explícita antes de registrar uma compra. Os cálculos financeiros e contratos de backend foram conservados durante a revisão.

## Regressão

Os casos E2E em `e2e/test_browser.py` exercitam lançamento e edição, conta única, criação de categoria, preservação de campos, busca de compras de cartão, hierarquia dos indicadores, relatórios anual e mensal, assinatura, foco no resultado da simulação, conversão confirmada, downloads e telas a 360 px.


Validação final: backend `uv run --offline --no-sync pytest` (26 testes), Ruff e mypy. Frontend `npm run lint`, `npm run format`, `npm run typecheck`, `npm test` (4 testes) e `npm run build`. E2E `uv run --offline --no-sync pytest ../e2e -q` (6 testes em Firefox). Todas essas verificações passaram.
