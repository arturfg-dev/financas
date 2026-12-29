import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { HttpError, changed, post } from "@/lib/api";
import {
  PasswordField,
  PasswordPolicy,
  Failure,
  emailSchema,
  passwordSchema,
  samePassword,
  mismatch,
} from "./Forms";
import type { Entry } from "./entry";

const inviteSchema = z.object({ email: emailSchema });
function credentialSchema(invited: boolean) {
  const name = z
    .string()
    .trim()
    .min(1, "Informe seu nome.")
    .max(100, "Use até 100 caracteres.");
  return z
    .object({
      display_name: invited ? name : name.optional(),
      password: passwordSchema,
      repeat: z.string(),
    })
    .refine(samePassword, mismatch);
}
function invalid(error: unknown) {
  return error instanceof HttpError && error.status === 400;
}
function Back() {
  return (
    <button
      type="button"
      className="text-link"
      onClick={() => changed("entrar", false)}
    >
      Voltar ao login
    </button>
  );
}

export function Redeem({ entry }: { entry: NonNullable<Entry> }) {
  const [email, confirm] = useState("");
  const [error, fail] = useState<unknown>();
  const check = useForm({ resolver: zodResolver(inviteSchema) });
  const registration = entry.kind === "invite";
  const form = useForm({
    resolver: zodResolver(credentialSchema(registration)),
  });
  const { errors, isSubmitting } = form.formState;
  if (entry.kind === "invalid" || invalid(error))
    return (
      <>
        <p className="eyebrow">Acesso pessoal</p>
        <h1>Link indisponível</h1>
        <p className="lead">
          Confira o e-mail e o link recebido. Se ele venceu, foi usado ou
          cancelado, peça outro ao administrador.
        </p>
        <Back />
      </>
    );
  if (registration && !email)
    return (
      <>
        <p className="eyebrow">Convite pessoal</p>
        <h1>Confirme seu e-mail</h1>
        <p className="lead">
          Informe o endereço para o qual recebeu o convite.
        </p>
        <form
          className="auth-form"
          noValidate
          method="post"
          onSubmit={check.handleSubmit(async (data) => {
            try {
              await post("/auth/validate-invitation", {
                token: entry.token,
                email: data.email,
              });
              fail(null);
              confirm(data.email);
            } catch (err) {
              fail(err);
            }
          })}
        >
          <label htmlFor="invite-email">E-mail do convite</label>
          <input
            required
            id="invite-email"
            type="email"
            autoComplete="email"
            {...check.register("email")}
          />
          {check.formState.errors.email && (
            <p className="error" role="alert">
              {check.formState.errors.email.message}
            </p>
          )}
          <Failure error={error} />
          <Button disabled={check.formState.isSubmitting}>
            {check.formState.isSubmitting ? "Conferindo…" : "Continuar"}
          </Button>
          <Back />
        </form>
      </>
    );
  return (
    <>
      <p className="eyebrow">
        {registration ? "Convite confirmado" : "Recuperação assistida"}
      </p>
      <h1>{registration ? "Criar sua conta" : "Redefinir senha"}</h1>
      <p className="lead">
        {registration ? (
          <>
            Seu e-mail é <strong>{email}</strong>. Você começa com um espaço só
            seu.
          </>
        ) : (
          "Escolha sua nova senha. Todos os dispositivos serão desconectados."
        )}
      </p>
      <form
        className="auth-form"
        method="post"
        noValidate
        onSubmit={form.handleSubmit(async (data) => {
          fail(null);
          try {
            if (registration)
              await post("/auth/register", {
                token: entry.token,
                email,
                display_name: data.display_name,
                password: data.password,
              });
            else
              await post("/auth/reset-password", {
                token: entry.token,
                new_password: data.password,
              });
            changed(registration ? "cadastro" : "senha");
          } catch (err) {
            fail(err);
          }
        })}
      >
        {registration && (
          <>
            <label htmlFor="display-name">Seu nome</label>
            <input
              id="display-name"
              autoComplete="name"
              maxLength={100}
              required
              {...form.register("display_name")}
            />
            {errors.display_name && (
              <span className="error" role="alert">
                {errors.display_name.message}
              </span>
            )}
          </>
        )}
        <PasswordField
          fresh
          label="Nova senha"
          field={form.register("password")}
          error={errors.password?.message}
        />
        <PasswordPolicy />
        <PasswordField
          fresh
          label="Repita a nova senha"
          field={form.register("repeat")}
          error={errors.repeat?.message}
        />
        <Failure error={error} />
        <Button disabled={isSubmitting}>
          {isSubmitting
            ? "Salvando…"
            : registration
              ? "Criar conta"
              : "Salvar nova senha"}
        </Button>
        <Back />
      </form>
    </>
  );
}
