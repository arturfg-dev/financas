# SPEC — Aplicação de organização financeira pessoal

## AUTH-4 · Cadastro e recuperação

A família compartilha a instalação por convites pessoais vinculados ao endereço informado. Uma aceitação cria um usuário comum ativo com preferências, onboarding e categorias padrão. A pessoa precisa efetuar login após o cadastro ou redefinição. O administrador pode listar identidades, suspender e reativar contas, encerrar suas sessões e consultar eventos de segurança. Uma conta suspensa conserva o histórico privado. O último administrador ativo precisa continuar ativo. A criação de administrador pela API, alterações de papel, exclusão definitiva e cadastro aberto estão fora do contrato. A recuperação exige confirmação da identidade por canal confiável. A conta administrativa tem procedimento offline. [Contrato](AUTH.md#auth-4).

## AUTH-3 · Autenticação e domínio financeiro

A API autentica pessoas ativas, permite consultar o perfil próprio, gerenciar sessões, sair em um ou em todos os dispositivos e trocar a própria senha com a atual. Não há cadastro público. A validação do administrador e de uma confirmação recente é feita pelo backend. Cada sessão ativa permite operar exclusivamente sobre os dados do próprio titular, inclusive no papel admin. O CSV é individual e a cópia integral é exclusiva da CLI do operador. A API administrativa controla convites, estado das contas, revogação, recuperação assistida e auditoria desde AUTH-4. A interface consulta a sessão antes do onboarding e protege perfil e gestão por identidade.

## Evolução aprovada · AUTH-0 e AUTH-1

O produto passa a admitir identidades independentes na mesma instalação familiar, com administração limitada a identidades e convites. Cada titular tem dados privados, onboarding e preferências próprios. O administrador inicial recebe integralmente o acervo anterior por decisão do operador offline. O CSV é individual. O backup integral é operação do operador. A API exige uma instalação preparada offline na revisão 0007. Consulte [AUTH](AUTH.md) para o estado de cada fluxo.

## 1. Visão do produto

Construir uma aplicação web pessoal, agradável e confiável, que ajude uma pessoa a registrar entradas e saídas, entender seus hábitos, acompanhar o mês/ano e avaliar o impacto de compras futuras antes de realizá-las.

O produto deve reduzir o esforço de manter as finanças organizadas. O fluxo mais frequente — registrar uma transação — precisa ser rápido, claro e funcionar muito bem em desktop e celular.

### Proposta de valor

“Em poucos segundos, registrar o que aconteceu com meu dinheiro e saber como isso afeta meu mês.”

### Público inicial

Uma pessoa usando a aplicação para organizar as próprias finanças, com lançamento manual de dados. A primeira versão não é um banco, não movimenta dinheiro e não oferece aconselhamento financeiro.

### Localização inicial

- Idioma: português do Brasil (`pt-BR`).
- Moeda padrão: real brasileiro (`BRL`).
- Fuso horário: `America/Sao_Paulo`.
- Métodos de pagamento iniciais: PIX, crédito, débito, dinheiro, boleto, transferência e outro.
- Datas no formato local; valores com separador decimal brasileiro.

## 2. Objetivos

1. Ter uma visão clara de quanto entrou, quanto saiu e quanto foi investido.
2. Entender os gastos por mês, ano, categoria e meio de pagamento.
3. Identificar a categoria com maior gasto e acompanhar sua evolução.
4. Ver compromissos recorrentes e assinaturas, inclusive o custo mensal e anual estimado.
5. Saber o panorama do mês e do ano sem precisar montar planilhas.
6. Planejar compras futuras, incluindo parcelamentos, e visualizar seu efeito sobre os próximos meses.
7. Usar o dia habitual de recebimento da renda principal para projetar o fluxo de caixa.
8. Manter os dados localmente, com possibilidade de backup/exportação.

## 3. Princípios do produto

- **Clareza antes de densidade:** poucos números prioritários, com explicação e detalhamento sob demanda.
- **Lançamento rápido:** poucos campos obrigatórios, padrões inteligentes e edição simples.
- **Sem dupla contagem:** regras claras para transferências, faturas e investimentos.
- **Previsão não é realidade:** projeções e cenários devem ficar visualmente separados de transações confirmadas.
- **Transparência:** mostrar como cada total foi calculado e permitir abrir a lista de transações que compõem um número.
- **Controle do usuário:** categorias, contas, cartões, recorrências e dia de recebimento editáveis.
- **Local-first:** dados permanecem no banco local da instalação.

## 4. Navegação principal

Menu lateral em desktop e navegação adaptada em telas pequenas:

1. **Visão geral** — panorama do mês, seletor mês/ano e principais indicadores.
2. **Transações** — lista, busca, filtros, criação e edição de entradas/saídas.
3. **Planejamento** — projeção de fluxo de caixa e simulador de compras.
4. **Recorrências** — assinaturas e entradas/saídas recorrentes.
5. **Configurações** — categorias, contas, cartões, preferências, salário e backup.

O acesso a relatórios anuais pode estar dentro de Visão geral/Relatórios, sem criar uma seção excessiva no menu.

## 5. Requisitos funcionais

### RF-01 — Configuração inicial

No primeiro acesso, apresentar onboarding curto:

- moeda padrão (BRL pré-selecionada; possibilidade de evoluir para múltiplas moedas);
- dia habitual de recebimento da renda principal (1 a 31, com opção “não tenho um dia fixo” e “configurar depois”);
- valor líquido esperado da renda principal (opcional, mas recomendado para projeções);
- nome opcional da fonte de renda principal;
- saldo inicial das contas (opcional, explicado claramente).

O dia informado deve ser usado para projetar recebimentos futuros. Em meses sem esse dia (ex.: dia 31 em fevereiro), usar o último dia do mês e deixar essa regra explícita. O usuário pode editar essa configuração depois.

### RF-02 — Categorias

- Criar, editar, arquivar e reordenar categorias.
- Categorias de entrada e de saída devem ser distinguidas.
- Sugerir categorias iniciais, por exemplo: Moradia, Mercado, Alimentação fora, Transporte, Saúde, Educação, Lazer, Compras, Contas, Assinaturas, Viagens, Impostos, Salário, Outros.
- Permitir subcategorias opcionalmente, sem obrigar hierarquia complexa.
- Permitir ícone/cor apenas como apoio visual; nome e tipo são essenciais.
- Não apagar fisicamente uma categoria que já esteja associada a lançamentos; arquivá-la.

### RF-03 — Contas e cartões

- Permitir cadastrar contas/carteiras como conta corrente, poupança, dinheiro e outras contas de saldo.
- Permitir associar receitas a contas específicas, inclusive contas de benefícios com utilização restrita; não presumir regras de elegibilidade não especificadas.
- Permitir cadastrar cartão de crédito com nome, dia de fechamento, dia de vencimento e limite opcional.
- Um cartão pode ser selecionado ao lançar uma compra no crédito.
- A aplicação deve deixar claro que registrar o pagamento da fatura não é registrar novamente as compras.
- O total de fatura deve poder ser consultado por período, com itens e parcelas associados.
- Preservar a atribuição e as datas das faturas já registradas quando as configurações do cartão mudarem. Correções históricas são explícitas e preservam a consistência dos pagamentos.
- Por padrão, compra no próprio dia do fechamento pertence ao próximo ciclo; permitir corrigir explicitamente sua atribuição. Dias inexistentes usam o último dia válido, preservando a âncora configurada.
- Suportar múltiplos pagamentos integrais, parciais e antecipados de valores já devidos, com valor, data efetiva e conta de origem; bloquear pagamentos acima do saldo devido. Juros rotativos, renegociação e financiamento de faturas ficam fora do escopo inicial.

### RF-04 — Lançamento de transações

Tipos de movimentação:

- Receita.
- Despesa de consumo.
- Aporte em investimento.
- Resgate de investimento.
- Transferência entre contas.

Campos essenciais para lançamento comum:

- tipo;
- valor;
- descrição;
- data;
- categoria (não obrigatória para transferência; obrigatória ou sugerida para receita/despesa);
- método de pagamento ou recebimento;
- conta/cartão quando aplicável.

Campos adicionais, conforme o tipo:

- observação;
- data de vencimento;
- status: previsto, pendente, pago/recebido ou cancelado;
- competência e data efetiva de liquidação, quando aplicáveis, distintas da data original e do vencimento;
- recorrência;
- número de parcelas e cartão para compra parcelada;
- tags opcionais.

Experiência esperada:

- botão de ação primária “Adicionar” sempre fácil de encontrar;
- abrir formulário compacto;
- lembrar o último método de pagamento e categoria, quando útil, sem aplicar suposições silenciosas arriscadas;
- permitir salvar e adicionar outro;
- aceitar descrição curta e valor sem exigir muitos campos;
- permitir editar, duplicar e excluir com confirmação adequada;
- desfazer exclusões recentes quando tecnicamente viável.

### RF-05 — Lista de transações

- Ordenação por data decrescente.
- Busca por descrição.
- Filtros por período, tipo, categoria, conta/cartão, método de pagamento e status.
- Edição inline apenas para campos simples quando não prejudicar acessibilidade; caso contrário, formulário dedicado.
- Totais do resultado filtrado.
- Paginação ou carregamento incremental se necessário.

### RF-06 — Visão geral mensal

Permitir escolher mês e ano e mostrar, no mínimo:

- total de receitas;
- total de despesas de consumo;
- total aportado em investimentos;
- resgates, aporte líquido e movimentações efetivas de caixa, separados dos indicadores por competência;
- saldo/resultado do período;
- comparação com mês anterior;
- gastos por categoria;
- gastos por método de pagamento (crédito, débito, PIX etc.);
- compromissos/assinaturas do mês;
- próximos vencimentos e entradas previstas;
- categoria com maior gasto.

Os indicadores devem ter definição acessível. Ex.: resultado operacional por competência = receitas reconhecidas − despesas de consumo reconhecidas; aportes e resgates aparecem separados. Um resultado por competência não é variação efetiva do saldo bancário; o fluxo de caixa usa datas e valores efetivamente liquidados, conforme `DATA_MODEL.md`.

### RF-07 — Visão geral anual

Para o ano selecionado:

- receitas, despesas de consumo e aportes em investimentos;
- resgates, aporte líquido e movimentações efetivas de caixa separadas dos resultados por competência;
- resultado/fluxo de caixa conforme definições explícitas;
- gráfico mensal de receitas x despesas;
- gastos por categoria no ano;
- categoria de maior gasto no ano;
- detalhamento mensal;
- comparação com o ano anterior, quando houver dados.

### RF-08 — Análises por categoria e método

- Gráfico de pizza/rosca com participação das categorias nas despesas de consumo do período.
- Ao selecionar uma fatia, listar transações daquela categoria.
- Legenda com valor e percentual, não apenas cor.
- Opção de tabela para quem não consegue interpretar o gráfico.
- Gráfico de despesas agrupadas por método de pagamento.
- Não incluir transferências nem aportes de investimento no gráfico de consumo.

### RF-09 — Recorrências e assinaturas

- Criar regra recorrente de receita ou despesa.
- Frequências de recorrências: semanal, quinzenal, mensal, anual e personalizada.
- Definir início, próximo vencimento, frequência, valor esperado, categoria, método e descrição.
- Permitir pausa, encerramento e edição.
- Para assinaturas, mostrar custo mensal equivalente e custo anual estimado.
- Identificar claramente valores estimados quando a recorrência for variável.
- Evitar gerar lançamentos duplicados: cada ocorrência deve ter chave/idempotência associada à regra e à data prevista.
- Exibir ocorrências futuras na projeção. Não transformar automaticamente previsões em despesas pagas.

### RF-10 — Planejamento e simulador de compras

Criar uma página para responder: “Se eu comprar isto, como ficará meu dinheiro nos próximos meses?”

Entradas da simulação:

- nome/descrição da compra;
- preço total;
- data pretendida;
- forma de pagamento: à vista ou parcelado;
- número de parcelas, quando aplicável;
- cartão de crédito, quando aplicável;
- opcionalmente entrada/sinal e primeira data de pagamento;
- horizonte da projeção (ex.: 3, 6 ou 12 meses).

Resultado:

- impacto no mês da compra e em cada mês seguinte;
- parcela mensal e datas estimadas de cobrança;
- saldo projetado antes/depois da compra;
- receitas previstas (incluindo renda principal no dia configurado);
- despesas recorrentes e compromissos já conhecidos;
- alerta visual quando o saldo projetado ficar negativo ou abaixo de um limite configurável;
- resumo da diferença entre cenário atual e cenário com a compra.
- compromissos vencidos destacados como atrasados e incluídos na data de referência pelo saldo ainda não pago, sem modificar registros reais;
- identificação de dados desconhecidos e projeções incompletas.

Regras:

- simulações são temporárias e não criam transações reais automaticamente;
- permitir salvar cenários com nome e compará-los;
- oferecer ação explícita “Transformar em lançamento” apenas se o usuário confirmar, impedindo duplicação acidental;
- mostrar pressupostos e avisar quando faltarem dados para uma projeção confiável;
- não chamar o resultado de recomendação financeira nem garantir que a compra é “segura”.

### RF-11 — Salário/renda principal

- Perguntar no onboarding em que dia o usuário costuma receber sua renda principal.
- Permitir configurar valor esperado, nome, frequência e data de início.
- Renda principal é opcional; frequência mensal é padrão, com opções semanal, quinzenal, anual e personalizada. Permitir outras fontes recorrentes e associação a contas específicas.
- Suportar valor variável ou dia não fixo.
- Incluir recebimentos esperados na projeção, sem contá-los como receita realizada antes da confirmação.
- Oferecer marcação “recebido” ou conversão da previsão em receita real, evitando duplicação.

### RF-12 — Backup e exportação

- Permitir exportar transações em CSV.
- Permitir gerar backup do banco SQLite e explicar onde ele será salvo.
- Documentar como restaurar o backup.
- Não incluir dados sensíveis em logs.

## 6. Requisitos não funcionais

- Interface responsiva: desktop prioritário, mas utilizável em tablet e celular.
- Carregamento rápido para conjuntos pessoais de dados (milhares/dezenas de milhares de transações).
- Acessibilidade básica WCAG: teclado, foco visível, labels, contraste, mensagens associadas aos campos.
- Integridade dos dados e cálculos determinísticos.
- Banco persistente em volume Docker.
- Sem dependência obrigatória de serviços externos para funcionar após instalação.
- Datas, números e moeda formatados de forma consistente em `pt-BR`.
- Código com testes automatizados e migrações versionadas.

## 7. Regras de negócio resumidas

- Transferência entre contas: reduz uma conta e aumenta outra, sem afetar receitas/despesas de consumo.
- Investimento: aporte e resgate são fluxos patrimoniais separados, não categorias de consumo.
- Crédito: compra entra nas despesas na competência/fatura correspondente; cada pagamento reduz o passivo e não repete a despesa.
- Parcelamento: preservar data e total originais e distribuir o valor em parcelas mensais na competência da fatura correspondente; soma exata após arredondamento. Alteração ou cancelamento de parcelas futuras exige apresentar impacto e confirmar, preservando parcelas liquidadas e pagamentos.
- Recorrências: previsão não é transação efetivada.
- Renda principal: previsão baseada no dia configurado, sujeita a confirmação.
- Exclusão/arquivamento: preservar histórico e integridade referencial.

As regras completas e os exemplos de cálculo estão em `DATA_MODEL.md`.

## 8. Fora de escopo da primeira versão

- Open Finance, integração bancária e importação automática de extratos.
- Compartilhamento de saldos ou lançamentos, cadastro aberto e permissões granulares.
- Aplicativo iOS/Android nativo.
- Cotações de ativos, carteira de investimentos avançada ou recomendações de investimento.
- Câmbio e múltiplas moedas na mesma visão consolidada.
- OCR de recibos, leitura de e-mail e classificação automática por IA.
- Notificações push e envio de mensagens externas.

## 9. Critérios de sucesso

A primeira versão será considerada útil quando o usuário conseguir:

1. Configurar o dia de recebimento da renda principal.
2. Criar e editar receita, despesa, aporte, resgate e transferência.
3. Categorizar despesas e consultar rapidamente as transações.
4. Ver panorama mensal e anual com valores consistentes.
5. Ver despesas por categoria e método de pagamento.
6. Cadastrar assinatura/recorrência e entender seu custo mensal/anual.
7. Simular uma compra à vista ou parcelada e visualizar os meses impactados.
8. Reiniciar o container sem perder os dados.
9. Fazer backup e exportar transações.

## Validação AUTH-6

A implantação usa TLS direto no container, origem canônica e publicação em loopback. Os ensaios sintéticos cobrem migração, restauração, isolamento A/B e troca de sessão no navegador. A revisão 0007 permanece. Consulte SECURITY.md para evidências e limitações e docs/OPERACAO.md para preparação e certificados. A promoção do banco real exige autorização específica.

## Correção de compras no crédito

Em Cartões e faturas, cada item oferece Editar compra. A edição altera descrição, categoria e total da compra inteira. A prévia apresenta valores anteriores e novos por parcela, com vencimentos, antes da confirmação explícita. O restante em centavos segue a distribuição pelas primeiras parcelas.

Cartão, data, quantidade de parcelas, IDs e faturas atribuídas são preservados, inclusive parcelas movidas manualmente. Compras com parcelas canceladas ou com qualquer pagamento alocado são bloqueadas para preservar histórico. A categoria atual arquivada pode ser mantida. Uma nova categoria deve ser uma despesa ativa do titular.

GET /api/v1/credit/purchases/{id}, POST /api/v1/credit/purchases/{id}/preview e PUT /api/v1/credit/purchases/{id} exigem sessão e propriedade. A gravação usa BEGIN IMMEDIATE, recalcula o impacto confirmado e rejeita alterações concorrentes. A prévia não grava dados. Após salvar, o frontend atualiza consultas financeiras. A edição não modifica a regra recorrente ou o cenário que originou a compra.
