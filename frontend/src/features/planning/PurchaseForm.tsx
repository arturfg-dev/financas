import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { Controller, useForm, useWatch } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { MoneyField, amountText } from "@/components/ui/money-field";
import { getAccounts } from "@/features/accounts/api";
import { getCards } from "@/features/credit/api";
import { moneyInput, parseMoney, today } from "@/lib/money";
import type { Horizon, Scenario, Simulation } from "./api";

const methods = {
  pix: "PIX",
  debit: "Débito",
  cash: "Dinheiro",
  boleto: "Boleto",
  bank_transfer: "Transferência",
  other: "Outro",
};

const nonnegative = z.string().refine((value) => {
  try {
    return (parseMoney(value) ?? 0) >= 0;
  } catch {
    return false;
  }
}, "Informe um valor válido em reais.");

const schema = z.object({
  description: z.string().trim().min(1, "Informe a descrição.").max(180),
  amount: amountText,
  purchaseDate: z.string().min(1, "Informe a data da compra."),
  firstDueDate: z.string(),
  count: z
    .string()
    .regex(/^(?:[1-9]|[1-9]\d|1[01]\d|120)$/, "Informe de 1 a 120 parcelas."),
  account: z.string(),
  card: z.string(),
  method: z.enum(["pix", "debit", "cash", "boleto", "bank_transfer", "other"]),
  downPayment: nonnegative,
  comparison: z.string(),
  credit: z.boolean(),
  installments: z.boolean(),
});
type Values = z.infer<typeof schema>;

function defaults(scenario: Scenario | null): Values {
  return {
    description: scenario?.description ?? "",
    amount: moneyInput(scenario?.amount_minor ?? null),
    purchaseDate: scenario?.purchase_date ?? today(),
    firstDueDate: scenario?.first_due_date ?? "",
    count: String(scenario?.installment_count ?? 2),
    account: scenario?.account_id ? String(scenario.account_id) : "",
    card: scenario?.card_id ? String(scenario.card_id) : "",
    method: scenario?.payment_method ?? "pix",
    downPayment: moneyInput(scenario?.down_payment_minor ?? null),
    comparison: "",
    credit: !!scenario?.card_id,
    installments: (scenario?.installment_count ?? 1) > 1,
  };
}

export function PurchaseForm({
  scenario,
  scenarios,
  horizon,
  threshold,
  pending,
  disabled,
  onSimulate,
  onChange,
}: {
  scenario: Scenario | null;
  scenarios: Scenario[];
  horizon: Horizon;
  threshold: number;
  pending: boolean;
  disabled: boolean;
  onSimulate: (input: Simulation) => void;
  onChange: () => void;
}) {
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: defaults(scenario),
  });
  const credit = useWatch({ control: form.control, name: "credit" });
  const installments = useWatch({
    control: form.control,
    name: "installments",
  });
  const downPayment = useWatch({ control: form.control, name: "downPayment" });
  const cards = useQuery({
    queryKey: ["cards"],
    queryFn: getCards,
    retry: false,
  });
  const accounts = useQuery({
    queryKey: ["accounts"],
    queryFn: getAccounts,
    retry: false,
  });
  const choices = scenarios.filter(
    (item) => item.id !== scenario?.id && !item.converted_date,
  );
  const needsCash =
    !credit ||
    (installments && !!downPayment && !/^0(?:,0{1,2})?$/.test(downPayment));

  const submit = (values: Values) => {
    if (values.credit && !values.card) {
      form.setError("card", {
        message: "Selecione o cartão para estimar o vencimento.",
      });
      return;
    }
    const amount = parseMoney(values.amount);
    if (amount === null) return;
    const count = values.installments ? Number(values.count) : 1;
    const entry = values.installments
      ? (parseMoney(values.downPayment) ?? 0)
      : 0;
    if (amount - entry < count) {
      form.setError("downPayment", {
        message: "Cada parcela precisa ter ao menos um centavo após a entrada.",
      });
      return;
    }
    onSimulate({
      horizon_months: horizon,
      alert_threshold_minor: threshold,
      comparison_id: values.comparison ? Number(values.comparison) : null,
      purchase: {
        description: values.description,
        amount_minor: amount,
        purchase_date: values.purchaseDate,
        installment_count: count,
        first_due_date:
          !values.credit && values.installments && values.firstDueDate
            ? values.firstDueDate
            : null,
        down_payment_minor: entry,
        account_id: needsCash && values.account ? Number(values.account) : null,
        card_id: values.credit ? Number(values.card) : null,
        payment_method: values.method,
      },
    });
  };

  return (
    <form onChange={onChange} onSubmit={form.handleSubmit(submit)}>
      <fieldset className="form-grid planning-form" disabled={pending}>
        <label>
          Compra
          <input {...form.register("description")} maxLength={180} required />
        </label>
        <label>
          Preço total (R$)
          <MoneyField field={form.register("amount")} required />
        </label>
        <label>
          Data da compra
          <input type="date" {...form.register("purchaseDate")} required />
        </label>
        <label>
          Forma de pagamento
          <Controller
            name="installments"
            control={form.control}
            render={({ field }) => (
              <select
                ref={field.ref}
                value={String(field.value)}
                onBlur={field.onBlur}
                onChange={(event) =>
                  field.onChange(event.target.value === "true")
                }
              >
                <option value="false">À vista</option>
                <option value="true">Parcelada</option>
              </select>
            )}
          />
        </label>
        {installments && (
          <>
            <label>
              Quantidade de parcelas
              <input
                {...form.register("count")}
                type="number"
                min="2"
                max="120"
                required
              />
            </label>
            <label>
              Entrada opcional (R$)
              <MoneyField field={form.register("downPayment")} />
            </label>
          </>
        )}
        <label className="check">
          <input type="checkbox" {...form.register("credit")} /> Usar cartão de
          crédito
        </label>
        {credit && (
          <label>
            Cartão
            <select {...form.register("card")} required>
              <option value="">Selecione</option>
              {cards.data
                ?.filter(
                  (card) => !card.is_archived || card.id === scenario?.card_id,
                )
                .map((card) => (
                  <option key={card.id} value={card.id}>
                    {card.name}
                    {card.is_archived ? " · Arquivado" : ""}
                  </option>
                ))}
            </select>
          </label>
        )}
        {credit && cards.isPending && <p role="status">Carregando cartões…</p>}
        {credit && cards.isError && (
          <p role="alert">
            Falha ao carregar cartões.{" "}
            <button
              type="button"
              className="text-link"
              onClick={() => void cards.refetch()}
            >
              Tentar novamente
            </button>
          </p>
        )}
        {installments && !credit && (
          <label>
            Primeiro vencimento (opcional)
            <input type="date" {...form.register("firstDueDate")} />
          </label>
        )}
        {needsCash && (
          <>
            <label>
              Conta para lançamento
              <select {...form.register("account")}>
                <option value="">Escolher depois</option>
                {accounts.data
                  ?.filter(
                    (account) =>
                      !account.is_restricted &&
                      (!account.is_archived ||
                        account.id === scenario?.account_id),
                  )
                  .map((account) => (
                    <option key={account.id} value={account.id}>
                      {account.name}
                    </option>
                  ))}
              </select>
            </label>
            <label>
              Método da {credit ? "entrada" : "compra"}
              <select {...form.register("method")}>
                {Object.entries(methods).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            {accounts.isPending && <p role="status">Carregando contas…</p>}
            {accounts.isError && (
              <p role="alert">
                Falha ao carregar contas.{" "}
                <button
                  type="button"
                  className="text-link"
                  onClick={() => void accounts.refetch()}
                >
                  Tentar novamente
                </button>
              </p>
            )}
          </>
        )}
        {choices.length > 0 && (
          <label>
            Comparar com cenário salvo
            <select {...form.register("comparison")}>
              <option value="">Apenas cenário atual</option>
              {choices.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
        )}
        {Object.values(form.formState.errors).map((error) => (
          <p className="error" role="alert" key={error.message}>
            {error.message}
          </p>
        ))}
        <div>
          <Button type="submit" disabled={pending || disabled}>
            {pending ? "Calculando…" : "Simular compra"}
          </Button>
        </div>
      </fieldset>
    </form>
  );
}
