import { Brand } from "@/components/Brand";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type ReactNode } from "react";
import { lazy, Suspense } from "react";
import { request, HttpError, onEnd, watchIdentity } from "@/lib/api";
import type { Identity } from "@/lib/api";
import type { Entry } from "./entry";
import { Login, Logout } from "./Forms";
import { Redeem } from "./Redeem";

const App = lazy(() =>
  import("@/app/App").then((module) => ({ default: module.App })),
);

const notes: Record<string, string> = {
  "#sessao":
    "A sessão mudou em outra aba. Confira quem está conectado antes de continuar.",
  "#expirada": "Sua sessão expirou ou foi encerrada. Entre novamente.",
  "#saiu": "Você saiu do Finanças.",
  "#senha":
    "Senha atualizada. Todas as sessões foram encerradas. Entre novamente.",
  "#cadastro": "Conta criada. Entre com seu e-mail e sua senha.",
  "#verificar": "Não foi possível confirmar a sessão. Entre novamente.",
};

function Frame({ children }: { children: ReactNode }) {
  return (
    <main className="entry">
      <div className="entry-wrap">
        <div className="brand">
          <Brand />
        </div>
        <section className="entry-card">{children}</section>
      </div>
    </main>
  );
}

export function SessionGate({ entry }: { entry: Entry }) {
  const client = useQueryClient();
  const [notice] = useState(() => notes[window.location.hash] ?? "");
  const me = useQuery({
    queryKey: ["auth", "me"],
    queryFn: async () => {
      try {
        return await request<Identity>("/auth/me");
      } catch (err) {
        if (err instanceof HttpError && err.status === 401) return null;
        throw err;
      }
    },
    retry: false,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
  useEffect(() => {
    onEnd(() => client.clear());
    const stop = watchIdentity();
    if (notice) history.replaceState(null, "", "/");
    return () => {
      onEnd(() => {});
      stop();
    };
  }, [client, notice]);
  if (me.isPending)
    return (
      <Frame>
        <p role="status">Verificando acesso…</p>
      </Frame>
    );
  if (me.isError)
    return (
      <Frame>
        <h1>Acesso indisponível</h1>
        <p role="alert" className="lead">
          Não conseguimos verificar sua sessão. Confira sua conexão.
        </p>
        <button className="text-link" onClick={() => void me.refetch()}>
          Tentar novamente
        </button>
      </Frame>
    );
  if (entry) {
    if (me.data)
      return (
        <Frame>
          <h1>Há uma sessão aberta</h1>
          <p className="lead">
            Você está conectado como {me.data.display_name}. Para usar outro
            acesso, saia e abra o link novamente.
          </p>
          <Logout />
          <a className="text-link" href="/">
            Voltar ao Finanças
          </a>
        </Frame>
      );
    return (
      <Frame>
        <Redeem entry={entry} />
      </Frame>
    );
  }
  if (!me.data)
    return (
      <Frame>
        <Login notice={notice} />
      </Frame>
    );
  if (notice === notes["#sessao"])
    return (
      <Frame>
        <h1>A sessão mudou</h1>
        <p className="lead">
          Outra aba conectou {me.data.display_name}. Confira o nome antes de
          continuar.
        </p>
        <a className="text-link" href="/">
          Continuar nesta conta
        </a>
        <Logout />
      </Frame>
    );
  return (
    <Suspense
      fallback={
        <Frame>
          <p role="status">Carregando seu espaço…</p>
        </Frame>
      }
    >
      <App key={me.data.id} person={me.data} />
    </Suspense>
  );
}
