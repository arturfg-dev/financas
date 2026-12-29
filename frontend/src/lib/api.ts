/** Credentials stay in HttpOnly cookies. The public session identifier pins a
 * document to one login, including when another tab changes the shared cookie. */
export type Identity = {
  id: number;
  email: string;
  display_name: string;
  role: "admin" | "user";
};
export class HttpError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}
let view: string | undefined;
let challenge: Promise<string> | undefined;
let lifetime = new AbortController();
let deadline: number | undefined;
let ended = false;
let dispose: () => void = () => {};
const channel =
  typeof window !== "undefined" &&
  typeof window.BroadcastChannel !== "undefined"
    ? new BroadcastChannel("financas:identity")
    : null;
export function onEnd(action: () => void) {
  dispose = action;
}
export function changed(note = "", broadcast = true) {
  if (ended) return;
  ended = true;
  window.clearTimeout(deadline);
  document.documentElement.dataset.locked = "";
  lifetime.abort();
  challenge = undefined;
  view = undefined;
  dispose();
  if (broadcast) channel?.postMessage("changed");
  history.replaceState(null, "", note ? "/#" + note : "/");
  window.location.reload();
}

function assertActive(signal: AbortSignal) {
  if (signal.aborted || ended || signal !== lifetime.signal)
    throw new DOMException("Sessão encerrada", "AbortError");
}

function observe(response: Response) {
  const until = Number(response.headers?.get("X-Session-Until"));
  if (!view || !until) return;
  const server = Date.parse(response.headers.get("date") ?? "") || Date.now();
  window.clearTimeout(deadline);
  deadline = window.setTimeout(
    () => changed("expirada"),
    Math.min(2_147_480_000, Math.max(0, until * 1000 - server)),
  );
}
async function failure(response: Response, path: string): Promise<never> {
  const { status } = response;
  if (
    status === 401 &&
    view &&
    !["/auth/reauthenticate", "/auth/change-password"].includes(path)
  )
    changed("expirada");
  if (status === 429) {
    const seconds = Number(response.headers.get("retry-after"));
    throw new HttpError(
      status,
      seconds > 0
        ? `Muitas tentativas. Aguarde ${seconds} s e tente novamente.`
        : "Muitas tentativas. Aguarde e tente novamente.",
    );
  }
  if (status === 401 && view) {
    await request("/auth/me", { headers: { "X-Session-Check": "passive" } });
  }
  if (status === 401)
    throw new HttpError(
      status,
      path === "/auth/login"
        ? "E-mail ou senha inválidos."
        : "Confira sua senha atual.",
    );
  const body: unknown = await response.json().catch(() => null);
  const detail =
    body && typeof body === "object" && "detail" in body ? body.detail : null;
  throw new HttpError(
    status,
    typeof detail === "string"
      ? detail
      : "Não foi possível concluir a operação. Confira os dados e tente novamente.",
  );
}

async function send(path: string, options: RequestInit = {}, blob = false) {
  const signal = lifetime.signal;
  assertActive(signal);
  const headers = new Headers(options.headers);
  if (view) headers.set("X-Session-View", view);
  if (options.body) headers.set("Content-Type", "application/json");
  if (!["GET", "HEAD"].includes((options.method ?? "GET").toUpperCase())) {
    challenge ??= request<{ csrf_token: string }>("/auth/csrf")
      .then((x) => x.csrf_token)
      .catch((error: unknown) => {
        if (signal === lifetime.signal) challenge = undefined;
        throw error;
      });
    headers.set("X-CSRF-Token", await challenge);
    assertActive(signal);
  }
  const result = await fetch("/api/v1" + path, {
    ...options,
    headers,
    credentials: "same-origin",
    cache: "no-store",
    signal,
  });
  assertActive(signal);
  if (!result.ok) {
    if (result.status === 403) challenge = undefined;
    return failure(result, path);
  }
  const serverView = result.headers?.get("X-Session-View");
  if (path === "/auth/reauthenticate") {
    if (!serverView) {
      changed("sessao");
      assertActive(signal);
    }
    challenge = undefined;
    view = serverView ?? undefined;
    lifetime.abort();
    lifetime = new AbortController();
    channel?.postMessage("changed");
  } else if (view && serverView && serverView !== view) {
    changed("sessao");
    assertActive(signal);
  }
  if (path === "/auth/me" && !view) {
    if (!serverView)
      throw new Error("Não foi possível confirmar sua identidade.");
    view = serverView;
    challenge = undefined;
  }
  observe(result);
  if (
    result.status === 204 ||
    (result.status === 201 && path === "/auth/register")
  )
    return undefined;
  const data: unknown = blob ? await result.blob() : await result.json();
  assertActive(signal);
  return data;
}
export async function request<T>(
  path: string,
  options?: RequestInit,
): Promise<T> {
  return (await send(path, options)) as T;
}
export function post<T = void>(path: string, payload?: object) {
  return request<T>(path, {
    method: "POST",
    body: payload ? JSON.stringify(payload) : undefined,
  });
}

export async function downloadCsv() {
  const file = (await send("/exports/transactions", {}, true)) as Blob;
  const href = URL.createObjectURL(file);
  const link = document.createElement("a");
  link.download = "financas-transacoes.csv";
  link.href = href;
  link.click();
  setTimeout(() => URL.revokeObjectURL(href), 1000);
}

export async function confirmPassword(password: string) {
  await post("/auth/reauthenticate", { password });
}

export function watchIdentity() {
  const verify = async () => {
    if (!view || ended || document.hidden) return;
    try {
      await request("/auth/me", { headers: { "X-Session-Check": "passive" } });
    } catch {
      changed("verificar", false);
    }
  };
  const hide = () => {
    document.documentElement.dataset.privateHidden = "";
  };
  const reveal = async () => {
    if (document.hidden) {
      hide();
      return;
    }
    await verify();
    if (!ended && !document.hidden)
      delete document.documentElement.dataset.privateHidden;
  };
  const restore = (event: PageTransitionEvent) => {
    if (event.persisted) changed("sessao", false);
  };
  const onMessage = () => changed("sessao", false);
  channel?.addEventListener("message", onMessage);
  window.addEventListener("pagehide", hide);
  window.addEventListener("pageshow", restore);
  window.addEventListener("focus", verify);
  document.addEventListener("visibilitychange", reveal);
  const interval = window.setInterval(verify, 30000);
  return () => {
    channel?.removeEventListener("message", onMessage);
    window.removeEventListener("pagehide", hide);
    window.removeEventListener("pageshow", restore);
    window.removeEventListener("focus", verify);
    document.removeEventListener("visibilitychange", reveal);
    clearInterval(interval);
  };
}
