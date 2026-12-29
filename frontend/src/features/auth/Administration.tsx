import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import {
  changed,
  confirmPassword,
  HttpError,
  request,
  type Identity,
} from "@/lib/api";
import { Failure, PasswordField, emailSchema } from "./Forms";
import { timeLabel } from "./entry";
import { Audit } from "./Audit";

type Person = Identity & {
  is_active: boolean;
  created_at: number;
  last_login_at: number | null;
};
type Invitation = {
  id: string;
  email: string;
  accepted_at: number | null;
  revoked_at: number | null;
  expires_at: number;
};
type Delivery = { link: string; expires_at: number };
type Operation = {
  path: string;
  title: string;
  detail: string;
  button: string;
  email?: string;
  grant?: "reset" | "invite";
  method?: "DELETE";
  logout?: boolean;
  done: string;
};
type Message = { message: string; delivery?: Delivery; recipient?: string };
const admin = "/admin/";
const perPage = 20;
type Action = (command: Operation) => void;
const schema = z.object({ email: emailSchema });

function Invite({ select }: { select: Action }) {
  const form = useForm({ resolver: zodResolver(schema) });
  return (
    <form
      className="auth-form invite-form"
      method="post"
      noValidate
      onSubmit={form.handleSubmit(({ email }) => select(invitation(email)))}
    >
      <div>
        <label htmlFor="recipient">E-mail do familiar</label>
        <input
          type="email"
          id="recipient"
          placeholder="nome@exemplo.com"
          autoComplete="off"
          required
          {...form.register("email")}
        />
      </div>
      <Button>Gerar convite</Button>
      {form.formState.errors.email && (
        <p className="error" role="alert">
          {form.formState.errors.email.message}
        </p>
      )}
    </form>
  );
}
function invitation(email: string): Operation {
  return {
    path: "invitations",
    title: "Gerar convite",
    detail:
      "O convite vale por 48 horas. Se já houver um convite pendente para este e-mail, o link anterior perderá a validade.",
    button: "Gerar link",
    grant: "invite",
    email,
    done: "Convite criado",
  };
}

function accounts(person: Person, me: Identity, select: Action) {
  const uid = "users/" + person.id + "/";
  const self = me.id === person.id;
  const active = person.is_active;
  return (
    <>
      {active && person.role === "user" && (
        <button
          className="text-link"
          onClick={() =>
            select({
              path: uid + "password-reset",
              title: "Recuperar senha",
              email: person.email,
              grant: "reset",
              detail:
                "Confirme a identidade da pessoa por um canal conhecido. Quem recebe o link pode assumir a conta. A nova emissão cancela o link anterior e vale por 30 minutos.",
              button: "Gerar link de recuperação",
              done: "Link de recuperação criado",
            })
          }
        >
          Recuperar senha
        </button>
      )}
      {active && (
        <button
          className="text-link"
          onClick={() =>
            select({
              path: uid + "revoke-sessions",
              title: "Encerrar sessões",
              email: person.email,
              detail:
                "Todos os dispositivos desta pessoa serão desconectados agora.",
              button: "Encerrar todas as sessões",
              logout: self,
              done: "Sessões encerradas.",
            })
          }
        >
          Encerrar sessões
        </button>
      )}
      <button
        className={active ? "text-link warn" : "text-link"}
        onClick={() =>
          select({
            path: uid + (active ? "disable" : "enable"),
            title: active ? "Desativar conta" : "Reativar conta",
            email: person.email,
            detail: active
              ? "O acesso será bloqueado e as sessões serão encerradas. O histórico financeiro será preservado. É preciso manter um administrador ativo."
              : "A pessoa precisará entrar novamente. As sessões encerradas continuarão inválidas.",
            button: active ? "Desativar conta" : "Reativar conta",
            logout: self && active,
            done: active ? "Conta desativada." : "Conta reativada.",
          })
        }
      >
        {active ? "Desativar conta" : "Reativar conta"}
      </button>
    </>
  );
}

function Paging({ back, next }: { back?: () => void; next?: () => void }) {
  if (!back && !next) return null;
  return (
    <div className="actions">
      <Button variant="outline" disabled={!back} onClick={back}>
        Anterior
      </Button>
      <Button variant="outline" disabled={!next} onClick={next}>
        Próxima
      </Button>
    </div>
  );
}

function Members({ me, select }: { me: Identity; select: Action }) {
  const [pages, go] = useState([0]);
  const query = useQuery({
    queryKey: ["admin", "users", pages.at(-1)],
    queryFn: () =>
      request<Person[]>(
        admin + "users?limit=" + perPage + "&after=" + pages.at(-1),
      ),
    retry: false,
  });
  if (query.isPending) return <p role="status">Carregando usuários…</p>;
  if (query.isError)
    return (
      <>
        <Failure error={query.error} />
        <button className="text-link" onClick={() => void query.refetch()}>
          Tentar novamente
        </button>
      </>
    );
  const rows = query.data;
  return (
    <>
      {!rows.length && (
        <p className="muted">Não há mais pessoas nesta lista.</p>
      )}
      <ul className="identity-list">
        {rows.map((row) => (
          <li key={row.id}>
            <div>
              <strong>
                {row.display_name}
                {row.id === me.id ? " (você)" : ""}
              </strong>{" "}
              <span className="identity-status">
                {row.is_active ? "Ativa" : "Desativada"}
              </span>
              <p>
                {row.email} ·{" "}
                {row.role === "admin" ? "Administrador" : "Usuário"} · ID{" "}
                {row.id}
              </p>
              <p>
                {row.last_login_at
                  ? "Último acesso em " + timeLabel(row.last_login_at)
                  : "Ainda não entrou"}
              </p>
              <div className="admin-actions">{accounts(row, me, select)}</div>
            </div>
          </li>
        ))}
      </ul>
      <Paging
        back={pages.length > 1 ? () => go(pages.slice(0, -1)) : undefined}
        next={
          rows.length === perPage
            ? () => go([...pages, rows[rows.length - 1].id])
            : undefined
        }
      />
    </>
  );
}

function Invitations({ select }: { select: Action }) {
  const [offset, go] = useState(0);
  const [now, tick] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => tick(Date.now()), 10000);
    return () => clearInterval(timer);
  }, []);
  const query = useQuery({
    queryKey: ["admin", "invitations", offset],
    queryFn: () =>
      request<Invitation[]>(
        admin + `invitations?limit=${perPage}&offset=${offset}`,
      ),
    retry: false,
  });
  return (
    <>
      <p className="muted">
        Cada pessoa começa com contas, saldos e preferências próprios.
      </p>
      <Invite select={select} />
      {query.isPending ? (
        <p role="status">Consultando convites…</p>
      ) : query.isError ? (
        <>
          <Failure error={query.error} />
          <button className="text-link" onClick={() => void query.refetch()}>
            Tentar novamente
          </button>
        </>
      ) : (
        <>
          {!query.data.length && (
            <p className="muted">
              {offset ? "Não há outros convites." : "Nenhum convite emitido."}
            </p>
          )}
          <ul className="identity-list">
            {query.data.map((row) => {
              const state = row.accepted_at
                ? "Aceito"
                : row.revoked_at
                  ? "Cancelado"
                  : now >= row.expires_at * 1000
                    ? "Vencido"
                    : "Pendente";
              return (
                <li key={row.id}>
                  <div>
                    <strong>{row.email}</strong>{" "}
                    <span className="identity-status">{state}</span>
                    <p>
                      {state === "Pendente" ? "Válido até" : "Validade até"}{" "}
                      {timeLabel(row.expires_at)}
                    </p>
                  </div>
                  {!row.accepted_at && (
                    <div className="admin-actions">
                      <button
                        className="text-link"
                        onClick={() => select(invitation(row.email))}
                      >
                        Reemitir convite
                      </button>
                      {state === "Pendente" && (
                        <button
                          className="text-link warn"
                          onClick={() =>
                            select({
                              title: "Cancelar convite",
                              path: "invitations/" + encodeURIComponent(row.id),
                              method: "DELETE",
                              email: row.email,
                              detail:
                                "A pessoa não poderá mais usar o link enviado.",
                              button: "Cancelar convite",
                              done: "Convite cancelado.",
                            })
                          }
                        >
                          Cancelar convite
                        </button>
                      )}
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
          <Paging
            back={offset > 0 ? () => go(offset - perPage) : undefined}
            next={
              query.data.length === perPage
                ? () => go(offset + perPage)
                : undefined
            }
          />
        </>
      )}
    </>
  );
}

function DeliveryBox({
  result,
  close,
}: {
  result: Message;
  close: () => void;
}) {
  const [info, notify] = useState("");
  const value = result.delivery;
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    heading.current?.focus();
  }, []);
  if (!value) return null;
  return (
    <section className="delivery" aria-label="Entrega privada">
      <h2 tabIndex={-1} ref={heading}>
        {result.message}
      </h2>
      <p>
        Destinatário: <strong>{result.recipient}</strong>
      </p>
      <p>
        Válido até {timeLabel(value.expires_at)}. Compartilhe em particular. O
        link só aparece agora.
      </p>
      <label htmlFor="delivery">Link de uso único</label>
      <input
        id="delivery"
        readOnly
        autoComplete="off"
        value={value.link}
        onFocus={(event) => event.target.select()}
      />
      <div className="actions">
        <Button
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(value.link);
              notify("Link copiado.");
            } catch {
              notify("Selecione o link acima e copie manualmente.");
            }
          }}
        >
          Copiar link
        </Button>
        <Button variant="outline" onClick={close}>
          Concluir e ocultar
        </Button>
      </div>
      <p role="status">{info}</p>
    </section>
  );
}

function Confirmation({
  action,
  done,
  cancel,
}: {
  action: Operation;
  done: (result: Message) => void;
  cancel: () => void;
}) {
  const [recent, ask] = useState(false);
  const [error, fail] = useState<unknown>();
  const form = useForm<{ password: string }>();
  const ref = useRef<HTMLHeadingElement>(null);
  useEffect(() => ref.current?.focus(), []);
  return (
    <section className="section-block">
      <h2 ref={ref} tabIndex={-1}>
        {action.title}
      </h2>
      <p className="lead">
        <strong>{action.email}</strong>
      </p>
      <p className="muted">{action.detail}</p>
      <form
        className="auth-form"
        method="post"
        onSubmit={form.handleSubmit(async (fields) => {
          fail(null);
          try {
            if (recent) {
              await confirmPassword(fields.password);
              form.reset();
              ask(false);
              return;
            }
            const delivery = await request<Delivery | undefined>(
              admin + action.path,
              {
                method: action.method ?? "POST",
                body:
                  action.grant === "invite"
                    ? JSON.stringify({ email: action.email })
                    : undefined,
              },
            );
            if (action.logout) {
              changed("saiu");
              return;
            }
            done({ message: action.done, delivery, recipient: action.email });
          } catch (err) {
            if (err instanceof HttpError && err.status === 403) ask(true);
            fail(err);
          }
        })}
      >
        {recent && (
          <PasswordField
            label="Senha atual"
            field={form.register("password")}
          />
        )}
        <Failure error={error} />
        <div className="actions">
          <Button type="submit" disabled={form.formState.isSubmitting}>
            {form.formState.isSubmitting
              ? "Aguarde…"
              : recent
                ? "Confirmar senha"
                : action.button}
          </Button>
          <Button
            variant="outline"
            disabled={form.formState.isSubmitting}
            type="button"
            onClick={cancel}
          >
            Voltar
          </Button>
        </div>
      </form>
    </section>
  );
}

export function Administration({ person }: { person: Identity }) {
  const [section, show] = useState("Usuários");
  const [action, choose] = useState<Operation>();
  const [result, setResult] = useState<Message>();
  const client = useQueryClient();
  function done(value: Message) {
    choose(undefined);
    setResult(value);
    client.removeQueries({ queryKey: ["admin"] });
  }
  return (
    <section className="page identity-page">
      <p className="eyebrow">Gestão de acesso</p>
      <h1>Administração</h1>
      <p className="lead">
        Gerencie quem pode entrar. Cada pessoa vê apenas as próprias finanças.
      </p>
      {action ? (
        <Confirmation
          action={action}
          done={done}
          cancel={() => choose(undefined)}
        />
      ) : result?.delivery ? (
        <DeliveryBox result={result} close={() => setResult(undefined)} />
      ) : (
        <>
          <div
            className="identity-tabs"
            role="group"
            aria-label="Área administrativa"
          >
            {["Usuários", "Convites", "Auditoria"].map((tab) => (
              <button
                type="button"
                key={tab}
                aria-pressed={tab === section}
                onClick={() => {
                  show(tab);
                  setResult(undefined);
                }}
              >
                {tab}
              </button>
            ))}
          </div>
          {result && (
            <p className="auth-notice" role="status">
              {result.message}
            </p>
          )}
          <section className="section-block">
            <h2>{section}</h2>
            {section === "Usuários" ? (
              <Members me={person} select={choose} />
            ) : section === "Convites" ? (
              <Invitations select={choose} />
            ) : (
              <Audit />
            )}
          </section>
        </>
      )}
    </section>
  );
}
