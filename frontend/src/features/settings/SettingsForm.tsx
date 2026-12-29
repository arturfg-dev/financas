import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { moneyInput, parseMoney } from "@/lib/money";
import { saveSettings, type Settings } from "./api";

const schema = z
  .object({
    income_day_mode: z.enum(["unset", "fixed", "irregular"]),
    day: z.string(),
    amount: z.string().refine((value) => {
      try {
        parseMoney(value);
        return true;
      } catch {
        return false;
      }
    }, "Informe um valor válido, como 1.234,56."),
    name: z.string().trim().max(100, "Use até 100 caracteres."),
    variable: z.boolean(),
  })
  .refine(
    (value) =>
      value.income_day_mode !== "fixed" ||
      /^(?:[1-9]|[12]\d|3[01])$/.test(value.day),
    {
      path: ["day"],
      message: "Informe um dia entre 1 e 31.",
    },
  );
type FormValues = z.infer<typeof schema>;

export function SettingsForm({
  settings,
  onboarding = false,
}: {
  settings: Settings;
  onboarding?: boolean;
}) {
  const queryClient = useQueryClient();
  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      income_day_mode: settings.income_day_mode,
      day: settings.main_income_day?.toString() ?? "",
      amount: moneyInput(settings.main_income_amount_minor),
      name: settings.main_income_name ?? "",
      variable: settings.main_income_variable,
    },
  });
  const mutation = useMutation({
    mutationFn: saveSettings,
    onSuccess: (result) => queryClient.setQueryData(["settings"], result),
  });
  const mode = useWatch({ control: form.control, name: "income_day_mode" });
  const submit = (values: FormValues) =>
    mutation.mutate({
      ...settings,
      onboarding: onboarding ? "completed" : settings.onboarding,
      income_day_mode: values.income_day_mode,
      main_income_day:
        values.income_day_mode === "fixed" ? Number(values.day) : null,
      main_income_amount_minor: parseMoney(values.amount),
      main_income_name: values.name.trim() || null,
      main_income_variable: values.variable,
    });

  return (
    <section className={onboarding ? "welcome" : "section-block"}>
      {onboarding ? (
        <>
          <p className="eyebrow">Vamos começar</p>
          <h1>Seu dinheiro, com mais clareza.</h1>
          <p className="lead">
            Algumas informações ajudam a preparar seu espaço. Você pode alterar
            tudo depois.
          </p>
        </>
      ) : (
        <>
          <h2>Renda principal</h2>
          <p className="muted">
            Tudo é opcional e pode ser alterado quando quiser.
          </p>
        </>
      )}
      <form
        className="form-grid"
        onSubmit={form.handleSubmit(submit)}
        noValidate
      >
        <fieldset>
          <legend>Quando você costuma receber?</legend>
          <p className="hint">
            Usaremos essa data para estimar suas entradas no planejamento.
          </p>
          <div className="radio-list">
            <label>
              <input
                type="radio"
                value="fixed"
                {...form.register("income_day_mode")}
              />{" "}
              Tenho um dia fixo
            </label>
            <label>
              <input
                type="radio"
                value="irregular"
                {...form.register("income_day_mode")}
              />{" "}
              Não tenho um dia fixo
            </label>
            <label>
              <input
                type="radio"
                value="unset"
                {...form.register("income_day_mode")}
              />{" "}
              Configurar depois
            </label>
          </div>
        </fieldset>
        {mode === "fixed" && (
          <div>
            <label htmlFor="income-day">Dia de recebimento</label>
            <input
              id="income-day"
              inputMode="numeric"
              aria-invalid={!!form.formState.errors.day}
              aria-describedby="day-help day-error"
              {...form.register("day")}
            />
            <p id="day-help" className="hint">
              De 1 a 31. Em meses mais curtos, usamos o último dia do mês.
            </p>
            {form.formState.errors.day && (
              <p id="day-error" className="error" role="alert">
                {form.formState.errors.day.message}
              </p>
            )}
          </div>
        )}
        <div>
          <label htmlFor="income-amount">
            Valor líquido esperado (opcional)
          </label>
          <div className="money-field">
            <span>R$</span>
            <input
              id="income-amount"
              inputMode="decimal"
              placeholder="0,00"
              aria-invalid={!!form.formState.errors.amount}
              aria-describedby="amount-error"
              {...form.register("amount")}
            />
          </div>
          {form.formState.errors.amount && (
            <p id="amount-error" className="error" role="alert">
              {form.formState.errors.amount.message}
            </p>
          )}
        </div>
        <label className="check">
          <input type="checkbox" {...form.register("variable")} /> Meu valor
          varia a cada mês
        </label>
        <div>
          <label htmlFor="income-name">Nome da fonte de renda (opcional)</label>
          <input id="income-name" maxLength={100} {...form.register("name")} />
          {form.formState.errors.name && (
            <p className="error" role="alert">
              {form.formState.errors.name.message}
            </p>
          )}
        </div>
        <p className="hint">
          Idioma: português do Brasil · Moeda: BRL · Fuso: São Paulo
        </p>
        {mutation.isError && (
          <p className="error" role="alert">
            Não foi possível salvar. Seus dados digitados foram mantidos.
          </p>
        )}
        {!onboarding && mutation.isSuccess && (
          <p className="success" role="status">
            Preferências salvas.
          </p>
        )}
        <div className="actions">
          <Button type="submit" disabled={mutation.isPending}>
            {mutation.isPending
              ? "Salvando…"
              : onboarding
                ? "Continuar"
                : "Salvar preferências"}
          </Button>
          {onboarding && (
            <button
              type="button"
              className="text-link"
              disabled={mutation.isPending}
              onClick={() =>
                mutation.mutate({ ...settings, onboarding: "skipped" })
              }
            >
              Configurar depois
            </button>
          )}
        </div>
      </form>
    </section>
  );
}
