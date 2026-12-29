import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { changed, request, post, type Identity } from "@/lib/api";
import {
  Failure,
  Logout,
  mismatch,
  PasswordField,
  PasswordPolicy,
  passwordSchema,
  samePassword,
} from "./Forms";
import { timeLabel } from "./entry";

type Device = {
  id: string;
  current: boolean;
  created_at: number;
  last_seen_at: number;
  expires_at: number;
  absolute_expires_at: number;
  user_agent: string | null;
};

const schema = z
  .object({
    current: z.string().min(1, "Informe a senha atual."),
    password: passwordSchema,
    repeat: z.string(),
  })
  .refine(samePassword, mismatch)
  .refine((data) => data.current !== data.password, {
    message: "Escolha uma senha diferente da atual.",
    path: ["password"],
  });

function ChangePassword() {
  const {
    register,
    handleSubmit,
    formState: { isSubmitting, errors },
    reset,
  } = useForm({ resolver: zodResolver(schema) });
  const [error, fail] = useState<unknown>();
  return (
    <section className="section-block">
      <h2>Alterar senha</h2>
      <p className="muted">
        Ao salvar, você sairá de todos os dispositivos. Entre novamente com a
        nova senha.
      </p>
      <form
        method="post"
        noValidate
        className="auth-form"
        onSubmit={handleSubmit(async (fields) => {
          try {
            await post("/auth/change-password", {
              current_password: fields.current,
              new_password: fields.password,
            });
            reset();
            changed("senha");
          } catch (err) {
            fail(err);
          }
        })}
      >
        <PasswordField
          field={register("current")}
          label="Senha atual"
          error={errors.current?.message}
        />
        <PasswordField
          field={register("password")}
          label="Nova senha"
          fresh
          error={errors.password?.message}
        />
        <PasswordPolicy />
        <PasswordField
          field={register("repeat")}
          label="Repita a nova senha"
          fresh
          error={errors.repeat?.message}
        />
        <Failure error={error} />
        <Button disabled={isSubmitting}>
          {isSubmitting ? "Salvando…" : "Alterar senha"}
        </Button>
      </form>
    </section>
  );
}

function Devices() {
  const list = useQuery({
    queryKey: ["sessions"],
    queryFn: () => request<Device[]>("/auth/sessions"),
    retry: false,
  });
  const [error, fail] = useState<unknown>();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  async function closeDevice(id: string) {
    setBusy(true);
    fail(null);
    try {
      await request("/auth/sessions/" + encodeURIComponent(id), {
        method: "DELETE",
      });
      setNotice("Sessão encerrada.");
      await list.refetch();
    } catch (err) {
      fail(err);
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="section-block">
      <h2>Dispositivos conectados</h2>
      <p className="muted">Encerre as sessões que não reconhecer.</p>
      {list.isPending ? (
        <p role="status">Consultando dispositivos…</p>
      ) : list.isError ? (
        <>
          <Failure error={list.error} />
          <button className="text-link" onClick={() => void list.refetch()}>
            Tentar novamente
          </button>
        </>
      ) : !list.data.length ? (
        <p>Nenhuma sessão ativa.</p>
      ) : (
        <ul className="identity-list">
          {[...list.data]
            .sort((a, b) => Number(b.current) - Number(a.current))
            .map((device) => (
              <li key={device.id}>
                <div>
                  <strong>
                    {device.user_agent ?? "Navegador"}{" "}
                    {device.current && (
                      <span className="identity-status">Este dispositivo</span>
                    )}
                  </strong>
                  <p>
                    Início em {timeLabel(device.created_at)} · Última atividade
                    em {timeLabel(device.last_seen_at)}
                  </p>
                  <p>
                    Expira em {timeLabel(device.expires_at)} · Limite em{" "}
                    {timeLabel(device.absolute_expires_at)}
                  </p>
                </div>
                {device.current ? (
                  <Logout />
                ) : (
                  <Button
                    variant="outline"
                    disabled={busy}
                    onClick={() => void closeDevice(device.id)}
                  >
                    Encerrar sessão
                  </Button>
                )}
              </li>
            ))}
        </ul>
      )}
      <p role="status">{notice}</p>
      <Failure error={error} />
      <Logout everywhere />
    </section>
  );
}
export function Account({ person }: { person: Identity }) {
  return (
    <section className="page identity-page">
      <p className="eyebrow">Perfil e segurança</p>
      <h1>Minha conta</h1>
      <div className="identity-row">
        <div className="portrait" aria-hidden="true">
          {Array.from(person.display_name)[0]}
        </div>
        <div>
          <h2>{person.display_name}</h2>
          <p className="muted">{person.email}</p>
        </div>
      </div>
      {person.role === "admin" && (
        <Link className="text-link" to="/administracao">
          Administrar usuários
        </Link>
      )}
      <Devices />
      <ChangePassword />
    </section>
  );
}
