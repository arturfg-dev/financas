"""Small Firefox WebDriver client for the local end-to-end suite."""

import json
import time
from collections.abc import Callable
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

ELEMENT = "element-6066-11e4-a52e-4f735466cecf"
opener = build_opener(ProxyHandler({}))


def request(
    url: str,
    payload: Any = None,
    *,
    method: str | None = None,
    origin: str | None = None,
) -> Any:
    headers = {"Content-Type": "application/json"}
    if origin:
        headers["Origin"] = origin
    with opener.open(
        Request(
            url,
            data=None if payload is None else json.dumps(payload).encode(),
            headers=headers,
            method=method,
        ),
        timeout=20,
    ) as response:
        return json.load(response)


def wait_for(check: Callable[[], Any], description: str) -> Any:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            if result := check():
                return result
        except URLError:
            pass
        time.sleep(0.05)
    raise AssertionError(f"Não ocorreu: {description}")


class Browser:
    def __init__(self, driver: str, app: str, configuration: dict) -> None:
        self.app = app
        reply = request(
            driver + "/session", {"capabilities": {"alwaysMatch": configuration}}
        )
        self.session = f"{driver}/session/{reply['value']['sessionId']}"

    def command(
        self, path: str, payload: Any = None, *, method: str | None = None
    ) -> Any:
        try:
            return request(self.session + path, payload, method=method)["value"]
        except HTTPError as error:
            detail = json.load(error)["value"]
            raise AssertionError(f"WebDriver {path}: {detail['message']}") from error

    def close(self) -> None:
        self.command("", method="DELETE")

    def visit(self, path: str) -> None:
        self.command("/url", {"url": self.app + path})

    def js(self, script: str, *args: Any) -> Any:
        return self.command("/execute/sync", {"script": script, "args": args})

    def see(self, label: str) -> None:
        wait_for(
            lambda: self.js(
                "return document.body?.innerText.includes(arguments[0])", label
            ),
            label,
        )

    def element(self, selector: str, using: str = "css selector") -> str:
        return self.command("/element", {"using": using, "value": selector})[ELEMENT]

    def click(self, selector: str, using: str = "css selector") -> None:
        self.command(f"/element/{self.element(selector, using)}/click", {})

    def button(self, label: str) -> None:
        self.click(
            f"//button[normalize-space(.)={json.dumps(label, ensure_ascii=False)}]",
            "xpath",
        )

    def choose(self, selector: str, value: str) -> None:
        self.click(f'{selector} > option[value="{value}"]')

    def fill(self, selector: str, value: str) -> None:
        element = self.element(selector)
        self.command(f"/element/{element}/clear", {})
        self.command(f"/element/{element}/value", {"text": value})

    def fill_date(self, selector: str, value: str) -> None:
        # HTML date controls interpret WebDriver keystrokes using the desktop locale.
        self.js(
            """
            const input = document.querySelector(arguments[0]);
            Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(input, arguments[1]);
            input.dispatchEvent(new Event('input', {bubbles: true}));
        """,
            selector,
            value,
        )

    def press(self, key: str) -> None:
        self.command(
            "/actions",
            {
                "actions": [
                    {
                        "type": "key",
                        "id": "keyboard",
                        "actions": [
                            {"type": "keyDown", "value": key},
                            {"type": "keyUp", "value": key},
                        ],
                    }
                ]
            },
        )

    def api(self, path: str, payload: Any = None, *, method: str | None = None) -> Any:
        return self.js(
            """
        const [path, data, method] = arguments;
        return (async () => {
            const headers = {"Content-Type":"application/json"};
            if (method !== "GET") {
                const csrf = await fetch("/api/v1/auth/csrf");
                headers["X-CSRF-Token"] = (await csrf.json()).csrf_token;
            }
            const response = await fetch("/api/v1"+path, {
                method, headers, body: data === null ? undefined : JSON.stringify(data)
            });
            if (!response.ok) throw Error(path+" "+response.status);
            return response.status === 204 ? null : response.json();
        })()
        """,
            path,
            payload,
            method or ("POST" if payload is not None else "GET"),
        )

    def open_mobile(self, path: str) -> None:
        # Use a top-level document. Production rejects embedding, even on the same origin.
        parent = self.command("/window")
        self.js(
            "window.open(arguments[0], 'mobile', 'popup,width=360,height=720');", path
        )
        handle = wait_for(
            lambda: next(
                (value for value in self.command("/window/handles") if value != parent),
                None,
            ),
            "janela móvel",
        )
        self.command("/window", {"handle": handle})

    def assert_mobile_width(self) -> None:
        sizes = self.js("return [innerWidth, document.documentElement.scrollWidth]")
        assert sizes == [360, 360], sizes
