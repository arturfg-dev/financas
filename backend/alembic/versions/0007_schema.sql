CREATE TABLE auth_pre_sessions (
    token_hash BLOB NOT NULL,
    csrf_hash BLOB NOT NULL,
    expires_at INTEGER NOT NULL,
    PRIMARY KEY (token_hash)
);
CREATE INDEX ix_auth_pre_sessions_expires_at ON auth_pre_sessions (expires_at);

CREATE TABLE auth_rate_limits (
    operation VARCHAR NOT NULL,
    dimension VARCHAR NOT NULL,
    key_hash BLOB NOT NULL,
    window_start INTEGER NOT NULL,
    attempts INTEGER NOT NULL,
    retry_at INTEGER,
    expires_at INTEGER NOT NULL,
    PRIMARY KEY (operation, dimension, key_hash),
    CHECK (attempts >= 0)
);
CREATE INDEX ix_auth_rate_limits_expires_at ON auth_rate_limits (expires_at);

CREATE TABLE users (
    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
    email VARCHAR(254) NOT NULL,
    normalized_email VARCHAR(254) NOT NULL,
    display_name VARCHAR(100) NOT NULL,
    password_hash VARCHAR NOT NULL,
    role VARCHAR DEFAULT 'user' NOT NULL,
    is_active BOOLEAN DEFAULT 1 NOT NULL,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    last_login_at INTEGER,
    password_changed_at INTEGER NOT NULL,
    CHECK (role IN ('admin','user')),
    CHECK (is_active IN (0,1)),
    CHECK (length(normalized_email) BETWEEN 3 AND 254),
    CHECK (length(trim(display_name)) BETWEEN 1 AND 100),
    CHECK (password_hash LIKE '$argon2id$%'),
    UNIQUE (normalized_email)
);

CREATE TABLE accounts (
    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
    name VARCHAR(100) NOT NULL,
    kind VARCHAR(20) NOT NULL,
    opening_balance_minor BIGINT,
    opening_balance_date DATE NOT NULL,
    is_restricted BOOLEAN DEFAULT 0 NOT NULL,
    is_archived BOOLEAN NOT NULL,
    user_id INTEGER NOT NULL,
    UNIQUE (user_id, id),
    FOREIGN KEY(user_id) REFERENCES users (id),
    CHECK (kind IN ('checking','savings','cash','wallet','other'))
);

CREATE TABLE auth_audit_events (
    id INTEGER NOT NULL,
    occurred_at INTEGER NOT NULL,
    event VARCHAR(64) NOT NULL,
    success BOOLEAN NOT NULL,
    actor_id INTEGER,
    target_id INTEGER,
    PRIMARY KEY (id),
    FOREIGN KEY(actor_id) REFERENCES users (id),
    FOREIGN KEY(target_id) REFERENCES users (id)
);
CREATE INDEX ix_auth_audit_events_occurred_at ON auth_audit_events (occurred_at);

CREATE TABLE auth_sessions (
    id VARCHAR NOT NULL,
    user_id INTEGER NOT NULL,
    token_hash BLOB NOT NULL,
    csrf_hash BLOB NOT NULL,
    created_at INTEGER NOT NULL,
    last_seen_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    absolute_expires_at INTEGER NOT NULL,
    revoked_at INTEGER,
    reauthenticated_at INTEGER,
    user_agent VARCHAR(256),
    PRIMARY KEY (id),
    CHECK (created_at <= last_seen_at AND last_seen_at <= expires_at AND expires_at <= absolute_expires_at),
    FOREIGN KEY(user_id) REFERENCES users (id),
    UNIQUE (token_hash)
);
CREATE INDEX ix_auth_sessions_expires_at ON auth_sessions (expires_at);
CREATE INDEX ix_sessions_owner ON auth_sessions (user_id, revoked_at);

CREATE TABLE categories (
    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
    name VARCHAR(100) NOT NULL,
    kind VARCHAR(10) NOT NULL,
    is_archived BOOLEAN NOT NULL,
    sort_order INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    CHECK (kind IN ('income', 'expense')),
    UNIQUE (user_id, id),
    FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE TABLE credit_cards (
    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
    name VARCHAR(100) NOT NULL,
    closing_day INTEGER NOT NULL,
    due_day INTEGER NOT NULL,
    limit_minor BIGINT,
    is_archived BOOLEAN NOT NULL,
    user_id INTEGER NOT NULL,
    CHECK (closing_day BETWEEN 1 AND 31 AND due_day BETWEEN 1 AND 31),
    CHECK (limit_minor > 0),
    UNIQUE (user_id, id),
    FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE TABLE password_reset_tokens (
    id VARCHAR NOT NULL,
    user_id INTEGER NOT NULL,
    issued_by_user_id INTEGER NOT NULL,
    token_hash BLOB NOT NULL,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    used_at INTEGER,
    revoked_at INTEGER,
    PRIMARY KEY (id),
    CHECK (expires_at > created_at),
    CHECK (used_at IS NULL OR (revoked_at IS NULL AND used_at < expires_at)),
    FOREIGN KEY(user_id) REFERENCES users (id),
    FOREIGN KEY(issued_by_user_id) REFERENCES users (id),
    UNIQUE (token_hash)
);
CREATE INDEX ix_password_reset_tokens_expires_at ON password_reset_tokens (expires_at);
CREATE INDEX ix_password_reset_tokens_user_id ON password_reset_tokens (user_id);

CREATE TABLE user_invitations (
    id VARCHAR NOT NULL,
    email VARCHAR NOT NULL,
    normalized_email VARCHAR NOT NULL,
    token_hash BLOB NOT NULL,
    invited_by_user_id INTEGER NOT NULL,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    accepted_at INTEGER,
    revoked_at INTEGER,
    accepted_by_user_id INTEGER,
    PRIMARY KEY (id),
    CHECK (expires_at > created_at),
    CHECK ((accepted_at IS NULL) = (accepted_by_user_id IS NULL)),
    CHECK (accepted_at IS NULL OR (revoked_at IS NULL AND accepted_at < expires_at)),
    UNIQUE (token_hash),
    FOREIGN KEY(invited_by_user_id) REFERENCES users (id),
    FOREIGN KEY(accepted_by_user_id) REFERENCES users (id)
);
CREATE INDEX ix_user_invitations_expires_at ON user_invitations (expires_at);
CREATE UNIQUE INDEX uq_pending_email ON user_invitations (normalized_email) WHERE accepted_at IS NULL AND revoked_at IS NULL;

CREATE TABLE user_settings (
    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
    onboarding VARCHAR NOT NULL,
    locale VARCHAR NOT NULL,
    currency VARCHAR NOT NULL,
    timezone VARCHAR NOT NULL,
    income_day_mode VARCHAR NOT NULL,
    main_income_day INTEGER,
    main_income_amount_minor INTEGER,
    main_income_name VARCHAR(100),
    main_income_variable BOOLEAN NOT NULL,
    user_id INTEGER NOT NULL,
    UNIQUE (user_id),
    CHECK (main_income_day IS NULL OR main_income_day BETWEEN 1 AND 31),
    CHECK (main_income_amount_minor IS NULL OR main_income_amount_minor >= 0),
    FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE TABLE credit_card_invoices (
    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
    card_id INTEGER NOT NULL,
    cycle DATE NOT NULL,
    closing_date DATE NOT NULL,
    due_date DATE NOT NULL,
    user_id INTEGER NOT NULL,
    UNIQUE (card_id, cycle),
    CHECK (due_date > closing_date),
    UNIQUE (user_id, id),
    UNIQUE (user_id, card_id, id),
    FOREIGN KEY(user_id, card_id) REFERENCES credit_cards (user_id, id),
    FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_credit_card_invoices_due_date ON credit_card_invoices (due_date);
CREATE INDEX ix_credit_card_invoices_owner_due_date ON credit_card_invoices (user_id, due_date);

CREATE TABLE installment_plans (
    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
    card_id INTEGER NOT NULL,
    description VARCHAR(200) NOT NULL,
    purchase_date DATE NOT NULL,
    amount_minor BIGINT NOT NULL,
    category_id INTEGER,
    installment_count INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    CHECK (amount_minor > 0 AND installment_count BETWEEN 1 AND 120),
    UNIQUE (user_id, id),
    UNIQUE (user_id, card_id, id),
    FOREIGN KEY(user_id, card_id) REFERENCES credit_cards (user_id, id),
    FOREIGN KEY(user_id, category_id) REFERENCES categories (user_id, id),
    FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_installment_plans_card_id ON installment_plans (card_id);
CREATE INDEX ix_installment_plans_category_id ON installment_plans (category_id);
CREATE INDEX ix_installment_plans_owner_card_id ON installment_plans (user_id, card_id);
CREATE INDEX ix_installment_plans_owner_category_id ON installment_plans (user_id, category_id);
CREATE INDEX ix_installment_plans_owner_purchase_date ON installment_plans (user_id, purchase_date);
CREATE INDEX ix_installment_plans_purchase_date ON installment_plans (purchase_date);

CREATE TABLE recurring_rules (
    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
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
    user_id INTEGER NOT NULL,
    CHECK ((payment_method = 'credit' AND card_id IS NOT NULL AND account_id IS NULL AND kind = 'expense') OR (payment_method != 'credit' AND account_id IS NOT NULL AND card_id IS NULL)),
    UNIQUE (user_id, id),
    FOREIGN KEY(user_id, account_id) REFERENCES accounts (user_id, id),
    FOREIGN KEY(user_id, card_id) REFERENCES credit_cards (user_id, id),
    FOREIGN KEY(user_id, category_id) REFERENCES categories (user_id, id),
    FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_recurring_rules_account_id ON recurring_rules (account_id);
CREATE INDEX ix_recurring_rules_card_id ON recurring_rules (card_id);
CREATE INDEX ix_recurring_rules_category_id ON recurring_rules (category_id);
CREATE INDEX ix_recurring_rules_owner_account_id ON recurring_rules (user_id, account_id);
CREATE INDEX ix_recurring_rules_owner_card_id ON recurring_rules (user_id, card_id);
CREATE INDEX ix_recurring_rules_owner_category_id ON recurring_rules (user_id, category_id);
CREATE INDEX ix_recurring_rules_owner_state ON recurring_rules (user_id, state);
CREATE INDEX ix_recurring_rules_state ON recurring_rules (state);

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
    user_id INTEGER NOT NULL,
    PRIMARY KEY (id),
    UNIQUE (user_id, id),
    FOREIGN KEY(user_id, account_id) REFERENCES accounts (user_id, id),
    FOREIGN KEY(user_id, destination_account_id) REFERENCES accounts (user_id, id),
    FOREIGN KEY(user_id, category_id) REFERENCES categories (user_id, id),
    FOREIGN KEY(user_id) REFERENCES users (id),
    CHECK (amount_minor > 0),
    CHECK (currency = 'BRL'),
    CHECK (kind IN ('income','expense','investment_contribution','investment_withdrawal','transfer')),
    CHECK (status IN ('planned','pending','settled','cancelled')),
    CHECK ((status = 'settled') = (settlement_date IS NOT NULL)),
    CHECK ((kind = 'transfer' AND destination_account_id IS NOT NULL AND destination_account_id != account_id AND category_id IS NULL) OR (kind != 'transfer' AND destination_account_id IS NULL)),
    CHECK (kind NOT IN ('investment_contribution','investment_withdrawal') OR category_id IS NULL),
    CHECK (payment_method IN ('pix','debit','cash','boleto','bank_transfer','other'))
);
CREATE INDEX ix_transactions_account_id ON transactions (account_id);
CREATE INDEX ix_transactions_category_id ON transactions (category_id);
CREATE INDEX ix_transactions_destination_account_id ON transactions (destination_account_id);
CREATE INDEX ix_transactions_due_date ON transactions (due_date);
CREATE INDEX ix_transactions_owner_account_id ON transactions (user_id, account_id);
CREATE INDEX ix_transactions_owner_category_id ON transactions (user_id, category_id);
CREATE INDEX ix_transactions_owner_destination_account_id ON transactions (user_id, destination_account_id);
CREATE INDEX ix_transactions_owner_due_date ON transactions (user_id, due_date);
CREATE INDEX ix_transactions_owner_settlement_date ON transactions (user_id, settlement_date);
CREATE INDEX ix_transactions_owner_status ON transactions (user_id, status);
CREATE INDEX ix_transactions_owner_transaction_date ON transactions (user_id, transaction_date);
CREATE INDEX ix_transactions_settlement_date ON transactions (settlement_date);
CREATE INDEX ix_transactions_status ON transactions (status);
CREATE INDEX ix_transactions_transaction_date ON transactions (transaction_date);

CREATE TABLE card_installments (
    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
    plan_id INTEGER NOT NULL,
    invoice_id INTEGER NOT NULL,
    number INTEGER NOT NULL,
    amount_minor BIGINT NOT NULL,
    cancelled BOOLEAN NOT NULL,
    card_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    UNIQUE (plan_id, number),
    CHECK (amount_minor > 0 AND number > 0),
    UNIQUE (user_id, id),
    UNIQUE (user_id, invoice_id, id),
    FOREIGN KEY(user_id, card_id, plan_id) REFERENCES installment_plans (user_id, card_id, id),
    FOREIGN KEY(user_id, card_id, invoice_id) REFERENCES credit_card_invoices (user_id, card_id, id),
    FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_card_installments_invoice_id ON card_installments (invoice_id);
CREATE INDEX ix_card_installments_owner_invoice_id ON card_installments (user_id, invoice_id);

CREATE TABLE credit_card_invoice_payments (
    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER NOT NULL,
    account_id INTEGER NOT NULL,
    amount_minor BIGINT NOT NULL,
    paid_date DATE NOT NULL,
    user_id INTEGER NOT NULL,
    CHECK (amount_minor > 0),
    UNIQUE (user_id, id),
    UNIQUE (user_id, invoice_id, id),
    FOREIGN KEY(user_id, invoice_id) REFERENCES credit_card_invoices (user_id, id),
    FOREIGN KEY(user_id, account_id) REFERENCES accounts (user_id, id),
    FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_credit_card_invoice_payments_account_id ON credit_card_invoice_payments (account_id);
CREATE INDEX ix_credit_card_invoice_payments_invoice_id ON credit_card_invoice_payments (invoice_id);
CREATE INDEX ix_credit_card_invoice_payments_owner_account_id ON credit_card_invoice_payments (user_id, account_id);
CREATE INDEX ix_credit_card_invoice_payments_owner_invoice_id ON credit_card_invoice_payments (user_id, invoice_id);
CREATE INDEX ix_credit_card_invoice_payments_owner_paid_date ON credit_card_invoice_payments (user_id, paid_date);
CREATE INDEX ix_credit_card_invoice_payments_paid_date ON credit_card_invoice_payments (paid_date);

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
    legacy_transaction_ids VARCHAR,
    user_id INTEGER NOT NULL,
    PRIMARY KEY (id),
    CHECK (horizon_months IN (3, 6, 12)),
    CHECK (amount_minor > 0 AND down_payment_minor >= 0 AND down_payment_minor < amount_minor),
    CHECK (installment_count BETWEEN 1 AND 120),
    CHECK (alert_threshold_minor >= 0),
    UNIQUE (user_id, id),
    FOREIGN KEY(user_id, account_id) REFERENCES accounts (user_id, id),
    FOREIGN KEY(user_id, card_id) REFERENCES credit_cards (user_id, id),
    FOREIGN KEY(user_id, card_id, converted_plan_id) REFERENCES installment_plans (user_id, card_id, id),
    CHECK (converted_plan_id IS NULL OR card_id IS NOT NULL),
    FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE TABLE recurring_occurrences (
    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
    rule_id INTEGER NOT NULL,
    scheduled_date DATE NOT NULL,
    transaction_id INTEGER,
    plan_id INTEGER,
    state VARCHAR(10) NOT NULL,
    user_id INTEGER NOT NULL,
    UNIQUE (rule_id, scheduled_date),
    CHECK (transaction_id IS NULL OR plan_id IS NULL),
    UNIQUE (user_id, id),
    FOREIGN KEY(user_id, rule_id) REFERENCES recurring_rules (user_id, id),
    FOREIGN KEY(user_id, transaction_id) REFERENCES transactions (user_id, id),
    FOREIGN KEY(user_id, plan_id) REFERENCES installment_plans (user_id, id),
    UNIQUE (transaction_id),
    UNIQUE (plan_id),
    FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_recurring_occurrences_owner_scheduled_date ON recurring_occurrences (user_id, scheduled_date);
CREATE INDEX ix_recurring_occurrences_scheduled_date ON recurring_occurrences (scheduled_date);

CREATE TABLE invoice_payment_allocations (
    payment_id INTEGER NOT NULL,
    installment_id INTEGER NOT NULL,
    amount_minor BIGINT NOT NULL,
    invoice_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    PRIMARY KEY (payment_id, installment_id),
    CHECK (amount_minor > 0),
    FOREIGN KEY(user_id, invoice_id, payment_id) REFERENCES credit_card_invoice_payments (user_id, invoice_id, id),
    FOREIGN KEY(user_id, invoice_id, installment_id) REFERENCES card_installments (user_id, invoice_id, id),
    FOREIGN KEY(user_id) REFERENCES users (id)
);
CREATE INDEX ix_invoice_payment_allocations_installment_id ON invoice_payment_allocations (installment_id);
CREATE INDEX ix_invoice_payment_allocations_owner_installment_id ON invoice_payment_allocations (user_id, installment_id);

CREATE TABLE planning_conversion_transactions (
    scenario_id INTEGER NOT NULL,
    position INTEGER NOT NULL,
    historical_transaction_id INTEGER NOT NULL,
    transaction_id INTEGER,
    user_id INTEGER NOT NULL,
    PRIMARY KEY (scenario_id, position),
    FOREIGN KEY(user_id, scenario_id) REFERENCES planning_scenarios (user_id, id) ON DELETE CASCADE,
    FOREIGN KEY(user_id, transaction_id) REFERENCES transactions (user_id, id),
    CHECK (position >= 0),
    CHECK (historical_transaction_id BETWEEN 1 AND 9007199254740991),
    CHECK (transaction_id IS NULL OR transaction_id = historical_transaction_id),
    UNIQUE (historical_transaction_id),
    FOREIGN KEY(user_id) REFERENCES users (id)
);

CREATE TRIGGER detach_transaction BEFORE DELETE ON transactions
BEGIN
    UPDATE recurring_occurrences SET transaction_id = NULL, state = 'cancelled'
      WHERE user_id = OLD.user_id AND transaction_id = OLD.id;
    UPDATE planning_conversion_transactions SET transaction_id = NULL
      WHERE user_id = OLD.user_id AND transaction_id = OLD.id;
END;

CREATE TRIGGER freeze_receipt BEFORE UPDATE ON planning_conversion_transactions
WHEN NEW.scenario_id IS NOT OLD.scenario_id OR NEW.position IS NOT OLD.position
  OR NEW.historical_transaction_id IS NOT OLD.historical_transaction_id
  OR (NEW.transaction_id IS NOT OLD.transaction_id AND NEW.transaction_id IS NOT NULL)
BEGIN
    SELECT RAISE(ABORT, 'Recibo imutável');
END;

CREATE TRIGGER require_live_receipt BEFORE INSERT ON planning_conversion_transactions
WHEN NEW.transaction_id IS NULL
BEGIN
    SELECT RAISE(ABORT, 'Lançamento obrigatório');
END;

CREATE TRIGGER freeze_legacy_receipt BEFORE UPDATE OF legacy_transaction_ids ON planning_scenarios
WHEN NEW.legacy_transaction_ids IS NOT OLD.legacy_transaction_ids
BEGIN
    SELECT RAISE(ABORT, 'Histórico imutável');
END;

CREATE TRIGGER reject_legacy_receipt BEFORE INSERT ON planning_scenarios
WHEN NEW.legacy_transaction_ids IS NOT NULL
BEGIN
    SELECT RAISE(ABORT, 'Recibo legado exclusivo da migração');
END;

CREATE TRIGGER monotonic_counter BEFORE UPDATE ON financial_id_counters
WHEN NEW.entity IS NOT OLD.entity OR NEW.last_id < OLD.last_id
BEGIN
    SELECT RAISE(ABORT, 'Contador financeiro inválido');
END;

CREATE TRIGGER preserve_counter BEFORE DELETE ON financial_id_counters
BEGIN
    SELECT RAISE(ABORT, 'Contador financeiro obrigatório');
END;
