"""Exercise the built React interface with two identities in one Firefox profile."""

import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from webdriver import Browser, wait_for

MEMBER = "isolated@example.org"


def sign_in(browser: Browser, email: str, password: str) -> None:
    browser.see("Esqueci minha senha")
    browser.fill("#email", email)
    browser.fill("#password-password", password)
    browser.button("Entrar")
    browser.see("Minha conta")


def sign_out(browser: Browser) -> None:
    browser.button("Sair")
    browser.see("Esqueci minha senha")
    assert browser.js("return !document.querySelector('.app-shell')")


def invite(browser: Browser, password: str) -> str:
    browser.visit("/administracao")
    browser.see("Gerencie quem")
    browser.button("Convites")
    browser.see("E-mail do familiar")
    browser.fill("#recipient", MEMBER)
    browser.button("Gerar convite")
    browser.see("Gerar link")
    browser.button("Gerar link")
    browser.see("Confirmar senha")
    browser.fill("#password-password", password)
    browser.button("Confirmar senha")
    browser.see("Gerar link")
    browser.button("Gerar link")
    browser.see("Link de uso único")
    fragment = browser.js(
        "return new URL(document.getElementById('delivery').value).hash"
    )
    assert fragment.startswith("#invite=")
    browser.button("Concluir e ocultar")
    browser.see("Pendente")
    assert browser.js("return !document.getElementById('delivery')")
    return fragment


def register(browser: Browser, fragment: str, password: str) -> None:
    browser.visit("/" + fragment)
    browser.see("E-mail do convite")
    assert browser.js("return location.hash==='' && !location.search")
    browser.fill("#invite-email", MEMBER)
    browser.button("Continuar")
    browser.see("Seu nome")
    browser.fill("#display-name", "Pessoa sintética B")
    browser.fill("#password-password", password)
    browser.fill("#password-repeat", password)
    browser.button("Criar conta")
    browser.see("Conta criada.")


def skip(browser: Browser) -> None:
    browser.see("Configurar depois")
    browser.button("Configurar depois")
    browser.see("Visão geral")


def test_switch_in_same_browser(
    tmp_path: Path, browser: Browser, login_credentials: tuple[str, str]
) -> None:
    browser.visit("/transacoes")
    browser.see("Esqueci minha senha")
    assert browser.js(
        "return !performance.getEntriesByType('resource').some(e=>/api\\/v1\\/(settings|transactions|dashboard)/.test(e.name))"
    )
    sign_in(browser, *login_credentials)
    skip(browser)
    browser.api(
        "/accounts",
        {
            "name": "Exclusivo do titular A",
            "kind": "cash",
            "opening_balance_minor": 1234500,
            "opening_balance_date": "2024-01-02",
        },
    )
    browser.visit("/configuracoes")
    browser.see("Exclusivo do titular A")
    with closing(sqlite3.connect(tmp_path / "synthetic.db")) as db, db:
        db.execute("UPDATE auth_sessions SET reauthenticated_at=NULL")
    code = invite(browser, login_credentials[1])
    sign_out(browser)
    pwd = secrets.token_urlsafe(25)
    register(browser, code, pwd)
    sign_in(browser, MEMBER, pwd)
    browser.see("Pessoa sintética B")
    assert browser.js(
        "return !document.querySelector('a[href=\\\"/administracao\\\"]')"
    )
    skip(browser)
    browser.visit("/administracao")
    browser.see("Alterar senha")
    assert browser.js(
        "return !document.body.innerText.includes('Exclusivo do titular A')"
    )
    assert browser.api("/accounts") == []
    browser.api(
        "/accounts",
        {
            "name": "Exclusivo do titular B",
            "kind": "cash",
            "opening_balance_minor": 7,
            "opening_balance_date": "2024-01-02",
        },
    )
    browser.visit("/configuracoes")
    browser.see("Exclusivo do titular B")
    assert browser.js(
        "return !document.body.innerText.includes('Exclusivo do titular A') && localStorage.length===0 && sessionStorage.length===0"
    )
    sign_out(browser)
    sign_in(browser, *login_credentials)
    browser.visit("/configuracoes")
    browser.see("Exclusivo do titular A")
    assert browser.js(
        "return !document.body.innerText.includes('Exclusivo do titular B')"
    )
    browser.visit("/administracao")
    browser.see("Recuperar senha")
    browser.button("Recuperar senha")
    browser.button("Gerar link de recuperação")
    browser.see("Link de uso único")
    reset = browser.js("return new URL(document.getElementById('delivery').value).hash")
    assert reset.startswith("#reset=")
    sign_out(browser)
    browser.visit("/" + reset)
    browser.see("Salvar nova senha")
    assert browser.js("return location.hash==='' && !location.search")
    new = secrets.token_urlsafe(24)
    browser.fill("#password-password", new)
    browser.fill("#password-repeat", new)
    browser.button("Salvar nova senha")
    browser.see("Senha atualizada.")
    sign_in(browser, MEMBER, new)
    browser.visit("/configuracoes")
    browser.see("Exclusivo do titular B")
    assert browser.js(
        "return !document.body.innerText.includes('Exclusivo do titular A')"
    )


def test_logout_in_another_tab_discards_draft(
    browser: Browser, login_credentials: tuple[str, str]
) -> None:
    browser.visit("/")
    sign_in(browser, *login_credentials)
    skip(browser)
    browser.visit("/transacoes#new-transaction")
    browser.see("Salvar despesa")
    browser.fill("#tx-description", "Rascunho financeiro A")
    browser.js("window.open('/conta', '_blank')")
    first = browser.command("/window")
    second = wait_for(
        lambda: next(
            (x for x in browser.command("/window/handles") if x != first), None
        ),
        "segunda aba",
    )
    browser.command("/window", {"handle": second})
    browser.see("Este dispositivo")
    sign_out(browser)
    browser.command("/window", {"handle": first})
    browser.see("Esqueci minha senha")
    assert browser.js(
        "return !document.querySelector('#tx-description') && !document.body.innerText.includes('Rascunho financeiro A')"
    )
    browser.command("/back", {})
    browser.see("Esqueci minha senha")
    assert browser.js("return !document.querySelector('#tx-description')")


def test_revocation_before_foreground_and_change_password(
    browser: Browser, login_credentials: tuple[str, str]
) -> None:
    browser.visit("/")
    sign_in(browser, *login_credentials)
    browser.visit("/conta")
    browser.see("Este dispositivo")
    browser.api("/auth/logout", method="POST")
    browser.js("window.dispatchEvent(new Event('focus'))")
    browser.see("Sua sessão expirou")
    sign_in(browser, *login_credentials)
    browser.visit("/conta")
    browser.see("Alterar senha")
    newer = secrets.token_urlsafe(24)
    browser.fill("#password-current", login_credentials[1])
    browser.fill("#password-password", newer)
    browser.fill("#password-repeat", newer)
    browser.button("Alterar senha")
    browser.see("Senha atualizada.")
    sign_in(browser, login_credentials[0], newer)
    browser.visit("/conta")
    browser.see("Este dispositivo")
    browser.button("Sair de todos os dispositivos")
    browser.see("Esqueci minha senha")


def test_mobile_access(browser: Browser, login_credentials: tuple[str, str]) -> None:
    browser.visit("/")
    browser.open_mobile("/conta")
    browser.see("Esqueci minha senha")
    browser.assert_mobile_width()
    sign_in(browser, *login_credentials)
    browser.visit("/conta")
    browser.see("Este dispositivo")
    browser.assert_mobile_width()
    browser.visit("/administracao")
    browser.see("Gerencie quem")
    browser.assert_mobile_width()
