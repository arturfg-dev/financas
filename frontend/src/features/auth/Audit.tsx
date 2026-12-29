import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Button } from "@/components/ui/button";
import { request, confirmPassword, HttpError } from "@/lib/api";
import { timeLabel } from "./entry";
import { Failure, PasswordField } from "./Forms";

const labels: Record<string, string> = {
  login: "Entrada",
  logout: "Saída",
  logout_all: "Saída de todos os dispositivos",
  reauthenticate: "Confirmação de senha",
  confirm: "Confirmação de senha",
  revoke_session: "Encerramento de sessão",
  change_password: "Troca de senha",
  password_reset: "Redefinição de senha",
  password_reset_issued: "Emissão de recuperação",
  invitation_created: "Emissão de convite",
  invitation_accepted: "Aceitação de convite",
  invitation_revoked: "Cancelamento de convite",
  validate_invitation: "Validação de convite",
  admin_recovery_offline: "Recuperação offline",
  admin_denied: "Acesso administrativo",
  admin_revoke_sessions: "Encerramento administrativo de sessões",
  admin_reauth_required: "Confirmação administrativa",
  user_disabled: "Desativação de conta",
  user_enabled: "Reativação de conta",
  rate_limit: "Limite de tentativas",
  register: "Cadastro",
  bootstrap_owner: "Criação do administrador",
};
type EventRow = {
  id: number;
  occurred_at: number;
  event: string;
  success: boolean;
  actor_id: number | null;
  target_id: number | null;
};

export function Audit() {
  const [pages, setPages] = useState<number[]>([]);
  const [error, fail] = useState<unknown>();
  const { register, handleSubmit, reset, formState } = useForm<{
    password: string;
  }>();
  const before = pages.at(-1);
  const query = useQuery({
    queryKey: ["admin", "events", before],
    queryFn: () =>
      request<EventRow[]>(
        "/admin/audit-events?limit=20" + (before ? "&before=" + before : ""),
      ),
    retry: false,
    gcTime: 0,
  });
  if (query.isPending) return <p role="status">Carregando auditoria…</p>;
  if (query.isError) {
    if (query.error instanceof HttpError && query.error.status === 403)
      return (
        <form
          className="auth-form"
          method="post"
          onSubmit={handleSubmit(async (value) => {
            try {
              await confirmPassword(value.password);
              reset();
              await query.refetch();
            } catch (err) {
              fail(err);
            }
          })}
        >
          <p>Para consultar a auditoria, confirme sua senha.</p>
          <PasswordField label="Senha atual" field={register("password")} />
          <Failure error={error} />
          <Button disabled={formState.isSubmitting}>Confirmar senha</Button>
        </form>
      );
    return (
      <>
        <Failure error={query.error} />
        <button className="text-link" onClick={() => void query.refetch()}>
          Tentar novamente
        </button>
      </>
    );
  }
  return (
    <>
      <p className="muted">
        Horários locais. Os números identificam as pessoas na lista de usuários.
      </p>
      {!query.data.length && (
        <p className="auth-notice">Nenhum evento nesta página.</p>
      )}
      <ul className="identity-list">
        {query.data.map((entry) => (
          <li key={entry.id}>
            <div>
              <strong>{labels[entry.event] ?? "Evento de segurança"}</strong>
              <p>
                {timeLabel(entry.occurred_at)} ·{" "}
                {entry.actor_id
                  ? "Autor " + entry.actor_id
                  : "Sem autor identificado"}
                {entry.target_id && " · Conta " + entry.target_id}
              </p>
            </div>
            <span className={entry.success ? "identity-status" : "warn"}>
              {entry.success ? "Sucesso" : "Recusado"}
            </span>
          </li>
        ))}
      </ul>
      <div className="actions">
        {pages.length > 0 && (
          <Button
            variant="outline"
            onClick={() => setPages(pages.slice(0, -1))}
          >
            Mais recentes
          </Button>
        )}
        {query.data.length === 20 && (
          <Button
            variant="outline"
            onClick={() => setPages([...pages, query.data[19].id])}
          >
            Mais antigos
          </Button>
        )}
      </div>
    </>
  );
}
