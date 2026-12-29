import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import { formatMoney, parseMoney } from "@/lib/money";
import { App } from "./App";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
const settings = {
  onboarding: "new",
  locale: "pt-BR",
  currency: "BRL",
  timezone: "America/Sao_Paulo",
  income_day_mode: "unset",
  main_income_day: null,
  main_income_amount_minor: null,
  main_income_name: null,
  main_income_variable: false,
};

function renderApp() {
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <App
          person={{
            id: 1,
            display_name: "Pessoa teste",
            email: "person@example.org",
            role: "user",
          }}
        />
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

test("valida dinheiro brasileiro sem arredondamento binário", () => {
  expect(parseMoney("1.234,56")).toBe(123456);
  expect(parseMoney("0,01")).toBe(1);
  expect(parseMoney("")).toBeNull();
  expect(() => parseMoney("1,234")).toThrow();
  expect(() => parseMoney("90071992547409,92")).toThrow();
  expect(formatMoney("900719925474099123")).toBe("R$ 9.007.199.254.740.991,23");
  expect(formatMoney("-1")).toBe("-R$ 0,01");
});

test("onboarding permite pular", async () => {
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce({ ok: true, json: async () => settings })
    .mockResolvedValueOnce({
      ok: true,
      json: async () => ({ csrf_token: "synthetic" }),
    })
    .mockResolvedValueOnce({
      ok: true,
      json: async () => ({ ...settings, onboarding: "skipped" }),
    });
  vi.stubGlobal("fetch", fetcher);
  renderApp();
  fireEvent.click(
    await screen.findByRole("button", { name: "Configurar depois" }),
  );
  expect(
    await screen.findByRole("heading", { name: "Visão geral" }),
  ).toBeTruthy();
  expect(fetcher.mock.calls[1][0]).toBe("/api/v1/auth/csrf");
  expect(fetcher.mock.calls[2][1].headers.get("X-CSRF-Token")).toBe(
    "synthetic",
  );
  expect(JSON.parse(fetcher.mock.calls[2][1].body).onboarding).toBe("skipped");
});

test("onboarding rejeita dia fora de 1 a 31", async () => {
  const fetcher = vi
    .fn()
    .mockResolvedValue({ ok: true, json: async () => settings });
  vi.stubGlobal("fetch", fetcher);
  renderApp();
  fireEvent.click(
    await screen.findByRole("radio", {
      name: /^Tenho um dia fixo$/,
    }),
  );
  fireEvent.change(screen.getByLabelText("Dia de recebimento"), {
    target: { value: "32" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Continuar" }));
  expect(await screen.findByText("Informe um dia entre 1 e 31.")).toBeTruthy();
  expect(fetcher).toHaveBeenCalledTimes(1);
});

test("mostra erro recuperável ao carregar preferências", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("offline")));
  renderApp();
  expect(
    await screen.findByText("Não foi possível carregar suas configurações."),
  ).toBeTruthy();
  expect(screen.getByRole("button", { name: "Tentar novamente" })).toBeTruthy();
});
