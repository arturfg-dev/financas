export type Entry =
  { kind: "invite" | "reset"; token: string } | { kind: "invalid" } | null;

// Run before the router, queries or any account-specific component.
export function takeEntry(): Entry {
  const hash = window.location.hash;
  if (!/^#(invite|reset)(=|$)/.test(hash)) return null;
  history.replaceState(null, "", "/");
  const match = /^#(invite|reset)=([A-Za-z0-9_-]{43})$/.exec(hash);
  if (!match) return { kind: "invalid" };
  return { kind: match[1] === "invite" ? "invite" : "reset", token: match[2] };
}

export function timeLabel(at: number) {
  return new Date(at * 1000).toLocaleString("pt-BR", {
    dateStyle: "short",
    timeStyle: "short",
  });
}
export function describe(error: unknown) {
  return error instanceof Error && error.name === "Error"
    ? error.message
    : "Não foi possível conectar ao Finanças. Confira sua conexão e tente novamente.";
}
