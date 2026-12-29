# Modelo de dados e regras financeiras

## AUTH-4 · Estados persistidos na 0007

A unicidade de users.normalized_email cobre contas ativas e suspensas. O convite é associado à pessoa criada somente na aceitação. O indicador de consumo e o ID de quem aceitou são definidos juntos. A transição cria preferências e categorias próprias. Uma recuperação altera apenas as credenciais da identidade usada como destino, as sessões e os links relacionados. Um evento de segurança guarda ator, alvo, resultado, instante e tipo. Os dados financeiros continuam privados inclusive na consulta administrativa. [Contrato](AUTH.md#auth-4).

## AUTH-3 · Domínio por titular

A API usa a revisão 0007 com titular obrigatório em todas as 14 tabelas pessoais. Cada consulta filtra por user_id, inclusive os cálculos, a previsão, os recebimentos, os vínculos históricos de conversão e o CSV. O ORM protege consultas adicionais e valida inserções, alterações e exclusões. A conexão SQLite mantém as FKs compostas da AUTH-1. O backup completo exige acesso local à CLI. [Contrato e inventário](AUTH.md) e [testes A/B](../backend/tests/test_isolation.py).

## AUTH-2 · Ciclo de vida da identidade na revisão 0007

A sessão é persistida por titular. Seu ID de apresentação é independente do segredo. Os digests do cookie e do desafio CSRF ficam em colunas distintas. Os relógios de segurança usam segundos UTC. A autenticação usa a chave normalizada e a senha verificada e recarrega estado e papel. A credencial atualizada invalida sessões e tokens de redefinição. Identidades e eventos de segurança não alimentam cálculos ou o CSV. Os contadores de abuso são globais por operação, dimensão e digest da chave, com janela e expiração. [Modelo físico e ciclo](AUTH.md).

## Revisão 0007 · titularidade

O contrato físico está em [0007_schema.sql](../backend/alembic/versions/0007_schema.sql). Todas as 13 tabelas pessoais da revisão anterior e a nova associação de conversão exigem user_id. Configurações usam titular único, com ID legado preservado e sem sentinela global. O vínculo entre duas entidades inclui o mesmo titular. Parcela, plano e fatura concordam no cartão. Alocação, pagamento e parcela concordam na fatura. A exclusão de lançamento cancela a ocorrência e preserva a chave de idempotência. Um recibo guarda a posição, o número histórico e a ligação ativa opcional. O histórico de conversões excluídas permanece reservado. Os saldos, classificação, calendário e arredondamento continuam regidos pelas regras abaixo.

Este documento é especialmente importante. Erros de modelagem aqui causam dashboards incorretos mesmo quando a interface parece correta.

## 1. Princípios

1. **Dinheiro em centavos:** todo valor persistido é inteiro (`amount_minor`). R$ 1.234,56 = `123456`.
2. **Movimentação não é sinônimo de consumo:** receita, despesa, transferência e investimento precisam ser tipos distintos.
3. **Competência é diferente de liquidação:** uma compra pode ocorrer em um mês e ser paga em outro.
4. **Previsão é diferente de realizado:** ocorrências futuras não podem ser somadas como se já tivessem acontecido.
5. **Relatórios devem ter semântica definida:** cada indicador precisa declarar quais tipos/status/data inclui.

## 2. Entidades principais

### `user_settings` (por titular)

Campos sugeridos:

- `id`
- `locale` (default `pt-BR`)
- `currency` (default `BRL`)
- `timezone` (default `America/Sao_Paulo`)
- `main_income_day` (1–31, nullable)
- `main_income_amount_minor` (nullable)
- `main_income_name` (nullable)
- `main_income_variable` (boolean)
- `income_day_mode`: `unset`, `fixed` ou `irregular`, para distinguir configuração adiada de recebimento sem dia fixo
- `onboarding`: `new`, `completed` ou `skipped`
- referência à configuração/regra da renda principal, incluindo frequência e data de início, quando configurada
- `created_at`, `updated_at`

A revisão 0007 preserva as configurações existentes. Cada novo titular recebe preferências e categorias iniciais na mesma transação de criação.

### `categories`

- `id`
- `name`
- `kind`: `income` ou `expense`
- `parent_id` (nullable, para subcategoria futura)
- `color`, `icon` (nullable)
- `is_archived`
- `sort_order`
- `created_at`, `updated_at`

Não apagar categorias usadas no histórico. Arquivar.

### `accounts`

- `id`
- `name`
- `kind`: `checking`, `savings`, `cash`, `wallet`, `other`
- `is_restricted`: identifica conta de benefícios com uso restrito sem inferir regras de elegibilidade
- `opening_balance_minor`
- `opening_balance_date`
- `is_archived`
- `created_at`, `updated_at`

Saldo da conta pode ser calculado com saldo inicial + movimentações liquidadas. Se o sistema decidir armazenar saldo atual para performance, deve haver reconciliação/testes para evitar divergência.

Na Fase 2, o saldo inicial é opcional: `NULL` significa saldo desconhecido. Quando informado, é o saldo antes das movimentações na data de referência; o saldo atual inclui apenas movimentações liquidadas entre essa data e hoje em `America/Sao_Paulo`. Alterações de saldo/data exigem confirmação e não podem deixar liquidações anteriores à nova data.

### `credit_cards`

- `id`
- `name`
- `closing_day` (1–31)
- `due_day` (1–31)
- `limit_minor` (nullable)
- `is_archived`

A atribuição é persistida nas compras/parcelas e faturas: mudar o cartão não recalcula registros existentes. A compra no próprio dia do fechamento vai, por padrão, ao próximo ciclo; correção manual é explícita e preserva pagamentos. O último dia válido substitui datas inexistentes sem alterar a âncora configurada.

### `credit_card_invoices` e `credit_card_invoice_payments`

Uma fatura persistida identifica o cartão (`card_id`), ciclo de fechamento (`cycle`, primeiro dia do mês), datas de fechamento e vencimento aplicadas e itens associados. Novas configurações valem para novas compras e novas faturas, preservando a atribuição e as datas já registradas. O valor devido e o saldo aberto são derivados dos itens e pagamentos válidos; o status reflete a situação financeira real, inclusive pagamento parcial e atraso.

Cada pagamento referencia a fatura e informa `amount_minor`, data efetiva e conta de origem. São permitidos múltiplos pagamentos, inclusive parciais e antecipados de valores já devidos. A validação deve impedir que a soma exceda o saldo devido, inclusive em operações concorrentes. Cada pagamento debita a conta e reduz o passivo, sem criar despesa de consumo. Juros rotativos, renegociação, financiamento e créditos excedentes não são suportados inicialmente.

Correções de itens ou atribuições históricas exigem apresentação de impacto, confirmação e preservação da consistência de todos os pagamentos associados; impedir alterações que deixem pagamentos acima dos valores devidos.

### `transactions`

Lançamentos comuns de receita, despesa de consumo, transferência, aporte ou resgate. Cada registro contém data de lançamento, valor em centavos, código de moeda, conta e método. Pode ter categoria, vencimento, data efetiva de liquidação e observações. Transferências guardam a conta de destino no mesmo registro. Somente o estado `settled` requer data efetiva de liquidação e altera o saldo.

### `installment_plans` e `card_installments`

O plano identifica cartão, descrição, categoria, data original da compra, total original em centavos e número de parcelas (`installment_count`). Uma compra à vista no crédito usa um plano de uma parcela. Cada parcela tem `plan_id`, `invoice_id`, número ordinal, valor em centavos e indicação de cancelamento. O vencimento da primeira parcela vem da fatura atribuída. O par (`plan_id`, número) é único.

Dividir o valor em centavos inteiros e distribuir o resto pelas primeiras parcelas. A soma das parcelas originais é igual ao total da compra. Cancelamentos conservam o valor original para histórico. A despesa por competência considera as parcelas confirmadas sem cancelamento. A liquidação parcial ou integral é derivada de `invoice_payment_allocations`, que preserva a alocação de cada pagamento aos itens da fatura.

### `recurring_rules`

Cada regra contém descrição, tipo (receita ou despesa), valor esperado opcional, categoria, método e vínculo com conta ou cartão. O crédito é permitido em despesas. A data de início ancora a frequência semanal, quinzenal, mensal, anual ou personalizada. A frequência personalizada usa um intervalo de 1 a 365 dias. A frequência mensal aceita dia do mês explícito. A data `effective_from` protege o início da aplicação das edições. A regra pode estar ativa, pausada ou encerrada e pode identificar assinatura, renda principal ou valor variável.

### `recurring_occurrences`

Previsões são calculadas sob demanda. A tabela persiste ocorrências confirmadas, puladas ou canceladas, com unicidade de (`rule_id`, `scheduled_date`). Confirmação grava o lançamento comum (`transaction_id`) ou o plano de cobrança no cartão (`plan_id`) na mesma transação SQLite. O valor efetivo está no registro confirmado. Excluir um lançamento comum confirmado mantém a chave da ocorrência cancelada. A assinatura usa estimativas mensais e anuais em centavos conforme D-034.

### `planning_scenarios`

Um cenário salva uma hipótese de compra com nome, descrição, total e data da compra, horizonte de 3, 6 ou 12 meses, limite de alerta em centavos, forma de pagamento, número de parcelas, cartão ou conta de origem quando aplicável e primeiro vencimento opcional para parcelas sem cartão. A entrada opcional é parte do total informado.

A simulação calcula as datas sob demanda e não grava compras, faturas ou lançamentos. A conversão registra a data, o identificador do plano de cartão e os identificadores de lançamentos comuns gerados. Esses campos compõem o recibo que impede uma segunda efetivação do mesmo cenário. Renomear ou excluir a hipótese não muda os registros associados.

### `financial_id_counters`

A migração `0006` mantém um contador de identificadores por tabela para `transactions` e `planning_scenarios`. A aplicação reserva o próximo identificador na mesma transação do registro. Exclusões preservam os contadores. A inicialização considera os identificadores existentes e os identificadores de lançamentos ainda referenciados em recibos. Os registros financeiros anteriores mantêm as chaves originais.

## 3. Semântica dos relatórios

A interface precisa diferenciar explicitamente estes conceitos:

### Receitas

Soma das receitas confirmadas reconhecidas na competência do período. Previsões de salário e recorrências devem aparecer em uma área de projeção, não no total realizado. O caixa recebido efetivamente é apurado separadamente pela liquidação.

### Despesas de consumo

Soma das despesas confirmadas pela competência do período; no cartão, usar o mês de referência da fatura/competência da parcela, independentemente do pagamento. Transferências e investimentos ficam fora. Compromissos não confirmados e cancelados não integram o total realizado.

### Investimentos

Exibir separadamente:

- aportes (`investment_contribution`);
- resgates (`investment_withdrawal`);
- aporte líquido = aportes − resgates.

Não incluir aporte como despesa de consumo. Pode haver um indicador de dinheiro disponível após aportes, mas ele deve ser rotulado como fluxo de caixa, não como gasto de consumo.

### Transferências

Uma transferência representa saída de uma conta e entrada em outra. Seu efeito consolidado é zero. Não deve aparecer em receitas nem despesas por categoria.

### Resultado operacional

`receitas reconhecidas por competência − despesas de consumo reconhecidas por competência`.

### Resultado por competência após investimentos

`receitas reconhecidas − despesas de consumo reconhecidas − aportes reconhecidos + resgates reconhecidos`, todos na competência selecionada.

Esse resultado não é fluxo de caixa efetivo nem patrimônio investido. O dashboard identifica a base de cada indicador e mostra separadamente movimentações efetivas de caixa pelas datas de liquidação: receitas e resgates entram; despesas à vista, aportes e pagamentos de fatura saem; transferências internas têm efeito consolidado zero. Não contar compras de cartão novamente no caixa além dos pagamentos da fatura. A variação dos saldos é uma métrica distinta do resultado por competência.

Movimentos comuns liquidados usam `transaction_date` para competência e `settlement_date` para caixa. Parcelas confirmadas de cartão entram na competência pelo mês do vencimento da fatura. Cada pagamento de fatura entra no caixa pela sua data efetiva e reduz o saldo da conta indicada. Previstos e pendentes são apresentados separadamente.

## 4. Cartão de crédito: evitar dupla contagem

Modelo conceitual:

- Cada compra no crédito é uma despesa registrada uma única vez.
- A compra ou parcela pertence a uma fatura/competência, definida com base em data da compra, dia de fechamento e regra do cartão.
- Pagar a fatura reduz o saldo da conta bancária e liquida o passivo do cartão; **não cria outra despesa**.
- Registrar pagamentos integrais, parciais ou antecipados conforme as regras de `credit_card_invoice_payments`; não oferecer formulário de “despesa” para pagamento da fatura.

Exemplo: uma compra de R$ 300 em 3 parcelas deve gerar três parcelas de R$ 100 (com ajuste de centavos se necessário), exibidas nos meses/faturas correspondentes. O total de despesas do período deve refletir as parcelas daquele período, não os R$ 300 novamente em cada mês.

O dashboard usa o mês da fatura/competência da parcela para gastos no cartão; planejamento usa a data prevista de saída de caixa. A data original de compra permanece acessível nos detalhes.

O ciclo é identificado pelo mês de fechamento. A compra entra no ciclo do mês somente se ocorrer antes do fechamento efetivo; a compra no fechamento entra no próximo ciclo. O primeiro vencimento usa o mês de fechamento quando o dia de vencimento configurado é maior que o de fechamento e a data ajustada é posterior ao fechamento. Caso contrário, usa o mês seguinte. Meses curtos limitam ambos os dias ao último dia válido, mantendo as âncoras. Parcelas avançam um ciclo de fechamento por vez. A competência de cada parcela é o mês da data de vencimento persistida.

O pagamento é alocado aos itens em ordem de inclusão. A alocação é histórica. Um item com pagamento parcial ou integral não pode ser movido, cancelado ou ter o seu valor alterado. Operações sobre itens sem pagamento exigem prévia e confirmação. A gravação revalida os ciclos de origem e destino, seus fechamentos, vencimentos e saldos, mesmo quando faturas distintas compartilham o vencimento.

## 5. Regras de data e fim de mês

- `day_of_month=31` em fevereiro: usar o último dia do mês.
- Uma recorrência mensal mantém o dia de início ou a âncora configurada. Em fevereiro sem o dia 31, usa 28 ou 29 e volta ao dia 31 em março.
- Dia de salário: se o dia não existir no mês, usar o último dia do mês.
- Dia de fechamento e vencimento do cartão: aplicar regra análoga e exibir claramente a fatura/competência resultante.
- Guardar datas como `date` quando representam dia civil, sem converter para UTC.

## 6. Parcelamento e arredondamento

Para total de `10000` centavos em 3 parcelas:

- parcela 1: `3334`
- parcela 2: `3333`
- parcela 3: `3333`

A regra pode variar, mas a soma deve ser exatamente `10000` e a distribuição determinística. Testar totais que não dividem igualmente.

## 7. Projeção de caixa e planejamento

O saldo de partida reflete as liquidações até a data de referência no fuso da aplicação. A projeção abrange o mês corrente e os meses seguintes do horizonte. Para cada mês, o saldo final soma entradas conhecidas e subtrai saídas conhecidas do saldo inicial daquele mês. O cenário com compra reutiliza a base e deduz apenas o impacto acumulado da hipótese.

- **Movimentos registrados:** compromissos pendentes ou previstos entram pelo vencimento ou pela data de lançamento. Faturas entram pelo saldo restante, sem repetir as parcelas. Vencidos entram na referência e preservam sua data original.
- **Receitas e despesas previstas:** regras ativas fornecem ocorrências ainda sem lançamento. Renda principal já vinculada a uma regra segue sua frequência e âncora. Sem regra explícita, preferências com dia fixo fornecem estimativas mensais, limitando o dia ao último do mês quando necessário.
- **Lacunas:** mostrar saldos e valores estimados desconhecidos. Saldos de contas restritas e os movimentos vinculados são separados do agregado disponível. Saldo indisponível em todas as contas deixa o resultado absoluto desconhecido, mas a diferença de uma compra ainda pode ser calculada.
- **Simulação:** entrada na data da compra reduz a base parcelada. Sem cartão, os dias se repetem a partir do primeiro vencimento informado ou da data da compra. Com cartão, seguem o calendário das faturas. O total de entrada e parcelas é igual ao preço original.
- **Efetivação:** compras fora do cartão geram compromissos pendentes. No crédito, conversão exige data da compra igual ou anterior à referência e preserva a regra de atribuição da fatura. Nenhuma hipótese, inclusive uma hipótese salva, altera saldos até a liquidação dos pagamentos correspondentes.

## 8. Categorias e gráficos

- Pizza/rosca de gastos: apenas despesas de consumo do período selecionado.
- Excluir transferências, aportes/resgates, despesas canceladas e previsões não confirmadas do total realizado.
- Mostrar categorias sem categoria como “Sem categoria” em vez de descartá-las silenciosamente.
- Exibir valores absolutos e percentuais.
- Se não houver despesas, apresentar estado vazio (não gráfico enganoso).

## 9. Exclusões, alterações e integridade

- Preferir arquivamento a exclusão de categorias/contas/cartões com histórico.
- Para transações, exclusão deve ser explícita e refletida nos relatórios; considerar soft delete apenas se houver necessidade real de auditoria.
- Alterar uma regra recorrente não deve modificar ocorrências já confirmadas, a menos que o usuário escolha explicitamente editar ocorrências futuras.
- Alterar um plano de parcelas deve preservar histórico já pago e exigir confirmação para replanejar parcelas futuras.
- Antes de alterar ou cancelar parcelas futuras não liquidadas, mostrar o impacto e obter confirmação explícita; preservar parcelas liquidadas e a consistência dos pagamentos. Não criar tipo de transação de ajuste sem especificação e aprovação.

## 10. Testes de domínio obrigatórios

1. Transferência não altera receitas/despesas consolidadas.
2. Aporte em investimento aparece separado e não aumenta gasto por categoria.
3. Pagamento de fatura não duplica despesa.
4. Parcelas somam exatamente o total original.
5. Recorrência não cria duas ocorrências para a mesma data.
6. Salário em dia 31 projeta corretamente em fevereiro.
7. Fechamento e vencimento de cartão perto do fim do mês são consistentes.
8. Simulação não altera transações ou saldos reais.
9. Despesas canceladas não entram nos totais realizados.
10. Todos os cálculos funcionam com valores altos e pequenos sem erro de ponto flutuante.
11. Compra no dia do fechamento entra no ciclo seguinte; meses curtos mantêm a âncora, e alterações do cartão não mudam faturas existentes.
12. Pagamentos parciais e antecipados reduzem caixa e passivo sem duplicar consumo; múltiplos pagamentos não excedem o saldo, inclusive sob concorrência.
13. Projeção inclui vencidos pelo saldo restante, uma única vez, sem mudar dados reais; lacunas são sinalizadas.
14. Resultados por competência não são apresentados como variação de caixa; ocorrências confirmadas substituem previsões.
15. Correções históricas e alterações de parcelas preservam pagamentos e impedem inconsistências.

## Validação AUTH-6

A implantação usa TLS direto no container, origem canônica e publicação em loopback. Os ensaios sintéticos cobrem migração, restauração, isolamento A/B e troca de sessão no navegador. A revisão 0007 permanece. Consulte SECURITY.md para evidências e limitações e docs/OPERACAO.md para preparação e certificados. A promoção do banco real exige autorização específica.

## Correção de compras no crédito

Em Cartões e faturas, cada item oferece Editar compra. A edição altera descrição, categoria e total da compra inteira. A prévia apresenta valores anteriores e novos por parcela, com vencimentos, antes da confirmação explícita. O restante em centavos segue a distribuição pelas primeiras parcelas.

Cartão, data, quantidade de parcelas, IDs e faturas atribuídas são preservados, inclusive parcelas movidas manualmente. Compras com parcelas canceladas ou com qualquer pagamento alocado são bloqueadas para preservar histórico. A categoria atual arquivada pode ser mantida. Uma nova categoria deve ser uma despesa ativa do titular.

GET /api/v1/credit/purchases/{id}, POST /api/v1/credit/purchases/{id}/preview e PUT /api/v1/credit/purchases/{id} exigem sessão e propriedade. A gravação usa BEGIN IMMEDIATE, recalcula o impacto confirmado e rejeita alterações concorrentes. A prévia não grava dados. Após salvar, o frontend atualiza consultas financeiras. A edição não modifica a regra recorrente ou o cenário que originou a compra.
