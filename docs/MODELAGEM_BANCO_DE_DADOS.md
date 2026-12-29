# Modelagem do banco de dados da aplicação

## AUTH-4 · Ciclo de vida dos registros de identidade

A revisão continua 0007. user_invitations usa unicidade parcial de normalized_email para itens sem aceitação e sem revogação. A reemissão revoga o registro anterior, inclusive se expirou. O código de uso e o ID de gestão são independentes. password_reset_tokens liga o titular ao emissor e grava used_at ou revoked_at. Convites e recuperações guardam o digest SHA-256 dos 32 bytes aleatórios representados em Base64URL. A recuperação invalida as sessões, inclusive quando o relógio registra o mesmo segundo do login. Eventos de auth_audit_events possuem actor_id e target_id opcionais, sem objetos financeiros. As [restrições originais](../backend/alembic/versions/0007_schema.sql) continuam vigentes. [Operação](OPERACAO.md).

## AUTH-3 · Domínio por titular

A API usa a revisão 0007 com titular obrigatório em todas as 14 tabelas pessoais. Cada consulta filtra por user_id, inclusive os cálculos, a previsão, os recebimentos, os vínculos históricos de conversão e o CSV. O ORM protege consultas adicionais e valida inserções, alterações e exclusões. A conexão SQLite mantém as FKs compostas da AUTH-1. O backup completo exige acesso local à CLI. [Contrato e inventário](AUTH.md) e [testes A/B](../backend/tests/test_isolation.py).

## Estado vigente · 0007

A instalação tem 22 tabelas da aplicação, além de alembic_version e do controle interno sqlite_sequence. São 13 tabelas legadas com user_id obrigatório, a associação planning_conversion_transactions, oito tabelas de segurança e financial_id_counters global. O [DDL versionado](../backend/alembic/versions/0007_schema.sql) contém as colunas, índices e FKs exatos. A [revisão 0007](../backend/alembic/versions/0007_multiuser.py) cria também gatilhos de identidade e avanço de contadores. Todas as relações financeiras incluem user_id. Há 23 FKs compostas entre entidades de domínio, incluindo as duas da nova associação. As FKs de parcela levam card_id e as de alocação incluem invoice_id. user_settings tem UNIQUE(user_id) e perdeu a condição de ID fixo. Preferências e catálogo são individuais. As referências legadas do planejamento passaram a posições normalizadas. Consulte [AUTH.md](AUTH.md) e [o procedimento de migração](MIGRATION_MULTIUSER.md).

## Referência histórica de origem · 0006

O mapa e o dicionário físico a seguir documentam a origem dos dados para reconciliação antes da atualização.

A aplicação usa um único arquivo SQLite local. O backend FastAPI acessa as tabelas por SQLAlchemy e o Alembic controla a evolução do esquema. Na revisão `0006`, há **14 tabelas da aplicação e uma de controle do Alembic**. O arquivo padrão é `data/finance.db`. A variável `FINANCE_DB_PATH` permite escolher outro caminho. No Docker, o volume `finance-data` persiste o diretório `/app/data`.

O modelo atende uma pessoa por instalação. As contas representam locais onde o dinheiro é mantido. A configuração é global e as tabelas financeiras compartilham os mesmos cadastros.

## Mapa das relações

Cada seta indica uma chave estrangeira da tabela de origem para a tabela referenciada. Várias linhas podem apontar para o mesmo registro, exceto onde há unicidade. O diagrama abrevia as duas referências de lançamentos a contas.

```mermaid
flowchart LR
  transactions -->|origem e destino| accounts
  transactions --> categories
  credit_card_invoices --> credit_cards
  installment_plans --> credit_cards
  installment_plans --> categories
  card_installments --> installment_plans
  card_installments --> credit_card_invoices
  credit_card_invoice_payments --> accounts
  credit_card_invoice_payments --> credit_card_invoices
  invoice_payment_allocations --> credit_card_invoice_payments
  invoice_payment_allocations --> card_installments
  recurring_rules --> accounts
  recurring_rules --> credit_cards
  recurring_rules --> categories
  recurring_occurrences --> recurring_rules
  recurring_occurrences --> transactions
  recurring_occurrences --> installment_plans
  planning_scenarios --> accounts
  planning_scenarios --> credit_cards
  planning_scenarios -->|conversão| installment_plans
```

## O que cada linha representa

| Tabela | Unidade de registro e finalidade |
|---|---|
| `user_settings` | Configuração única com ID 1. Guarda preferências regionais, andamento da configuração inicial e renda principal prevista. |
| `categories` | Categoria de receita ou despesa, com ordem de apresentação e indicador de arquivamento. |
| `accounts` | Conta com saldo inicial datado. A marca de uso restrito permite separar benefícios do caixa livre no planejamento. |
| `transactions` | Lançamento comum com valor positivo, natureza, situação, datas e conta. Uma transferência ocupa uma única linha com duas contas distintas. |
| `credit_cards` | Cartão com dias nominais de fechamento e vencimento, limite opcional e arquivamento. |
| `credit_card_invoices` | Fatura de um cartão em um ciclo. Armazena as datas históricas de fechamento e vencimento. |
| `installment_plans` | Compra original no crédito, inclusive em uma parcela. Centraliza valor total, data, descrição e categoria. |
| `card_installments` | Parcela numerada de uma compra atribuída a uma fatura. O cancelamento opera no nível da parcela. |
| `credit_card_invoice_payments` | Pagamento de uma fatura, com conta debitada, data e valor. Uma fatura admite vários pagamentos. |
| `invoice_payment_allocations` | Parte de um pagamento destinada a uma parcela. A chave composta permite pagamentos parciais e distribuição entre várias parcelas. |
| `recurring_rules` | Regra de repetição com início, vigência, frequência e situação. Assinatura, renda principal e valor variável são atributos da regra. |
| `recurring_occurrences` | Ocorrência de uma regra em uma data, com estado e vínculo opcional a um lançamento ou plano. |
| `planning_scenarios` | Hipótese salva de compra com entrada, parcelas, horizonte, limite de alerta e referências geradas na conversão. |
| `financial_id_counters` | Último identificador reservado por entidade para lançamentos e cenários. |
| `alembic_version` | Revisão aplicada ao arquivo SQLite. |

## Como interpretar os valores

Os campos com sufixo `_minor` usam centavos inteiros em BRL. Por exemplo, 1234 representa R$ 12,34. O tipo do movimento determina o sinal. As datas representam dias civis, com fuso padrão `America/Sao_Paulo`. Os serviços calculam saldos, gráficos e projeções sob demanda.

| Pergunta | Origem e critério |
|---|---|
| Qual foi o resultado realizado por competência? | Receitas liquidadas menos despesas de consumo. Para lançamentos comuns, usar `transaction_date` e situação `settled`. No crédito, considerar parcelas ativas pelo vencimento da fatura. Aportes e resgates aparecem separadamente. |
| Quanto mudou o caixa? | Partir do saldo inicial de cada conta e considerar liquidações por `settlement_date` e pagamentos de fatura por `paid_date`. Transferências debitam a origem e creditam o destino, com efeito consolidado zero. Aportes reduzem caixa e resgates aumentam. |
| Quanto falta pagar na fatura? | Somar parcelas ativas da fatura e subtrair os pagamentos. As alocações detalham quanto de cada parcela foi coberto. |
| Quais valores são previstos? | O planejamento considera compromissos em aberto, recorrências e renda configurada. A regra explícita de renda principal tem prioridade sobre a estimativa inicial. Para atrasados entra o saldo restante. |

**Risco de duplicação em consultas.** Uma fatura com três parcelas e dois pagamentos produz seis linhas ao juntar ambas as tabelas diretamente por fatura. Agregue cada conjunto por `invoice_id` antes de combinar os totais. Para consumo por categoria, siga a parcela até o plano. Somar também o valor original do plano ou o pagamento da fatura duplicaria a despesa.

### Crédito e calendário

O ciclo identifica o mês de fechamento pelo primeiro dia do mês. A compra anterior ao fechamento entra no ciclo corrente. A compra no próprio dia do fechamento ou depois dele entra no próximo. Dias inexistentes são ajustados ao último dia válido de cada mês. O primeiro vencimento é o dia configurado ajustado no mês de fechamento se posterior ao fechamento, ou no mês seguinte nos demais casos. A combinação de cartão e ciclo é única.

O serviço divide os centavos por quociente e resto e distribui um centavo adicional às primeiras parcelas até esgotar o resto. R$ 100,00 em três parcelas resulta em R$ 33,34, R$ 33,33 e R$ 33,33. A igualdade com o total original depende do serviço. O banco verifica valores positivos e impede repetir o número da parcela no plano. Pagamentos antecipados ou parciais reduzem o passivo e o caixa. O serviço limita o pagamento ao saldo devido e protege parcelas com alocação.

### Recorrências e cenários

A unicidade de `(rule_id, scheduled_date)` impede materializar duas vezes a mesma ocorrência. Cada lançamento ou plano vinculado pertence a no máximo uma ocorrência. A exclusão do lançamento limpa a referência por `ON DELETE SET NULL` e mantém a chave da ocorrência. O estado é tratado pela aplicação.

Salvar uma simulação persiste os parâmetros do cenário. A conversão confirmada registra a data e pode vincular um plano por chave estrangeira. A lista `converted_transaction_ids` guarda IDs em JSON, sem integridade referencial individual. Os contadores avançam na mesma transação de escrita dos registros e evitam que um ID excluído passe a identificar outro lançamento ou cenário. [Implementação dos identificadores](../backend/src/finance_app/identifiers.py)

## Evolução e verificação

| Revisão | Mudança |
|---|---|
| 0001 | Inicialização do histórico de migrações. |
| 0002 | Preferências e categorias iniciais. |
| 0003 | Contas e lançamentos. |
| 0004 | Restrição de contas, crédito, faturas, pagamentos, alocações e recorrências. |
| 0005 | Cenários de planejamento. |
| 0006 | Contadores inicializados com os identificadores existentes, incluindo referências de conversões. |

Verificação em arquivo temporário criado do zero com `alembic upgrade head`. A conexão da aplicação habilitou `PRAGMA foreign_keys` e usa espera de até cinco segundos em caso de bloqueio. O SQLite retornou `ok` em `integrity_check` e zero violações em `foreign_key_check`. A verificação cobre a estrutura de uma instalação nova. A integridade dos dados de instalações existentes exige uma verificação própria. [Conexão](../backend/src/finance_app/database.py) · [Migrações](../backend/alembic/versions) · [Modelo de domínio](DATA_MODEL.md) · [Operação e backup](OPERACAO.md)

## Apêndice técnico — dicionário físico

Definições extraídas de `sqlite_master` após as migrações. Cada bloco mostra colunas, tipos, obrigatoriedade, valores padrão definidos no banco, chaves, verificações e índices explícitos. As restrições de unicidade também podem gerar índices internos do SQLite. Os tipos declarados seguem a afinidade do SQLite. A validação de centavos inteiros na entrada continua importante para evitar valores fracionários em gravações externas.

### `alembic_version`

```sql
CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL,
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);
```

### `user_settings`

```sql
CREATE TABLE user_settings (
    id INTEGER NOT NULL,
    onboarding VARCHAR NOT NULL,
    locale VARCHAR NOT NULL,
    currency VARCHAR NOT NULL,
    timezone VARCHAR NOT NULL,
    income_day_mode VARCHAR NOT NULL,
    main_income_day INTEGER,
    main_income_amount_minor INTEGER,
    main_income_name VARCHAR(100),
    main_income_variable BOOLEAN NOT NULL,
    PRIMARY KEY (id),
    CHECK (id = 1),
    CHECK (main_income_day IS NULL OR main_income_day BETWEEN 1 AND 31),
    CHECK (main_income_amount_minor IS NULL OR main_income_amount_minor >= 0)
);
```

### `categories`

```sql
CREATE TABLE categories (
    id INTEGER NOT NULL,
    name VARCHAR(100) NOT NULL,
    kind VARCHAR(10) NOT NULL,
    is_archived BOOLEAN NOT NULL,
    sort_order INTEGER NOT NULL,
    PRIMARY KEY (id),
    CHECK (kind IN ('income', 'expense'))
);
```

### `accounts`

```sql
CREATE TABLE accounts (
    id INTEGER NOT NULL,
    name VARCHAR(100) NOT NULL,
    kind VARCHAR(20) NOT NULL,
    opening_balance_minor BIGINT,
    opening_balance_date DATE NOT NULL,
    is_archived BOOLEAN NOT NULL, is_restricted BOOLEAN DEFAULT 0 NOT NULL,
    PRIMARY KEY (id),
    CHECK (kind IN ('checking','savings','cash','wallet','other'))
);
```

### `transactions`

```sql
CREATE TABLE transactions (
    id INTEGER NOT NULL,
    kind VARCHAR(30) NOT NULL,
    description VARCHAR(200) NOT NULL,
    amount_minor BIGINT NOT NULL,
    currency VARCHAR(3) NOT NULL,
    account_id INTEGER NOT NULL,
    destination_account_id INTEGER,
    category_id INTEGER,
    payment_method VARCHAR(20) NOT NULL,
    transaction_date DATE NOT NULL,
    due_date DATE,
    settlement_date DATE,
    status VARCHAR(20) NOT NULL,
    notes VARCHAR(1000),
    PRIMARY KEY (id),
    CHECK (amount_minor > 0),
    CHECK (currency = 'BRL'),
    CHECK (kind IN ('income','expense','investment_contribution','investment_withdrawal','transfer')),
    CHECK (status IN ('planned','pending','settled','cancelled')),
    CHECK ((status = 'settled') = (settlement_date IS NOT NULL)),
    CHECK ((kind = 'transfer' AND destination_account_id IS NOT NULL AND destination_account_id != account_id AND category_id IS NULL) OR (kind != 'transfer' AND destination_account_id IS NULL)),
    CHECK (kind NOT IN ('investment_contribution','investment_withdrawal') OR category_id IS NULL),
    CHECK (payment_method IN ('pix','debit','cash','boleto','bank_transfer','other')),
    FOREIGN KEY(account_id) REFERENCES accounts (id),
    FOREIGN KEY(destination_account_id) REFERENCES accounts (id),
    FOREIGN KEY(category_id) REFERENCES categories (id)
);
CREATE INDEX ix_transactions_transaction_date ON transactions (transaction_date);
CREATE INDEX ix_transactions_due_date ON transactions (due_date);
CREATE INDEX ix_transactions_status ON transactions (status);
CREATE INDEX ix_transactions_category_id ON transactions (category_id);
CREATE INDEX ix_transactions_account_id ON transactions (account_id);
CREATE INDEX ix_transactions_destination_account_id ON transactions (destination_account_id);
CREATE INDEX ix_transactions_settlement_date ON transactions (settlement_date);
```

### `credit_cards`

```sql
CREATE TABLE credit_cards (
    id INTEGER NOT NULL,
    name VARCHAR(100) NOT NULL,
    closing_day INTEGER NOT NULL,
    due_day INTEGER NOT NULL,
    limit_minor BIGINT,
    is_archived BOOLEAN NOT NULL,
    PRIMARY KEY (id),
    CHECK (closing_day BETWEEN 1 AND 31 AND due_day BETWEEN 1 AND 31),
    CHECK (limit_minor > 0)
);
```

### `credit_card_invoices`

```sql
CREATE TABLE credit_card_invoices (
    id INTEGER NOT NULL,
    card_id INTEGER NOT NULL,
    cycle DATE NOT NULL,
    closing_date DATE NOT NULL,
    due_date DATE NOT NULL,
    PRIMARY KEY (id),
    CHECK (due_date > closing_date),
    FOREIGN KEY(card_id) REFERENCES credit_cards (id),
    UNIQUE (card_id, cycle)
);
CREATE INDEX ix_credit_card_invoices_due_date ON credit_card_invoices (due_date);
```

### `installment_plans`

```sql
CREATE TABLE installment_plans (
    id INTEGER NOT NULL,
    card_id INTEGER NOT NULL,
    description VARCHAR(200) NOT NULL,
    purchase_date DATE NOT NULL,
    amount_minor BIGINT NOT NULL,
    category_id INTEGER,
    installment_count INTEGER NOT NULL,
    PRIMARY KEY (id),
    CHECK (amount_minor > 0 AND installment_count BETWEEN 1 AND 120),
    FOREIGN KEY(card_id) REFERENCES credit_cards (id),
    FOREIGN KEY(category_id) REFERENCES categories (id)
);
CREATE INDEX ix_installment_plans_card_id ON installment_plans (card_id);
CREATE INDEX ix_installment_plans_category_id ON installment_plans (category_id);
CREATE INDEX ix_installment_plans_purchase_date ON installment_plans (purchase_date);
```

### `recurring_rules`

```sql
CREATE TABLE recurring_rules (
    id INTEGER NOT NULL,
    kind VARCHAR(10) NOT NULL,
    description VARCHAR(200) NOT NULL,
    amount_minor BIGINT,
    account_id INTEGER,
    card_id INTEGER,
    category_id INTEGER,
    payment_method VARCHAR(20) NOT NULL,
    start_date DATE NOT NULL,
    effective_from DATE NOT NULL,
    frequency VARCHAR(15) NOT NULL,
    interval_days INTEGER,
    monthly_day INTEGER,
    state VARCHAR(10) NOT NULL,
    variable BOOLEAN NOT NULL,
    subscription BOOLEAN NOT NULL,
    main_income BOOLEAN NOT NULL,
    PRIMARY KEY (id),
    CHECK ((payment_method = 'credit' AND card_id IS NOT NULL AND account_id IS NULL AND kind = 'expense') OR (payment_method != 'credit' AND account_id IS NOT NULL AND card_id IS NULL)),
    FOREIGN KEY(account_id) REFERENCES accounts (id),
    FOREIGN KEY(card_id) REFERENCES credit_cards (id),
    FOREIGN KEY(category_id) REFERENCES categories (id)
);
CREATE INDEX ix_recurring_rules_account_id ON recurring_rules (account_id);
CREATE INDEX ix_recurring_rules_card_id ON recurring_rules (card_id);
CREATE INDEX ix_recurring_rules_category_id ON recurring_rules (category_id);
CREATE INDEX ix_recurring_rules_state ON recurring_rules (state);
```

### `card_installments`

```sql
CREATE TABLE card_installments (
    id INTEGER NOT NULL,
    plan_id INTEGER NOT NULL,
    invoice_id INTEGER NOT NULL,
    number INTEGER NOT NULL,
    amount_minor BIGINT NOT NULL,
    cancelled BOOLEAN NOT NULL,
    PRIMARY KEY (id),
    CHECK (amount_minor > 0 AND number > 0),
    FOREIGN KEY(invoice_id) REFERENCES credit_card_invoices (id),
    FOREIGN KEY(plan_id) REFERENCES installment_plans (id),
    UNIQUE (plan_id, number)
);
CREATE INDEX ix_card_installments_invoice_id ON card_installments (invoice_id);
```

### `credit_card_invoice_payments`

```sql
CREATE TABLE credit_card_invoice_payments (
    id INTEGER NOT NULL,
    invoice_id INTEGER NOT NULL,
    account_id INTEGER NOT NULL,
    amount_minor BIGINT NOT NULL,
    paid_date DATE NOT NULL,
    PRIMARY KEY (id),
    CHECK (amount_minor > 0),
    FOREIGN KEY(account_id) REFERENCES accounts (id),
    FOREIGN KEY(invoice_id) REFERENCES credit_card_invoices (id)
);
CREATE INDEX ix_credit_card_invoice_payments_account_id ON credit_card_invoice_payments (account_id);
CREATE INDEX ix_credit_card_invoice_payments_invoice_id ON credit_card_invoice_payments (invoice_id);
CREATE INDEX ix_credit_card_invoice_payments_paid_date ON credit_card_invoice_payments (paid_date);
```

### `recurring_occurrences`

```sql
CREATE TABLE recurring_occurrences (
    id INTEGER NOT NULL,
    rule_id INTEGER NOT NULL,
    scheduled_date DATE NOT NULL,
    transaction_id INTEGER,
    plan_id INTEGER,
    state VARCHAR(10) NOT NULL,
    PRIMARY KEY (id),
    CHECK (transaction_id IS NULL OR plan_id IS NULL),
    FOREIGN KEY(plan_id) REFERENCES installment_plans (id),
    FOREIGN KEY(rule_id) REFERENCES recurring_rules (id),
    FOREIGN KEY(transaction_id) REFERENCES transactions (id) ON DELETE SET NULL,
    UNIQUE (plan_id),
    UNIQUE (rule_id, scheduled_date),
    UNIQUE (transaction_id)
);
CREATE INDEX ix_recurring_occurrences_scheduled_date ON recurring_occurrences (scheduled_date);
```

### `invoice_payment_allocations`

```sql
CREATE TABLE invoice_payment_allocations (
    payment_id INTEGER NOT NULL,
    installment_id INTEGER NOT NULL,
    amount_minor BIGINT NOT NULL,
    PRIMARY KEY (payment_id, installment_id),
    CHECK (amount_minor > 0),
    FOREIGN KEY(installment_id) REFERENCES card_installments (id),
    FOREIGN KEY(payment_id) REFERENCES credit_card_invoice_payments (id)
);
CREATE INDEX ix_invoice_payment_allocations_installment_id ON invoice_payment_allocations (installment_id);
```

### `planning_scenarios`

```sql
CREATE TABLE planning_scenarios (
    id INTEGER NOT NULL,
    name VARCHAR(100) NOT NULL,
    description VARCHAR(180) NOT NULL,
    amount_minor BIGINT NOT NULL,
    purchase_date DATE NOT NULL,
    horizon_months INTEGER NOT NULL,
    installment_count INTEGER NOT NULL,
    first_due_date DATE,
    down_payment_minor BIGINT NOT NULL,
    account_id INTEGER,
    card_id INTEGER,
    payment_method VARCHAR(20) NOT NULL,
    alert_threshold_minor BIGINT NOT NULL,
    converted_date DATE,
    converted_plan_id INTEGER,
    converted_transaction_ids JSON NOT NULL,
    PRIMARY KEY (id),
    CHECK (horizon_months IN (3, 6, 12)),
    CHECK (amount_minor > 0 AND down_payment_minor >= 0 AND down_payment_minor < amount_minor),
    CHECK (installment_count BETWEEN 1 AND 120),
    CHECK (alert_threshold_minor >= 0),
    FOREIGN KEY(account_id) REFERENCES accounts (id),
    FOREIGN KEY(card_id) REFERENCES credit_cards (id),
    FOREIGN KEY(converted_plan_id) REFERENCES installment_plans (id)
);
```

### `financial_id_counters`

```sql
CREATE TABLE financial_id_counters (
    entity VARCHAR(30) NOT NULL,
    last_id INTEGER NOT NULL,
    PRIMARY KEY (entity),
    CHECK (last_id BETWEEN 0 AND 9007199254740991)
);
```

## AUTH-6

A revisão 0007 foi validada em ensaios sintéticos de migração e restauração. A promoção do volume real exige autorização específica e conferência em cópia offline. O container de produção termina TLS com certificados externos montados para leitura. Preserve origem canônica, descarte de sessões entre contas e os testes de isolamento. Consulte SECURITY.md e docs/OPERACAO.md.
