import { Brand } from "@/components/Brand";
import { useQuery } from "@tanstack/react-query";
import { lazy, Suspense } from "react";
import {
  Link,
  NavLink,
  Route,
  Routes,
  useLocation,
  Navigate,
} from "react-router-dom";
import { Logout } from "@/features/auth/Forms";
import type { Identity } from "@/lib/api";

import { getSettings } from "@/features/settings/api";
import { SettingsForm } from "@/features/settings/SettingsForm";
import { Categories } from "@/features/categories/Categories";
import { Accounts } from "@/features/accounts/Accounts";
import { DataPortability } from "@/features/portability/DataPortability";
import { Transactions } from "@/features/transactions/Transactions";

const Administration = lazy(() =>
  import("@/features/auth/Administration").then((module) => ({
    default: module.Administration,
  })),
);
const Account = lazy(() =>
  import("@/features/auth/Account").then((module) => ({
    default: module.Account,
  })),
);
const Dashboard = lazy(() =>
  import("@/features/dashboard/Dashboard").then((module) => ({
    default: module.Dashboard,
  })),
);

const Cards = lazy(() =>
  import("@/features/credit/Cards").then((module) => ({
    default: module.Cards,
  })),
);
const Recurring = lazy(() =>
  import("@/features/recurring/Recurring").then((module) => ({
    default: module.Recurring,
  })),
);

const Planning = lazy(() =>
  import("@/features/planning/Planning").then((module) => ({
    default: module.Planning,
  })),
);

function PersonalMenu({ person }: { person: Identity }) {
  return (
    <div className="account-chip">
      <Link to="/conta" aria-label="Minha conta">
        <span className="portrait" aria-hidden="true">
          {Array.from(person.display_name)[0]}
        </span>
        <span>
          {person.display_name}
          <small>Minha conta</small>
        </span>
      </Link>
      <Logout />
    </div>
  );
}

export function App({ person }: { person: Identity }) {
  const { pathname } = useLocation();
  const identityPage = ["/conta", "/administracao"].includes(pathname);

  const settings = useQuery({
    queryKey: ["settings"],
    queryFn: getSettings,
    enabled: !identityPage,
    retry: false,
  });

  if (!identityPage) {
    if (settings.isPending)
      return (
        <main className="page">
          <PersonalMenu person={person} />
          <p role="status">Carregando suas configurações…</p>
        </main>
      );
    if (settings.isError)
      return (
        <main className="page">
          <PersonalMenu person={person} />
          <p role="alert">Não foi possível carregar suas configurações.</p>
          <button className="text-link" onClick={() => void settings.refetch()}>
            Tentar novamente
          </button>
        </main>
      );
    if (settings.data.onboarding === "new")
      return (
        <main className="page">
          <PersonalMenu person={person} />
          <SettingsForm settings={settings.data} onboarding />
        </main>
      );
  }
  return (
    <div className="app-shell">
      <a
        className="skip-link"
        href="#conteudo"
        onClick={(event) => {
          event.preventDefault();
          document.getElementById("conteudo")?.focus();
        }}
      >
        Pular para o conteúdo
      </a>
      <header className="sidebar">
        <div className="sidebar-top">
          <Link className="brand" to="/">
            <Brand />
          </Link>
          <Link className="quick-add" to="/transacoes#new-transaction">
            + Lançar
          </Link>
        </div>
        <p className="sidebar-caption">Um lugar para cuidar do seu dinheiro.</p>
        <nav aria-label="Navegação principal">
          <NavLink to="/" end>
            Visão geral
          </NavLink>
          <NavLink to="/transacoes">Transações</NavLink>
          <NavLink to="/cartoes">Cartões</NavLink>
          <NavLink to="/planejamento">Planejamento</NavLink>
          <NavLink to="/recorrencias">Recorrências</NavLink>
          <NavLink to="/configuracoes">Configurações</NavLink>
          {person.role === "admin" && (
            <NavLink to="/administracao">Administração</NavLink>
          )}
        </nav>
        <PersonalMenu person={person} />
      </header>
      <main className="content" id="conteudo" tabIndex={-1}>
        <Suspense fallback={<p role="status">Carregando conteúdo…</p>}>
          {identityPage ? (
            <Routes>
              <Route path="/conta" element={<Account person={person} />} />
              <Route
                path="/administracao"
                element={
                  person.role === "admin" ? (
                    <Administration person={person} />
                  ) : (
                    <Navigate to="/conta" replace />
                  )
                }
              />
            </Routes>
          ) : (
            settings.data && (
              <Routes>
                <Route
                  path="/"
                  element={
                    <Suspense
                      fallback={<p role="status">Carregando visão geral…</p>}
                    >
                      <Dashboard />
                    </Suspense>
                  }
                />
                <Route
                  path="/configuracoes"
                  element={
                    <section className="page">
                      <p className="eyebrow">Seu espaço</p>
                      <h1>Configurações</h1>
                      <p className="lead">
                        Ajuste suas preferências e organize suas categorias.
                      </p>
                      <SettingsForm settings={settings.data} />
                      <div id="contas">
                        <Accounts />
                      </div>
                      <Categories />
                      <DataPortability />
                    </section>
                  }
                />
                <Route
                  path="/cartoes"
                  element={
                    <Suspense
                      fallback={<p role="status">Carregando cartões…</p>}
                    >
                      <Cards />
                    </Suspense>
                  }
                />
                <Route
                  path="/recorrencias"
                  element={
                    <Suspense
                      fallback={<p role="status">Carregando recorrências…</p>}
                    >
                      <Recurring settings={settings.data} />
                    </Suspense>
                  }
                />
                <Route
                  path="/planejamento"
                  element={
                    <Suspense
                      fallback={<p role="status">Carregando planejamento…</p>}
                    >
                      <Planning />
                    </Suspense>
                  }
                />
                <Route path="/transacoes" element={<Transactions />} />
                <Route path="*" element={<Navigate replace to="/" />} />
              </Routes>
            )
          )}
        </Suspense>
      </main>
    </div>
  );
}
