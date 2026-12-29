import csv
from pathlib import Path

import pytest
from webdriver import Browser, wait_for


@pytest.fixture(autouse=True)
def authenticated_browser(browser: Browser, login_credentials: tuple[str, str]) -> None:
    browser.visit("/")
    login(browser, *login_credentials)


def login(browser: Browser, email: str, password: str) -> None:
    browser.see("Esqueci minha senha")
    browser.fill("#email", email)
    browser.fill("#password-password", password)
    browser.button("Entrar")
    browser.see("Minha conta")


def skip_setup(browser: Browser) -> None:
    browser.visit("/")
    browser.see("Configurar depois")
    browser.button("Configurar depois")
    browser.see("Visão geral")


def seed_account(browser: Browser) -> int:
    return browser.api(
        "/accounts",
        {
            "name": "Conta sintética",
            "kind": "cash",
            "opening_balance_minor": 100000,
            "opening_balance_date": "2020-01-01",
        },
    )["id"]


def test_register_edit_and_inspect_consumption_by_keyboard(browser: Browser) -> None:
    skip_setup(browser)
    account = seed_account(browser)
    browser.visit("/transacoes")
    browser.see("Adicionar lançamento")
    browser.press("\ue004")
    assert (
        browser.js("return document.activeElement.textContent.trim()")
        == "Pular para o conteúdo"
    )
    browser.press("\ue007")
    assert browser.js("return document.activeElement.id") == "conteudo"

    browser.click('main a[href="/transacoes#new-transaction"]')
    browser.see("Adicionar lançamento")
    browser.fill("#tx-description", "Mercado sintético")
    browser.fill("#tx-amount", "25,45")
    browser.choose("#tx-account", str(account))
    browser.button("Salvar despesa")
    browser.see("Lançamento salvo.")

    browser.button("Ver lista de lançamentos")
    browser.fill("#search", "Mercado")
    browser.see("Mercado sintético")
    browser.button("Editar")
    assert browser.js("return document.activeElement.id") == "tx-description"
    browser.fill("#tx-amount", "26,45")
    browser.button("Salvar alterações")
    browser.see("R$ 26,45")
    assert browser.js("return document.querySelector('#search').value") == "Mercado"

    browser.click('nav a[href="/"]')
    browser.see("R$ 26,45")
    assert browser.js("""
        const button = Array.from(document.querySelectorAll('.metric-button')).find(item => item.textContent.startsWith('Despesas de consumo'));
        button?.focus();
        return !!button;
    """)
    browser.press("\ue007")
    assert browser.js("return document.activeElement.id") == "detail-title"
    browser.see("Mercado sintético")
    browser.press("\ue004")
    browser.press("\ue007")
    assert browser.js(
        "return document.activeElement.textContent.startsWith('Despesas de consumo')"
    )

    browser.open_mobile("/transacoes")
    browser.see("Mercado sintético")
    browser.assert_mobile_width()
    browser.js("document.querySelector('main a[href$=\"#new-transaction\"]').focus()")
    browser.press("\ue007")
    browser.see("Salvar despesa")
    browser.assert_mobile_width()


def test_compare_and_convert_purchase_in_production_frontend(browser: Browser) -> None:
    skip_setup(browser)
    account = seed_account(browser)
    browser.click('nav a[href="/planejamento"]')
    browser.see("Saldo de partida R$ 1.000,00")
    browser.choose(".planning-form select", "6")
    wait_for(
        lambda: browser.js(
            "return document.querySelectorAll('table tbody tr').length === 6"
        ),
        "seis meses",
    )

    browser.fill('input[name="description"]', "Compra sintética")
    browser.fill('input[name="amount"]', "100,00")
    browser.choose('select[name="account"]', str(account))
    browser.button("Simular compra")
    browser.see("R$ 900,00")
    assert browser.js("return document.activeElement.id") == "planning-result"
    assert browser.api("/transactions")["items"] == []

    # Save the first hypothesis and compare it with an installment purchase.
    browser.button("Salvar cenário")
    browser.see("Cenário salvo.")
    stored = browser.api("/planning/scenarios")[0]
    browser.fill('input[name="description"]', "Compra parcelada sintética")
    browser.click(
        '//label[contains(normalize-space(.),"Forma de pagamento")]/select/option[@value="true"]',
        "xpath",
    )
    browser.fill('input[name="count"]', "3")
    browser.choose('select[name="comparison"]', str(stored["id"]))
    browser.button("Simular compra")
    browser.see("Calendário estimado · Compra parcelada sintética")
    browser.see("Calendário estimado · Compra sintética")
    browser.see("R$ 33,34")
    assert browser.api("/transactions")["items"] == []

    browser.button("Abrir Compra sintética")
    browser.see("Transformar em lançamento")
    browser.button("Transformar em lançamento")
    assert browser.api("/transactions")["items"] == []
    browser.button("Confirmar lançamento real")
    browser.see("Lançamento criado para Compra sintética.")
    records = browser.api("/transactions")["items"]
    assert len(records) == 1
    assert records[0]["status"] == "pending"
    assert records[0]["amount_minor"] == 10000

    browser.open_mobile("/planejamento")
    browser.see("Saldo de partida R$ 1.000,00")
    browser.assert_mobile_width()


def test_download_csv_and_deny_sqlite_and_review_settings_on_mobile(
    browser: Browser,
    downloads: Path,
) -> None:
    skip_setup(browser)
    account = seed_account(browser)
    browser.api(
        "/transactions",
        {
            "description": "Café sintético",
            "amount_minor": 1234,
            "transaction_date": "2025-01-01",
            "kind": "expense",
            "account_id": account,
            "payment_method": "pix",
            "status": "pending",
        },
    )
    browser.visit("/configuracoes#dados")
    browser.see("Exportação financeira")
    browser.button("Baixar transações em CSV")
    csv_file = wait_for(lambda: next(downloads.glob("*.csv"), None), "download CSV")
    with csv_file.open(encoding="utf-8-sig", newline="") as stream:
        row = next(csv.DictReader(stream, delimiter=";"))
    assert row["descricao"] == "Café sintético"
    assert row["valor_centavos"] == "1234"

    assert not browser.js(
        "return document.querySelector('a[href^=\"/api/v1/backups/\"]')"
    )
    assert (
        browser.js("return fetch('/api/v1/backups/example.sqlite3').then(r=>r.status)")
        == 404
    )

    browser.open_mobile("/configuracoes")
    browser.see("Exportação financeira")
    browser.assert_mobile_width()


def test_card_payment_and_recurring_confirmation_are_recorded_once(
    browser: Browser,
) -> None:
    skip_setup(browser)
    account = seed_account(browser)
    browser.click('nav a[href="/cartoes"]')
    browser.see("Cadastrar cartão")
    browser.fill('input[name="name"]', "Cartão sintético")
    browser.button("Salvar cartão")
    browser.see("Cartão salvo.")
    card = browser.api("/credit/cards")[0]["id"]

    browser.click('a[href="/transacoes?modo=credito#new-transaction"]')
    browser.see("Registrar compra")
    browser.choose('select[name="card"]', str(card))
    browser.fill('input[name="description"]', "Compra parcelada sintética")
    browser.fill('input[name="amount"]', "60,00")
    browser.fill('input[name="installments"]', "2")
    browser.button("Registrar compra")
    browser.see("Compra registrada.")
    browser.click('nav a[href="/cartoes"]')
    browser.see("R$ 30,00")
    browser.click(".invoice-details summary")
    browser.button("Registrar pagamento")
    browser.choose('select[name="account"]', str(account))
    browser.fill('input[name="amount"]', "10,00")
    browser.button("Confirmar pagamento")
    browser.see("Pagamento registrado.")
    assert browser.api("/transactions")["items"] == []
    assert browser.api("/credit/invoices")[0]["outstanding_minor"] == "2000"
    assert browser.api("/accounts")[0]["balance_minor"] == "99000"

    browser.click('nav a[href="/recorrencias"]')
    browser.see("Nova regra de recorrência")
    browser.fill('input[name="description"]', "Assinatura sintética")
    browser.fill('input[name="amount"]', "5,00")
    browser.choose('select[name="account"]', str(account))
    browser.button("Nova assinatura")
    assert browser.js(
        'return document.querySelector("input[name=subscription]").checked'
    )

    browser.button("Salvar regra")
    browser.see("R$ 60,00/ano")
    browser.button("Confirmar lançamento")
    browser.button("Marcar como pago")
    browser.see("Ocorrência confirmada.")
    transactions = browser.api("/transactions")["items"]
    assert len(transactions) == 1
    assert transactions[0]["description"] == "Assinatura sintética"
    assert browser.api("/accounts")[0]["balance_minor"] == "98500"


def test_quick_entry_category_creation_and_credit_search(browser: Browser) -> None:
    skip_setup(browser)
    account = seed_account(browser)
    browser.visit("/transacoes")
    browser.see("Seus lançamentos")
    assert browser.js("return !document.querySelector('#new-transaction')")
    browser.click('main a[href="/transacoes#new-transaction"]')
    wait_for(
        lambda: (
            browser.js("return document.querySelector('#tx-account')?.value")
            == str(account)
        ),
        "conta única pré-selecionada",
    )
    assert browser.js("return document.activeElement.id") == "tx-amount"
    browser.fill("#tx-description", "Curso sintético")
    browser.fill("#tx-amount", "12,34")
    browser.choose("#tx-method", "debit")
    browser.button("Criar categoria")
    browser.fill("#new-category-name", "Cursos sintéticos")
    browser.button("Salvar categoria")
    wait_for(
        lambda: (
            browser.js(
                "return document.querySelector('#tx-category')?.selectedOptions[0]?.textContent"
            )
            == "Cursos sintéticos"
        ),
        "categoria selecionada",
    )
    assert (
        browser.js("return document.querySelector('#tx-description').value")
        == "Curso sintético"
    )
    assert browser.js("return document.querySelector('#tx-amount').value") == "12,34"
    browser.button("Salvar despesa")
    browser.see("Lançamento salvo.")
    assert browser.js("return document.querySelector('#tx-account').value") == str(
        account
    )
    assert browser.js("return document.querySelector('#tx-method').value") == "debit"
    assert browser.js("return document.querySelector('#tx-category').value") == ""
    assert browser.api("/transactions")["items"][0]["category_id"] is not None

    card = browser.api(
        "/credit/cards", {"name": "Cartão sintético", "closing_day": 25, "due_day": 5}
    )["id"]
    reference = browser.api("/planning/projection")["reference_date"]
    browser.api(
        "/credit/purchases",
        {
            "description": "Livro sintético no cartão",
            "amount_minor": 4500,
            "purchase_date": reference,
            "card_id": card,
        },
    )
    browser.button("Ver lista de lançamentos")
    browser.fill("#search", "Livro sintético")
    browser.see("Livro sintético no cartão")
    browser.click('.credit-search a[href^="/cartoes?fatura="]')
    browser.see("Livro sintético no cartão")
    assert browser.js("return document.activeElement.tagName") == "SUMMARY"
    assert browser.js("return document.activeElement.parentElement.open")
    browser.api(
        "/accounts",
        {
            "name": "Segunda conta sintética",
            "kind": "cash",
            "opening_balance_minor": 0,
            "opening_balance_date": "2020-01-01",
        },
    )
    browser.visit("/transacoes#new-transaction")
    browser.see("Salvar despesa")
    assert browser.js("return document.querySelector('#tx-account').value") == ""


def test_dashboard_priorities_and_annual_analysis_on_mobile(browser: Browser) -> None:
    skip_setup(browser)
    account = seed_account(browser)
    reference = browser.api("/planning/projection")["reference_date"]
    browser.api(
        "/transactions",
        {
            "description": "Gasto sintético",
            "amount_minor": 2500,
            "transaction_date": reference,
            "settlement_date": reference,
            "kind": "expense",
            "account_id": account,
            "payment_method": "pix",
            "status": "settled",
        },
    )
    browser.visit("/")
    browser.see("R$ 25,00")
    assert (
        browser.js("return document.querySelectorAll('.primary-metrics button').length")
        == 4
    )
    assert not browser.js("return document.querySelector('.dashboard-breakdown').open")
    browser.click(".dashboard-breakdown summary")
    browser.see("Pagamentos de faturas")
    browser.click(".dashboard-breakdown summary")
    browser.choose("#dashboard-view", "annual")
    browser.see("Evolução mensal")
    assert browser.js(
        "return document.getElementById('evolucao').offsetTop < document.getElementById('categorias').offsetTop"
    )
    browser.open_mobile("/")
    browser.see("R$ 25,00")
    browser.assert_mobile_width()
    assert browser.js("return document.getElementById('categorias').offsetTop < 1500")
    browser.click('a[href="#metodos"]')
    assert browser.js("return location.hash") == "#metodos"
    browser.see("PIX")


def test_edit_credit_purchase_and_preserve_payment_history(browser: Browser) -> None:
    skip_setup(browser)
    card = browser.api(
        "/credit/cards",
        {"name": "Synthetic correction", "closing_day": 20, "due_day": 28},
    )["id"]
    purchase = browser.api(
        "/credit/purchases",
        {
            "card_id": card,
            "description": "Synthetic correction",
            "amount_minor": 40329,
            "purchase_date": "2024-02-10",
            "installment_count": 5,
        },
    )["id"]
    before = browser.api("/credit/invoices")
    browser.visit("/cartoes")
    browser.see("Vencida")
    browser.click(".invoice-details summary")
    browser.button("Editar compra")
    browser.see("Revisar edição da compra")
    browser.fill(
        'section[aria-label="Editar compra no crédito"] input[name="amount"]', "403,17"
    )
    browser.button("Revisar edição da compra")
    browser.see("Confirmar edição da compra")
    browser.see("Total de")
    browser.button("Confirmar edição da compra")
    wait_for(
        lambda: browser.api(f"/credit/purchases/{purchase}")["amount_minor"] == 40317,
        "corrected total",
    )
    after = browser.api("/credit/invoices")
    assert sum(i["items"][0]["amount_minor"] for i in after) == 40317
    assert [i["id"] for i in before] == [i["id"] for i in after]
    browser.visit("/cartoes")
    browser.see("Vencida")
    browser.click(".invoice-details summary")
    browser.button("Editar compra")
    wait_for(
        lambda: (
            browser.js(
                """return document.querySelector('section[aria-label="Editar compra no crédito"] input[name="amount"]')?.value"""
            )
            == "403,17"
        ),
        "saved edit",
    )
    account = seed_account(browser)
    browser.api(
        f"/credit/invoices/{after[0]['id']}/payments",
        {
            "account_id": account,
            "paid_date": "2024-02-10",
            "amount_minor": 10,
        },
    )
    browser.button("Revisar edição da compra")
    browser.see("Compras com parcelas pagas ou canceladas")
    assert browser.api(f"/credit/purchases/{purchase}")["amount_minor"] == 40317


def test_brand_and_income_expense_choices(browser: Browser) -> None:
    skip_setup(browser)
    seed_account(browser)
    assert (
        browser.js("return document.querySelector('.brand-icon').naturalWidth") == 256
    )
    assert (
        browser.js(
            "return document.querySelector('link[rel=icon]').getAttribute('href')"
        )
        == "/favicon.png"
    )
    assert browser.js(
        "return (async()=> (await fetch('/favicon.png')).headers.get('content-type'))()"
    ).startswith("image/png")
    browser.visit("/transacoes#new-transaction")
    browser.see("Tipo de lançamento")
    assert browser.js(
        "return document.querySelector('input[name=kind][value=expense]').checked"
    )
    browser.click('label[data-kind="income"]')
    browser.see("Salvar receita")
    browser.press("\ue012")
    browser.see("Salvar despesa")
    browser.press("\ue014")
    browser.see("Salvar receita")
    browser.fill("#tx-description", "Entrada sintética visual")
    browser.fill("#tx-amount", "12,34")
    browser.button("Salvar receita")
    browser.see("Lançamento salvo.")
    assert browser.api("/transactions")["items"][0]["kind"] == "income"
    browser.visit("/transacoes#new-transaction")
    browser.see("Tipo de lançamento")
    browser.fill("#tx-description", "Saída sintética visual")
    browser.fill("#tx-amount", "2,34")
    browser.button("Salvar despesa")
    browser.see("Lançamento salvo.")
    browser.visit("/transacoes")
    browser.see("Saída sintética visual")
    assert (
        browser.js(
            "return [...document.querySelectorAll('.transaction-title .direction-icon')].map(e=>e.textContent).sort().join('')"
        )
        == "+−"
    )
    assert browser.api("/accounts")[0]["balance_minor"] == "101000"
    assert browser.js("""
        return ["income", "expense"].map(kind => {
            const icon = document.querySelector(".transaction-title .direction-icon--" + kind);
            const style = getComputedStyle(icon);
            return [style.color, style.webkitTextStrokeColor];
        });
    """) == [
        ["rgb(108, 219, 152)", "rgb(17, 17, 17)"],
        ["rgb(242, 116, 116)", "rgb(17, 17, 17)"],
    ]
    browser.open_mobile("/transacoes#new-transaction")
    browser.see("Tipo de lançamento")
    browser.assert_mobile_width()
    browser.click('label[data-kind="income"]')
    browser.see("Salvar receita")
    assert browser.js(
        "return document.querySelector('input[name=kind][value=income]').checked"
    )
