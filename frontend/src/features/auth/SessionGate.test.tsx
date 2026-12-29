import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, test, vi } from "vitest";
import { SessionGate } from "./SessionGate";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
function renderGate() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <MemoryRouter initialEntries={["/administracao"]}>
      <QueryClientProvider client={client}>
        <SessionGate entry={null} />
      </QueryClientProvider>
    </MemoryRouter>,
  );
  return client;
}

test("aguarda identidade e preserva as rotas privadas diante de sessão anônima", async () => {
  let deliver!: (result: Response) => void;
  const pending = {
    promise: new Promise<Response>((resolve) => {
      deliver = resolve;
    }),
  };
  const fetcher = vi.fn().mockReturnValueOnce(pending.promise);
  vi.stubGlobal("fetch", fetcher);
  const client = renderGate();
  expect(screen.getByRole("status")).toBeTruthy();
  expect(screen.queryByRole("navigation")).toBeNull();
  expect(fetcher.mock.calls.map((call) => call[0])).toEqual([
    "/api/v1/auth/me",
  ]);
  deliver(new Response(null, { status: 401 }));
  expect(await screen.findByRole("button", { name: "Entrar" })).toBeTruthy();
  expect(screen.queryByRole("heading", { name: "Administração" })).toBeNull();
  expect(client.getQueryCache().getAll()).toHaveLength(1);
  expect(fetcher).toHaveBeenCalledTimes(1);
});

test("falha de verificação bloqueia a carteira até tentar de novo", async () => {
  const api = vi
    .fn()
    .mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValueOnce(new Response(null, { status: 401 }));
  vi.stubGlobal("fetch", api);
  renderGate();
  fireEvent.click(
    await screen.findByRole("button", { name: "Tentar novamente" }),
  );
  expect(await screen.findByRole("heading", { name: "Entrar" })).toBeTruthy();
  expect(api.mock.calls.every((call) => call[0] === "/api/v1/auth/me")).toBe(
    true,
  );
});

test("login rejeitado informa falha genérica e exibe o tempo de espera", async () => {
  const api = vi
    .fn()
    .mockResolvedValueOnce(new Response(null, { status: 401 }))
    .mockResolvedValueOnce(Response.json({ csrf_token: "synthetic" }))
    .mockResolvedValueOnce(
      Response.json({ detail: "a conta existe" }, { status: 401 }),
    )
    .mockResolvedValueOnce(
      new Response(null, { status: 429, headers: { "Retry-After": "75" } }),
    );
  vi.stubGlobal("fetch", api);
  renderGate();
  const email = await screen.findByLabelText("E-mail");
  fireEvent.change(email, { target: { value: "invalid@example.org" } });
  const password = screen.getByLabelText("Senha");
  fireEvent.change(password, { target: { value: "synthetic" } });
  fireEvent.click(screen.getByRole("button", { name: "Entrar" }));
  expect(await screen.findByText("E-mail ou senha inválidos.")).toBeTruthy();
  expect(screen.queryByText("a conta existe")).toBeNull();
  expect((password as HTMLInputElement).value).toBe("");
  fireEvent.change(password, { target: { value: "synthetic" } });
  fireEvent.click(screen.getByRole("button", { name: "Entrar" }));
  await waitFor(() =>
    expect(screen.getByRole("alert").textContent).toContain("75"),
  );
  expect(api.mock.calls.map((call) => call[0])).toEqual([
    "/api/v1/auth/me",
    "/api/v1/auth/csrf",
    "/api/v1/auth/login",
    "/api/v1/auth/login",
  ]);
});
