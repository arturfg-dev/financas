import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { request } from "@/lib/api";
import { formatMoney, moneyInput, parseMoney, today } from "@/lib/money";
import { getAccounts, type Account, type AccountInput } from "./api";

const schema = z.object({
  name: z.string().trim().min(1, "Informe um nome.").max(100),
  kind: z.enum(["checking", "savings", "cash", "wallet", "other"]),
  restricted: z.boolean(),
  opening: z.string().refine((value) => {
    try {
      if (value === "-") return false;
      parseMoney(value.startsWith("-") ? value.slice(1) : value);
      return true;
    } catch {
      return false;
    }
  }, "Informe um valor válido."),
  date: z.string().min(1, "Informe a data."),
});
type Values = z.infer<typeof schema>;

export function Accounts() {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ["accounts"],
    queryFn: getAccounts,
    retry: false,
  });
  const [editing, setEditing] = useState<Account | null>(null);
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: "",
      kind: "checking",
      restricted: false,
      opening: "",
      date: today(),
    },
  });
  const mutation = useMutation({
    mutationFn: ({ id, input }: { id?: number; input: AccountInput }) =>
      request<Account>(id ? `/accounts/${id}` : "/accounts", {
        method: id ? "PUT" : "POST",
        body: JSON.stringify(input),
      }),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["accounts"] });
    },
  });
  const submit = (values: Values) => {
    const negative = values.opening.startsWith("-");
    const amount = parseMoney(
      negative ? values.opening.slice(1) : values.opening,
    );
    const opening = amount === null ? null : negative ? -amount : amount;
    const changed =
      !!editing &&
      (editing.opening_balance_minor !== opening ||
        editing.opening_balance_date !== values.date);
    if (
      changed &&
      !window.confirm(
        "Alterar o saldo inicial ou sua data recalcula o saldo da conta. Confirma?",
      )
    )
      return;
    mutation.mutate(
      {
        id: editing?.id,
        input: {
          name: values.name,
          kind: values.kind,
          is_restricted: values.restricted,
          opening_balance_minor: opening,
          opening_balance_date: values.date,
          is_archived: editing?.is_archived ?? false,
          confirm_opening_change: changed,
        },
      },
      {
        onSuccess: () => {
          setEditing(null);
          form.reset({
            name: "",
            kind: "checking",
            restricted: false,
            opening: "",
            date: today(),
          });
        },
      },
    );
  };
  const edit = (account: Account) => {
    setEditing(account);
    form.reset({
      name: account.name,
      kind: account.kind,
      restricted: account.is_restricted,
      opening: moneyInput(account.opening_balance_minor),
      date: account.opening_balance_date,
    });
  };
  const archive = (account: Account) =>
    mutation.mutate({
      id: account.id,
      input: {
        name: account.name,
        kind: account.kind,
        is_restricted: account.is_restricted,
        opening_balance_minor: account.opening_balance_minor,
        opening_balance_date: account.opening_balance_date,
        is_archived: !account.is_archived,
      },
    });

  return (
    <section className="section-block">
      <h2>Contas e carteiras</h2>
      <p className="muted">
        Cadastre onde seu dinheiro está. Você pode deixar o saldo inicial em
        branco se não souber.
      </p>
      <form
        className="form-grid"
        onSubmit={form.handleSubmit(submit)}
        noValidate
      >
        <div>
          <label htmlFor="account-name">Nome da conta</label>
          <input
            id="account-name"
            aria-invalid={!!form.formState.errors.name}
            aria-describedby="account-name-error"
            {...form.register("name")}
          />
          {form.formState.errors.name && (
            <p id="account-name-error" className="error" role="alert">
              {form.formState.errors.name.message}
            </p>
          )}
        </div>
        <div>
          <label htmlFor="account-kind">Tipo de conta</label>
          <select id="account-kind" {...form.register("kind")}>
            <option value="checking">Conta corrente</option>
            <option value="savings">Poupança</option>
            <option value="cash">Dinheiro</option>
            <option value="wallet">Carteira</option>
            <option value="other">Outra</option>
          </select>
        </div>
        <div>
          <label htmlFor="opening">Saldo inicial em reais (opcional)</label>
          <input
            id="opening"
            inputMode="decimal"
            aria-describedby="opening-help opening-error"
            {...form.register("opening")}
          />
          <p id="opening-help" className="hint">
            Use sinal de menos para saldo negativo. Informe o saldo antes das
            movimentações da data escolhida. Alterações recalculam o saldo
            atual.
          </p>
          {form.formState.errors.opening && (
            <p id="opening-error" className="error" role="alert">
              {form.formState.errors.opening.message}
            </p>
          )}
        </div>
        <div>
          <label htmlFor="opening-date">Data do saldo inicial</label>
          <input
            id="opening-date"
            type="date"
            max={today()}
            aria-invalid={!!form.formState.errors.date}
            aria-describedby="opening-date-help opening-date-error"
            {...form.register("date")}
          />
          <p id="opening-date-help" className="hint">
            Lançamentos liquidados precisam ocorrer a partir desta data.
          </p>
          {form.formState.errors.date && (
            <p id="opening-date-error" className="error" role="alert">
              {form.formState.errors.date.message}
            </p>
          )}
        </div>
        <label className="check">
          <input type="checkbox" {...form.register("restricted")} /> Conta de
          benefícios com uso restrito
        </label>
        <div className="actions">
          <Button type="submit" disabled={mutation.isPending}>
            {editing ? "Salvar conta" : "Adicionar conta"}
          </Button>
          {editing && (
            <button
              className="text-link"
              type="button"
              onClick={() => {
                setEditing(null);
                form.reset({
                  name: "",
                  kind: "checking",
                  restricted: false,
                  opening: "",
                  date: today(),
                });
              }}
            >
              Cancelar edição
            </button>
          )}
        </div>
      </form>
      {mutation.isError && (
        <p className="error" role="alert">
          Não foi possível salvar a conta. Confira os dados e tente novamente.
        </p>
      )}
      {mutation.isSuccess && (
        <p className="success" role="status">
          Conta atualizada.
        </p>
      )}
      {query.isPending && <p role="status">Carregando contas…</p>}
      {query.isError && (
        <p role="alert">
          Não foi possível carregar as contas.{" "}
          <button
            type="button"
            className="text-link"
            onClick={() => void query.refetch()}
          >
            Tentar novamente
          </button>
        </p>
      )}
      {query.isSuccess && query.data.length === 0 && (
        <p className="muted">
          Nenhuma conta cadastrada. Adicione uma para começar.
        </p>
      )}
      {query.data && (
        <ul className="category-list">
          {query.data.map((account) => (
            <li key={account.id}>
              <div>
                <strong>
                  {account.name}
                  {account.is_restricted ? " · Benefícios" : ""}
                  {account.is_archived ? " · Arquivada" : ""}
                </strong>
                <span>
                  {account.balance_minor === null
                    ? "Saldo desconhecido"
                    : `Saldo atual: ${formatMoney(account.balance_minor)}`}
                </span>
              </div>
              <div className="category-actions">
                <button type="button" onClick={() => edit(account)}>
                  Editar
                </button>
                <button
                  type="button"
                  disabled={mutation.isPending}
                  onClick={() => archive(account)}
                >
                  {account.is_archived ? "Restaurar" : "Arquivar"}
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
