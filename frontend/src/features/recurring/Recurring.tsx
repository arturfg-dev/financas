import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { MoneyField, amountText } from "@/components/ui/money-field";
import { getAccounts } from "@/features/accounts/api";
import { getCards, getCategories, write } from "@/features/credit/api";
import type { Settings } from "@/features/settings/api";
import { request } from "@/lib/api";
import { formatMoney, moneyInput, parseMoney, today } from "@/lib/money";

const frequencies = {
  weekly: "Semanal",
  fortnightly: "Quinzenal",
  monthly: "Mensal",
  yearly: "Anual",
  custom: "Personalizada",
};
const methods = {
  pix: "PIX",
  credit: "Crédito",
  debit: "Débito",
  cash: "Dinheiro",
  boleto: "Boleto",
  bank_transfer: "Transferência",
  other: "Outro",
};
const states = { active: "Ativa", paused: "Pausada", ended: "Encerrada" };
const ruleSchema = z.object({
  kind: z.enum(["expense", "income"]),
  description: z.string().trim().min(1, "Informe a descrição.").max(200),
  amount: amountText.or(z.literal("")),
  account: z.string(),
  card: z.string(),
  category: z.string(),
  payment_method: z.enum([
    "pix",
    "credit",
    "debit",
    "cash",
    "boleto",
    "bank_transfer",
    "other",
  ]),
  start_date: z.string().min(1, "Informe a data de início."),
  frequency: z.enum(["weekly", "fortnightly", "monthly", "yearly", "custom"]),
  interval: z.string(),
  anchor: z.string(),
  state: z.enum(["active", "paused", "ended"]),
  variable: z.boolean(),
  subscription: z.boolean(),
  main_income: z.boolean(),
});
type Values = z.infer<typeof ruleSchema>;
type RuleInput = Omit<
  Values,
  "amount" | "account" | "card" | "category" | "interval" | "anchor"
> & {
  amount_minor: number | null;
  account_id: number | null;
  card_id: number | null;
  category_id: number | null;
  interval_days: number | null;
  monthly_day: number | null;
};
type Rule = RuleInput & {
  id: number;
  next_date: string | null;
  monthly_estimate_minor: string | null;
  annual_estimate_minor: string | null;
};
export type Forecast = {
  rule_id: number;
  card_id: number | null;
  description: string;
  kind: "income" | "expense";
  scheduled_date: string;
  amount_minor: number | null;
  variable: boolean;
  subscription: boolean;
};
const defaults = (): Values => ({
  kind: "expense",
  description: "",
  amount: "",
  account: "",
  card: "",
  category: "",
  payment_method: "pix",
  start_date: today(),
  frequency: "monthly",
  interval: "",
  anchor: "",
  state: "active",
  variable: false,
  subscription: false,
  main_income: false,
});
const dateLabel = (value: string) => value.split("-").reverse().join("/");
function windowDate(offset: number) {
  const day = new Date(`${today()}T12:00:00Z`);
  day.setUTCDate(day.getUTCDate() + offset);
  return day.toISOString().slice(0, 10);
}

export function Recurring({ settings }: { settings: Settings }) {
  const client = useQueryClient();
  const [editing, setEditing] = useState<Rule | null>(null);
  const [selected, setSelected] = useState<Forecast | null>(null);
  const [period, setPeriod] = useState({
    start: windowDate(-30),
    end: windowDate(30),
  });
  const accounts = useQuery({
    queryKey: ["accounts"],
    queryFn: getAccounts,
    retry: false,
  });
  const cards = useQuery({
    queryKey: ["cards"],
    queryFn: getCards,
    retry: false,
  });
  const categories = useQuery({
    queryKey: ["categories"],
    queryFn: getCategories,
    retry: false,
  });
  const rules = useQuery({
    queryKey: ["recurring"],
    queryFn: () => request<Rule[]>("/recurring"),
    retry: false,
  });
  const validPeriod =
    !!period.start && !!period.end && period.start <= period.end;
  const forecasts = useQuery({
    queryKey: ["forecasts", period],
    queryFn: () =>
      request<Forecast[]>(`/recurring/forecast?${new URLSearchParams(period)}`),
    enabled: validPeriod,
    retry: false,
  });
  const form = useForm<Values>({
    defaultValues: defaults(),
    resolver: zodResolver(ruleSchema),
  });
  const kind = useWatch({ control: form.control, name: "kind" });
  const method = useWatch({ control: form.control, name: "payment_method" });
  const frequency = useWatch({ control: form.control, name: "frequency" });
  const refresh = async () => {
    await Promise.all(
      [
        "recurring",
        "forecasts",
        "dashboard",
        "transactions",
        "accounts",
        "invoices",
      ].map((key) => client.invalidateQueries({ queryKey: [key] })),
    );
  };
  const save = useMutation({
    mutationFn: ({ id, input }: { id?: number; input: RuleInput }) =>
      write<Rule>(
        id ? `/recurring/${id}` : "/recurring",
        input,
        id ? "PUT" : "POST",
      ),
    onSuccess: async () => {
      setEditing(null);
      form.reset(defaults());
      await refresh();
    },
  });
  const occurrence = useMutation({
    mutationFn: ({
      item,
      amount,
      date,
    }: {
      item: Forecast;
      amount?: number;
      date?: string;
    }) =>
      write<{ state: string }>(
        `/recurring/${item.rule_id}/occurrences/${item.scheduled_date}/${amount ? "confirm" : "skip"}`,
        amount
          ? {
              amount_minor: amount,
              [item.card_id !== null ? "purchase_date" : "settlement_date"]:
                date,
            }
          : {},
      ),
    onSuccess: async () => {
      setSelected(null);
      await refresh();
    },
  });
  const edit = (rule: Rule) => {
    setEditing(rule);
    form.reset({
      ...rule,
      amount: moneyInput(rule.amount_minor),
      account: rule.account_id === null ? "" : String(rule.account_id),
      card: rule.card_id === null ? "" : String(rule.card_id),
      category: rule.category_id === null ? "" : String(rule.category_id),
      interval: rule.interval_days === null ? "" : String(rule.interval_days),
      anchor: rule.monthly_day === null ? "" : String(rule.monthly_day),
    });
    form.setFocus("description");
  };

  return (
    <section className="page">
      <h1>Recorrências</h1>
      <section className="section-block">
        <h2>{editing ? "Editar regra" : "Nova regra de recorrência"}</h2>
        {!editing && (
          <div className="actions page-actions">
            <button
              type="button"
              className="quick-add"
              onClick={() => {
                if (form.getValues("kind") === "income")
                  form.setValue("category", "");
                form.setValue("kind", "expense");
                form.setValue("subscription", true);
                form.setValue("main_income", false);
                form.setFocus("description");
              }}
            >
              Nova assinatura
            </button>
          </div>
        )}
        {!editing && (
          <button
            type="button"
            className="text-link"
            onClick={() =>
              form.reset({
                ...defaults(),
                kind: "income",
                main_income: true,
                description: settings.main_income_name ?? "",
                anchor: settings.main_income_day
                  ? String(settings.main_income_day)
                  : "",
                amount: settings.main_income_amount_minor
                  ? moneyInput(settings.main_income_amount_minor)
                  : "",
                variable: settings.main_income_variable,
              })
            }
          >
            Configurar renda principal
          </button>
        )}
        {(accounts.isPending || categories.isPending) && (
          <p role="status">Carregando contas e categorias…</p>
        )}
        {(accounts.isError || categories.isError) && (
          <p role="alert">
            Falha ao carregar contas ou categorias.{" "}
            <button
              className="text-link"
              onClick={() => {
                void accounts.refetch();
                void categories.refetch();
              }}
            >
              Tentar novamente
            </button>
          </p>
        )}
        {accounts.data?.every((account) => account.is_archived) && (
          <p className="muted">
            Cadastre uma conta ativa para vincular à regra.
          </p>
        )}
        <form
          className="form-grid compact-form"
          onSubmit={form.handleSubmit((values) =>
            save.mutate({
              id: editing?.id,
              input: {
                kind: values.kind,
                description: values.description,
                amount_minor: parseMoney(values.amount),
                account_id:
                  values.payment_method === "credit"
                    ? null
                    : Number(values.account),
                card_id:
                  values.payment_method === "credit"
                    ? Number(values.card)
                    : null,
                category_id: values.category ? Number(values.category) : null,
                payment_method: values.payment_method,
                start_date: values.start_date,
                frequency: values.frequency,
                interval_days:
                  values.frequency === "custom"
                    ? Number(values.interval)
                    : null,
                monthly_day:
                  values.frequency === "monthly" && values.anchor
                    ? Number(values.anchor)
                    : null,
                state: values.state,
                variable: values.variable,
                main_income: values.kind === "income" && values.main_income,
                subscription: values.kind === "expense" && values.subscription,
              },
            }),
          )}
        >
          <label>
            Tipo
            <select
              {...form.register("kind", {
                onChange: () => {
                  form.setValue("category", "");
                  if (method === "credit")
                    form.setValue("payment_method", "pix");
                },
              })}
            >
              <option value="expense">Despesa</option>
              <option value="income">Receita</option>
            </select>
          </label>
          <label>
            Descrição
            <input {...form.register("description")} required maxLength={200} />
          </label>
          <label>
            Valor esperado (R$, opcional)
            <MoneyField field={form.register("amount")} />
          </label>
          {method === "credit" ? (
            <label>
              Cartão
              <select {...form.register("card")} required>
                <option value="">Selecione</option>
                {cards.data
                  ?.filter(
                    (card) => !card.is_archived || card.id === editing?.card_id,
                  )
                  .map((card) => (
                    <option key={card.id} value={card.id}>
                      {card.name}
                    </option>
                  ))}
              </select>
              {cards.isPending && (
                <span role="status">Carregando cartões…</span>
              )}
              {cards.isError && (
                <span role="alert">
                  Falha ao carregar cartões.{" "}
                  <button
                    type="button"
                    className="text-link"
                    onClick={() => void cards.refetch()}
                  >
                    Tentar novamente
                  </button>
                </span>
              )}
              {cards.data?.every((card) => card.is_archived) && (
                <span className="muted">Cadastre um cartão ativo.</span>
              )}
            </label>
          ) : (
            <label>
              Conta
              <select {...form.register("account")} required>
                <option value="">Selecione</option>
                {accounts.data
                  ?.filter(
                    (account) =>
                      !account.is_archived ||
                      account.id === editing?.account_id,
                  )
                  .map((account) => (
                    <option key={account.id} value={account.id}>
                      {account.name}
                      {account.is_restricted ? " · Benefícios" : ""}
                    </option>
                  ))}
              </select>
            </label>
          )}
          <label>
            Categoria
            <select {...form.register("category")}>
              <option value="">Sem categoria</option>
              {categories.data
                ?.filter(
                  (category) =>
                    category.kind === kind &&
                    (!category.is_archived ||
                      category.id === editing?.category_id),
                )
                .map((category) => (
                  <option key={category.id} value={category.id}>
                    {category.name}
                  </option>
                ))}
            </select>
          </label>
          <label>
            Método
            <select {...form.register("payment_method")}>
              {Object.entries(methods)
                .filter(([key]) => kind === "expense" || key !== "credit")
                .map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
            </select>
          </label>
          <label>
            Data de início
            <input type="date" {...form.register("start_date")} required />
          </label>
          <label>
            Frequência
            <select {...form.register("frequency")}>
              {Object.entries(frequencies).map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          {frequency === "custom" && (
            <label>
              Intervalo em dias
              <input
                type="number"
                {...form.register("interval")}
                min="1"
                max="365"
                required
              />
            </label>
          )}
          {frequency === "monthly" && (
            <label>
              Dia do mês (opcional)
              <input
                type="number"
                {...form.register("anchor")}
                min="1"
                max="31"
              />
            </label>
          )}
          <label className="check">
            <input type="checkbox" {...form.register("variable")} /> Valor
            variável
          </label>
          {kind === "income" ? (
            <label className="check">
              <input type="checkbox" {...form.register("main_income")} /> Renda
              principal
            </label>
          ) : (
            <label className="check">
              <input type="checkbox" {...form.register("subscription")} />{" "}
              Assinatura
            </label>
          )}
          {editing && (
            <label>
              Situação
              <select {...form.register("state")}>
                {Object.entries(states).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
          )}
          {Object.values(form.formState.errors).map((error) => (
            <p key={error.message} role="alert" className="error">
              {error.message}
            </p>
          ))}
          {save.isError && (
            <p role="alert" className="error">
              {save.error.message}
            </p>
          )}
          {save.isSuccess && <p role="status">Regra salva.</p>}
          <div className="actions">
            <Button type="submit" disabled={save.isPending}>
              Salvar regra
            </Button>
            {editing && (
              <button
                type="button"
                className="text-link"
                onClick={() => {
                  setEditing(null);
                  form.reset(defaults());
                }}
              >
                Cancelar edição
              </button>
            )}
          </div>
        </form>
        {rules.isPending && <p role="status">Carregando regras…</p>}
        {rules.isError && (
          <p role="alert">
            Falha ao carregar regras.{" "}
            <button className="text-link" onClick={() => void rules.refetch()}>
              Tentar novamente
            </button>
          </p>
        )}
        {rules.data?.length === 0 && (
          <p className="muted">Nenhuma regra cadastrada.</p>
        )}
        <ul className="category-list">
          {rules.data?.map((rule) => (
            <li key={rule.id}>
              <div>
                <strong>
                  {rule.description}
                  {rule.main_income
                    ? " · Renda principal"
                    : rule.subscription
                      ? " · Assinatura"
                      : ""}
                </strong>
                <span>
                  {states[rule.state]} · {frequencies[rule.frequency]}
                  {rule.next_date
                    ? ` · Próxima ocorrência em ${dateLabel(rule.next_date)}`
                    : ""}
                </span>
                {rule.subscription &&
                  (rule.monthly_estimate_minor !== null &&
                  rule.annual_estimate_minor !== null ? (
                    <span>
                      Estimativa de {formatMoney(rule.monthly_estimate_minor)}
                      /mês · {formatMoney(rule.annual_estimate_minor)}/ano
                    </span>
                  ) : (
                    <span>
                      Custo estimado indisponível sem um valor esperado.
                    </span>
                  ))}
              </div>
              <button className="text-link" onClick={() => edit(rule)}>
                Editar {rule.description}
              </button>
            </li>
          ))}
        </ul>
      </section>
      <section className="section-block">
        <h2>Ocorrências previstas</h2>
        <div className="form-grid">
          <label>
            Previsões a partir de
            <input
              type="date"
              value={period.start}
              onChange={(event) => {
                setSelected(null);
                setPeriod({ ...period, start: event.target.value });
              }}
            />
          </label>
          <label>
            Previsões até
            <input
              type="date"
              value={period.end}
              onChange={(event) => {
                setSelected(null);
                setPeriod({ ...period, end: event.target.value });
              }}
            />
          </label>
        </div>
        {!validPeriod && <p role="alert">Escolha um intervalo válido.</p>}
        {validPeriod && forecasts.isPending && (
          <p role="status">Carregando ocorrências…</p>
        )}
        {forecasts.isError && (
          <p role="alert">
            {forecasts.error.message}{" "}
            <button
              className="text-link"
              onClick={() => void forecasts.refetch()}
            >
              Tentar novamente
            </button>
          </p>
        )}
        {forecasts.data?.length === 0 && (
          <p className="muted">Nenhuma ocorrência pendente neste período.</p>
        )}
        {occurrence.isError && (
          <p className="error" role="alert">
            {occurrence.error.message}
          </p>
        )}
        {occurrence.isSuccess && (
          <p role="status">
            {occurrence.data.state === "confirmed"
              ? "Ocorrência confirmada."
              : "Ocorrência retirada da previsão."}
          </p>
        )}
        <ul className="category-list">
          {forecasts.data?.map((item) => (
            <li key={`${item.rule_id}-${item.scheduled_date}`}>
              <div>
                <strong>{item.description}</strong>
                <span>
                  {dateLabel(item.scheduled_date)} ·{" "}
                  {item.kind === "income" ? "Receita" : "Despesa"} prevista ·{" "}
                  {item.amount_minor === null
                    ? "Valor desconhecido"
                    : `${formatMoney(item.amount_minor)}${item.variable ? " estimados" : ""}`}
                </span>
                {selected === item && (
                  <OccurrenceForm
                    item={item}
                    pending={occurrence.isPending}
                    onConfirm={(amount, date) =>
                      occurrence.mutate({ item, amount, date })
                    }
                  />
                )}
              </div>
              <div className="actions">
                {item.scheduled_date <= today() && (
                  <button
                    className="text-link"
                    disabled={occurrence.isPending}
                    onClick={() => {
                      occurrence.reset();
                      setSelected(selected === item ? null : item);
                    }}
                  >
                    {selected === item
                      ? "Fechar confirmação"
                      : "Confirmar lançamento"}
                  </button>
                )}
                <button
                  className="text-link"
                  disabled={occurrence.isPending}
                  onClick={() => occurrence.mutate({ item })}
                >
                  Pular ocorrência
                </button>
              </div>
            </li>
          ))}
        </ul>
      </section>
    </section>
  );
}

const confirmation = z.object({ amount: amountText, date: z.string().min(1) });

function OccurrenceForm({
  item,
  pending,
  onConfirm,
}: {
  item: Forecast;
  pending: boolean;
  onConfirm: (amount: number, date: string) => void;
}) {
  const form = useForm<z.infer<typeof confirmation>>({
    defaultValues: { amount: moneyInput(item.amount_minor), date: today() },
    resolver: zodResolver(confirmation),
  });
  return (
    <form
      className="form-grid"
      onSubmit={form.handleSubmit((values) => {
        const amount = parseMoney(values.amount);
        if (amount !== null) onConfirm(amount, values.date);
      })}
    >
      <label>
        Valor efetivo (R$)
        <MoneyField field={form.register("amount")} required />
      </label>
      <label>
        {item.card_id !== null ? "Data da cobrança" : "Data da liquidação"}
        <input type="date" {...form.register("date")} max={today()} required />
      </label>
      {form.formState.errors.amount && (
        <p className="error" role="alert">
          {form.formState.errors.amount.message}
        </p>
      )}
      <Button type="submit" disabled={pending}>
        {item.card_id !== null
          ? "Registrar cobrança no cartão"
          : item.kind === "income"
            ? "Marcar como recebido"
            : "Marcar como pago"}
      </Button>
    </form>
  );
}
