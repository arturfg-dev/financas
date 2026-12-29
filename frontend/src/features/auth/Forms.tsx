import { useState } from "react";
import { useForm, type UseFormRegisterReturn } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { post, changed, HttpError } from "@/lib/api";
import { describe } from "./entry";

export const emailSchema = z
  .string()
  .trim()
  .max(320)
  .refine((v) => /^[^@\s]+@[^@\s]+$/u.test(v), "Confira o e-mail.");
export const passwordSchema = z
  .string()
  .refine(
    (value) =>
      Array.from(value).length >= 15 && Array.from(value).length <= 128,
    "Use de 15 a 128 caracteres.",
  );
export const samePassword = (values: { password: string; repeat: string }) =>
  values.password === values.repeat;
export const mismatch = {
  message: "As senhas não coincidem.",
  path: ["repeat"],
};

export function PasswordField({
  field,
  label = "Senha",
  fresh = false,
  error,
}: {
  field: UseFormRegisterReturn;
  label?: string;
  fresh?: boolean;
  error?: string;
}) {
  const [visible, setVisible] = useState(false);
  const id = "password-" + field.name;
  return (
    <div className="auth-field">
      <label htmlFor={id}>{label}</label>
      <div className="secret-input">
        <input
          {...field}
          id={id}
          autoComplete={fresh ? "new-password" : "current-password"}
          type={visible ? "text" : "password"}
          required
          aria-invalid={!!error}
          aria-describedby={
            error ? id + "-error" : fresh ? "policy" : undefined
          }
        />
        <button
          type="button"
          aria-controls={id}
          aria-label={`${visible ? "Ocultar" : "Mostrar"} ${label.toLowerCase()}`}
          onClick={() => setVisible(!visible)}
        >
          {visible ? "Ocultar" : "Mostrar"}
        </button>
      </div>
      {error && (
        <span className="error" role="alert" id={id + "-error"}>
          {error}
        </span>
      )}
    </div>
  );
}

export function PasswordPolicy() {
  return (
    <p className="hint" id="policy">
      Use de 15 a 128 caracteres. Uma frase com espaços funciona bem.
    </p>
  );
}

export function Failure({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <p className="error" role="alert">
      {describe(error)}
    </p>
  );
}

export function Logout({ everywhere = false }: { everywhere?: boolean }) {
  const [error, setError] = useState<unknown>();
  const [busy, pending] = useState(false);
  async function logout() {
    pending(true);
    try {
      await post(everywhere ? "/auth/logout-all" : "/auth/logout");
      changed("saiu");
    } catch (err) {
      pending(false);
      setError(err);
    }
  }
  return (
    <div>
      <button
        className="text-link sign-out"
        type="button"
        onClick={() => void logout()}
        disabled={busy}
      >
        {busy
          ? "Saindo…"
          : everywhere
            ? "Sair de todos os dispositivos"
            : "Sair"}
      </button>
      <Failure error={error} />
    </div>
  );
}

const access = z.object({
  email: emailSchema,
  password: z.string().min(1, "Digite sua senha."),
});
export function Login({ notice }: { notice: string }) {
  const form = useForm({ resolver: zodResolver(access) });
  const [help, setHelp] = useState(false);
  const [error, setError] = useState<unknown>();
  const { errors, isSubmitting } = form.formState;
  return (
    <>
      <p className="eyebrow">Acesso pessoal</p>
      <h1>Entrar</h1>
      <p className="lead">
        Use seu e-mail e sua senha para acessar suas finanças.
      </p>
      {notice && (
        <p className="auth-notice" role="status">
          {notice}
        </p>
      )}
      <form
        method="post"
        className="auth-form"
        noValidate
        onSubmit={form.handleSubmit(async (data) => {
          setError(null);
          try {
            await post("/auth/login", data);
            changed();
          } catch (err) {
            form.resetField("password");
            setError(
              err instanceof HttpError && err.status === 422
                ? new Error("E-mail ou senha inválidos.")
                : err,
            );
          }
        })}
      >
        <label htmlFor="email">E-mail</label>
        <input
          id="email"
          type="email"
          autoComplete="username"
          autoCapitalize="none"
          spellCheck={false}
          required
          {...form.register("email")}
          aria-invalid={!!errors.email}
        />
        {errors.email && (
          <span role="alert" className="error">
            {errors.email.message}
          </span>
        )}
        <PasswordField
          field={form.register("password")}
          error={errors.password?.message}
        />
        <button
          type="button"
          className="text-link forgot"
          aria-expanded={help}
          onClick={() => setHelp(!help)}
        >
          Esqueci minha senha
        </button>
        {help && (
          <p className="auth-notice">
            Peça um link de recuperação ao administrador por um canal privado.
            Se você administra a instalação, procure o responsável pelo servidor
            para redefinir sua senha offline.
          </p>
        )}
        <Failure error={error} />
        <Button type="submit" size="lg" disabled={isSubmitting}>
          {isSubmitting ? "Entrando…" : "Entrar"}
        </Button>
      </form>
      <p className="join-note">
        <strong>Primeiro acesso?</strong> Abra o link de convite que recebeu do
        administrador.
      </p>
    </>
  );
}
