# Diretrizes de UX e experiência do usuário

## Contrato de gestão disponível na API · AUTH-4

A interface oferece os fluxos de cadastro e redefinição com nome e e-mail confirmados, segredo restrito à memória e saneamento imediato do fragmento no histórico. Exiba o link uma vez ao emissor, com prazo, cópia explícita e orientação de entrega particular. Ao sair da tela descarte o valor. Uma nova emissão invalida o link anterior. Solicite senha recente para as mutações ou para consultar auditoria. Depois da confirmação, renove o desafio CSRF. Separe contas suspensas de convites vencidos e mantenha restauração e dados financeiros de terceiros fora da administração. Para recuperação, explique a verificação pelo canal combinado com o titular e o novo login. [Campos e respostas](AUTH.md#auth-4).

## Requisitos vigentes de autenticação e navegação

Obtenha a confirmação CSRF em memória, consulte a identidade antes de mostrar dados e descarte a confirmação anterior após autenticar ou confirmar a senha novamente. Em erro 401 de login, use uma mensagem única. Em 429, informe a espera indicada por Retry-After. A sessão atual deve ser identificada na lista. Após alterar a senha, volte ao login e informe que todas as sessões foram encerradas.

## Transição AUTH-1

O login antecede a área privada. A interface de exportação oferece o CSV do titular. Não há fluxo web para tomar posse de dados legados. A interface deve validar a sessão antes de exibir conteúdo financeiro ou onboarding, separar estados entre contas e sincronizar o encerramento de sessão entre abas. A navegação e os padrões visuais descritos abaixo serão retomados com esses controles.

## 1. Princípio

O usuário não deve precisar “administrar um sistema” para entender o próprio dinheiro. A interface deve tornar óbvio o que fazer a seguir e reduzir a quantidade de decisões em tarefas frequentes.

UX é prioridade em todas as fases: manter acesso rápido a despesas e receitas, usar defaults úteis sem suposições financeiras silenciosas e evitar aparência de painel administrativo genérico. Conveniência nunca pode comprometer integridade financeira.

## 2. Personalidade visual

- Visual calmo, organizado e contemporâneo.
- Hierarquia tipográfica clara; números importantes legíveis sem competir com todos os outros elementos.
- Espaçamento generoso e alinhamento consistente.
- Cores semânticas com cuidado: verde para entradas/positivo, vermelho ou coral para saídas/atenção, tons neutros para contexto. Nunca depender apenas da cor para comunicar status.
- Evitar dashboards com muitos cartões decorativos, gradientes fortes, sombras pesadas e gráficos desnecessários.
- Tema claro como padrão; tema escuro pode ser adicionado depois.
- Ícones sempre acompanhados de texto quando a função não for universalmente reconhecida.

## 3. Layout principal

### Desktop

- Sidebar compacta com nome da aplicação e navegação.
- Cabeçalho da página com título, período e ações relevantes.
- Conteúdo com largura confortável e grid responsivo.
- Ação “Adicionar lançamento” proeminente e acessível sem rolar a página.

### Mobile

- Navegação compacta (barra inferior ou menu recolhível).
- Botão de adicionar fácil de alcançar.
- Formulários em tela/painel de largura total, sem tabelas que exijam zoom horizontal.
- Gráficos com legenda/tabela acessível.

## 4. Tela Visão geral

Ordem recomendada:

1. Título “Visão geral”, seletor de mês/ano e ação rápida de adicionar.
2. Resumo principal: receitas, despesas, investimentos e resultado/fluxo líquido, com rótulos inequívocos.
3. Gráfico de evolução de receitas x despesas ao longo dos meses (na visão anual) ou comparação com mês anterior (na visão mensal).
4. “Para onde foi o dinheiro?” — rosca por categoria, total, legenda com valores e percentuais.
5. “Como você pagou?” — barras por PIX, crédito, débito, dinheiro etc.
6. “Compromissos próximos” — assinaturas, contas, parcelas e recebimentos previstos.
7. Destaques: categoria que mais pesou, variações relevantes e mês anterior/ano anterior.

Não esconder os números atrás dos gráficos. Cada gráfico deve responder uma pergunta específica.

## 5. Fluxo “Adicionar lançamento”

Meta: permitir registrar uma transação simples em poucos passos e sem campos desnecessários.

- Ação principal abre painel/modal compacto.
- Primeiro campo ou controle: tipo (Despesa / Receita / Investimento / Transferência), com despesa como padrão se adequado ao contexto.
- Valor em destaque; descrição e data em seguida.
- Categoria e método de pagamento aparecem com defaults úteis.
- Ao escolher “Crédito”, mostrar seletor de cartão e opção de parcelamento; esconder campos irrelevantes.
- Ao escolher “Transferência”, mostrar conta de origem/destino e não pedir categoria.
- Campos avançados ficam recolhidos em “Mais detalhes”.
- Botão principal com verbo (“Salvar despesa”, “Salvar receita”).
- Após salvar, feedback claro com opção “Adicionar outra”.
- Se houver erro, manter os dados digitados.

Não exigir categoria perfeita no momento do lançamento: oferecer “Sem categoria” e facilitar a revisão posterior, sem perder o registro.

## 6. Lista de transações

- Preferir lista/tabela limpa com data, descrição, categoria, conta/método e valor.
- Receitas e despesas são distinguíveis por rótulo e sinal, não só por cor.
- Busca visível; filtros agrupados e fáceis de limpar.
- Mostrar resumo dos filtros ativos e total do resultado.
- Ao abrir uma transação, permitir editar os campos sem navegar por uma sequência longa de telas.
- Estados vazios devem orientar: “Ainda não há lançamentos neste período” + ação para adicionar.

## 7. Planejamento

A tela deve separar visualmente:

- **Cenário atual:** projeção baseada nos dados e compromissos cadastrados.
- **Com esta compra:** projeção após adicionar a hipótese.
- **Atrasados:** compromissos vencidos ainda não pagos, com saldo restante e data original visíveis; a projeção considera a saída na data de referência sem mudar o registro.

Fluxo sugerido:

1. Campo “O que você está pensando em comprar?”
2. Valor total e data pretendida.
3. À vista ou parcelado; cartão e número de parcelas se aplicável.
4. Horizonte da projeção (3/6/12 meses).
5. Resultado em gráfico/tabela mês a mês, mostrando saldo projetado e diferença causada pela compra.
6. Lista das premissas usadas (renda principal, recorrências, parcelas e saldo inicial).
7. Ações “Salvar cenário” e, separadamente, “Criar lançamento real”.

Criar o lançamento exige confirmação e proteção contra repetição acidental. Se faltarem dados, identificar a projeção como incompleta; não apresentar limite de crédito como saldo bancário disponível.

Alertas devem ser informativos e respeitosos, sem julgamento. Ex.: “Com os dados cadastrados, o saldo projetado de março ficaria negativo em R$ X”. Não dizer “você não pode comprar”.

A tabela usa o mesmo mês para comparar saldo-base, saldo com a compra e diferença acumulada. Mostra também a saída da compra naquele mês e o calendário de pagamentos. Para compras parceladas, a entrada é parte do preço total. A primeira data de pagamento é editável para parcelamento sem cartão. No crédito, a tela usa o calendário de fechamento e vencimento.

Cenários salvos podem ser abertos, comparados, renomeados ou excluídos. Após salvar, a ação de efetivar abre uma confirmação própria para transformar a hipótese em lançamento.

## 8. Onboarding

- No máximo 3–4 passos curtos.
- Explicar por que pergunta o dia do salário: “Vamos usar essa data para estimar quando o dinheiro entra no seu planejamento”.
- Dia do recebimento é opcional e editável.
- Valor de salário é opcional; permitir “varia todo mês”.
- Renda principal é opcional e mensal por padrão; frequência e outras fontes podem ser configuradas depois, sem alongar o onboarding.
- Não exigir importar extrato nem cadastrar todas as contas para começar.
- Depois do onboarding, oferecer a primeira ação concreta: adicionar uma receita ou despesa.

## 9. Categorias

- Autocomplete/pesquisa em vez de dropdown enorme.
- Categorias mais usadas no topo.
- Criar categoria sem perder o contexto do lançamento.
- Permitir editar categorias depois.
- Usar cor e ícone como apoio, não como único identificador.

## 10. Linguagem e microcopy

- Usar português brasileiro simples.
- Preferir “despesa”, “receita”, “fatura”, “vencimento”, “saldo projetado”.
- Evitar linguagem bancária/técnica sem explicação.
- Distinguir “realizado”, “pendente” e “previsto” em todas as telas.
- Exibir datas completas em decisões importantes.
- Mensagens de validação devem dizer como corrigir o problema.

## 11. Acessibilidade e interação

- Fluxo completo operável por teclado.
- Foco visível e ordem de tabulação lógica.
- Labels persistentes para campos; placeholder não substitui label.
- Erros associados aos campos e anunciáveis por leitor de tela.
- Contraste adequado em textos, ícones e gráficos.
- Não usar apenas vermelho/verde para distinguir entrada/saída.
- Gráficos com resumo textual e alternativa em tabela.
- Respeitar `prefers-reduced-motion`.

## 12. Estados que cada tela deve tratar

- Carregando.
- Sem dados ainda.
- Sem resultados para os filtros atuais.
- Erro recuperável com ação para tentar novamente.
- Sucesso após criação/edição.
- Dados parciais (ex.: projeção sem renda configurada) com explicação e caminho para completar.
- Antes de corrigir fatura histórica ou alterar/cancelar parcelas futuras, mostrar impactos e solicitar confirmação, preservando pagamentos.

## 13. Critérios qualitativos

Antes de aprovar cada tela, verificar:

- A ação principal está óbvia?
- O usuário entende o número sem precisar adivinhar a regra?
- Há um caminho rápido para a próxima ação provável?
- A tela funciona com poucos dados e com muitos dados?
- O layout funciona em 360 px de largura?
- Os formulários preservam o que foi digitado se a validação falhar?
- As mesmas cores, rótulos e formatos têm o mesmo significado em toda a aplicação?

## 14. Revisão das tarefas frequentes

A revisão registrada em [UX_AUDITORIA.md](historico/UX_AUDITORIA.md) prioriza a entrada rápida a partir da navegação e a busca no histórico por padrão. O formulário permite criar categoria em contexto e seleciona a conta quando existe uma única conta ativa. Em envios consecutivos, a conta e o método explicitamente utilizados permanecem visíveis e a categoria volta a Sem categoria.

A visão geral enfatiza quatro indicadores com definições claras e oferece expansão para os detalhes de investimentos e caixa. Após simular uma compra, o foco alcança a comparação e as ações de cenário ficam logo após o calendário.

## Validação AUTH-6

A implantação usa TLS direto no container, origem canônica e publicação em loopback. Os ensaios sintéticos cobrem migração, restauração, isolamento A/B e troca de sessão no navegador. A revisão 0007 permanece. Consulte SECURITY.md para evidências e limitações e docs/OPERACAO.md para preparação e certificados. A promoção do banco real exige autorização específica.

## Correção de compras no crédito

Em Cartões e faturas, cada item oferece Editar compra. A edição altera descrição, categoria e total da compra inteira. A prévia apresenta valores anteriores e novos por parcela, com vencimentos, antes da confirmação explícita. O restante em centavos segue a distribuição pelas primeiras parcelas.

Cartão, data, quantidade de parcelas, IDs e faturas atribuídas são preservados, inclusive parcelas movidas manualmente. Compras com parcelas canceladas ou com qualquer pagamento alocado são bloqueadas para preservar histórico. A categoria atual arquivada pode ser mantida. Uma nova categoria deve ser uma despesa ativa do titular.

GET /api/v1/credit/purchases/{id}, POST /api/v1/credit/purchases/{id}/preview e PUT /api/v1/credit/purchases/{id} exigem sessão e propriedade. A gravação usa BEGIN IMMEDIATE, recalcula o impacto confirmado e rejeita alterações concorrentes. A prévia não grava dados. Após salvar, o frontend atualiza consultas financeiras. A edição não modifica a regra recorrente ou o cenário que originou a compra.

## Marca e identificação de lançamentos

A marca de carteira verde aparece na entrada da aplicação, no menu lateral e no favicon. No formulário, receita e despesa usam seleção por radios com sinais de mais verde e menos vermelho, ambos com contorno preto. A lista repete os símbolos junto às descrições. Cor e símbolo acompanham texto. As demais modalidades financeiras mantêm sua classificação. Ativos e decisões visuais estão em [Identidade visual](IDENTIDADE_VISUAL.md).
