import { expect, test, vi } from "vitest";

test("descarta resposta pendente, renova CSRF e fixa cada chamada na sessão atual", async () => {
  const api = await import("./api");
  const headers = (id: string) => ({ "X-Session-View": id });
  let finish!: (data: string[]) => void;
  let reading!: () => void;
  const started = new Promise<void>((resolve) => {
    reading = resolve;
  });
  const late = new Promise<string[]>((resolve) => {
    finish = resolve;
  });
  const mock = vi
    .fn()
    .mockResolvedValueOnce(
      Response.json({ id: 1 }, { headers: headers("first") }),
    )
    .mockResolvedValueOnce({
      ok: true,
      status: 200,
      headers: new Headers(headers("first")),
      json: () => {
        reading();
        return late;
      },
    })
    .mockResolvedValueOnce(Response.json({ csrf_token: "first-challenge" }))
    .mockResolvedValueOnce(
      new Response(null, { status: 204, headers: headers("second") }),
    )
    .mockResolvedValueOnce(Response.json({ csrf_token: "new-challenge" }))
    .mockResolvedValueOnce(
      new Response(null, { status: 204, headers: headers("second") }),
    );
  vi.stubGlobal("fetch", mock);
  try {
    await api.request("/auth/me");
    const delayed = api.request("/accounts");
    await started;
    await api.confirmPassword("synthetic credentials");
    finish(["late fixture"]);
    await expect(delayed).rejects.toHaveProperty("name", "AbortError");
    expect(mock.mock.calls[1][1].signal.aborted).toBe(true);
    await api.request("/transactions/15", { method: "DELETE" });
    const previous = mock.mock.calls[3][1].headers;
    const current = mock.mock.calls[5][1].headers;
    expect(previous.get("X-Session-View")).toBe("first");
    expect(previous.get("X-CSRF-Token")).toBe("first-challenge");
    expect(current.get("X-Session-View")).toBe("second");
    expect(current.get("X-CSRF-Token")).toBe("new-challenge");
    expect(current.get("Authorization")).toBeNull();
  } finally {
    vi.unstubAllGlobals();
  }
});
