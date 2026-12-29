import { DirectionIcon } from "@/components/DirectionIcon";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import {
  Link,
  useLocation,
  useNavigate,
  useSearchParams,
} from "react-router-dom";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { getAccounts } from "@/features/accounts/api";
import type { Invoice } from "@/features/credit/api";
import { PurchaseForm } from "@/features/credit/PurchaseForm";
import { request } from "@/lib/api";
import { formatMoney, moneyInput, parseMoney, today } from "@/lib/money";

type Kind =
  | "income"
  | "expense"
  | "transfer"
  | "investment_contribution"
  | "investment_withdrawal";
type Status = "planned" | "pending" | "settled" | "cancelled";
type Category = {
  id: number;
  name: string;
  kind: "income" | "expense";
  is_archived: boolean;
};
type Transaction = {
  id: number;
  kind: Kind;
  description: string;
  amount_minor: number;
  currency: "BRL";
  account_id: number;
  destination_account_id: number | null;
  category_id: number | null;
  payment_method:
    "pix" | "debit" | "cash" | "boleto" | "bank_transfer" | "other";
  transaction_date: string;
  due_date: string | null;
  settlement_date: string | null;
  status: Status;
  notes: string | null;
};
type Listing = { items: Transaction[]; totals_minor: Record<string, string> };
const kinds: Record<Kind, string> = {
  expense: "Despesa",
  income: "Receita",
  transfer: "Transferência",
  investment_contribution: "Aporte em investimento",
  investment_withdrawal: "Resgate de investimento",
};
const statuses: Record<Status, string> = {
  settled: "Pago/recebido",
  pending: "Pendente",
  planned: "Previsto",
  cancelled: "Cancelado",
};
const schema = z
  .object({
    kind: z.enum([
      "income",
      "expense",
      "transfer",
      "investment_contribution",
      "investment_withdrawal",
    ]),
    description: z.string().trim().min(1, "Informe uma descrição.").max(200),
    amount: z.string().refine((value) => {
      try {
        const n = parseMoney(value);
        return n !== null && n > 0;
      } catch {
        return false;
      }
    }, "Informe um valor maior que zero."),
    account: z.string().min(1, "Selecione uma conta."),
    destination: z.string(),
    category: z.string(),
    method: z.enum([
      "pix",
      "debit",
      "cash",
      "boleto",
      "bank_transfer",
      "other",
    ]),
    date: z.string().min(1, "Informe a data."),
    status: z.enum(["planned", "pending", "settled", "cancelled"]),
    settlement: z.string(),
    due: z.string(),
    notes: z.string().max(1000),
  })
  .refine(
    (values) =>
      values.kind !== "transfer" ||
      (!!values.destination && values.destination !== values.account),
    { path: ["destination"], message: "Escolha outra conta de destino." },
  );
type Values = z.infer<typeof schema>;
const defaults = (): Values => ({
  kind: "expense",
  description: "",
  amount: "",
  account: "",
  destination: "",
  category: "",
  method: "pix",
  date: today(),
  status: "settled",
  settlement: "",
  due: "",
  notes: "",
});

export function Transactions() {
  const client = useQueryClient();
  const [mode, setMode] = useSearchParams();
  const credit = mode.get("modo") === "credito";
  const location = useLocation();
  const navigate = useNavigate();
  const [editing, setEditing] = useState<Transaction | null>(null);
  const formVisible =
    !!editing || credit || location.hash === "#new-transaction";
  const [newCategory, setNewCategory] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [filters, setFilters] = useState({
    start: "",
    end: "",
    kind: "",
    category_id: "",
    account_id: "",
    status: "",
    payment_method: "",
  });
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries({ ...filters, search }))
    if (value) params.set(key, value);
  const accounts = useQuery({
    queryKey: ["accounts"],
    queryFn: getAccounts,
    retry: false,
  });
  const categories = useQuery({
    queryKey: ["categories"],
    queryFn: () => request<Category[]>("/categories"),
    retry: false,
  });
  const listing = useQuery({
    queryKey: ["transactions", params.toString()],
    queryFn: () => request<Listing>(`/transactions?${params.toString()}`),
    retry: false,
  });
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: defaults(),
  });
  const { setFocus, getValues, setValue } = form;
  const activeAccounts = accounts.data?.filter(
    (account) => !account.is_archived,
  );
  const soleAccount =
    activeAccounts?.length === 1 ? String(activeAccounts[0].id) : "";
  useEffect(() => {
    if (soleAccount && !getValues("account") && !editing)
      setValue("account", soleAccount);
  }, [soleAccount, getValues, setValue, editing, formVisible]);
  useEffect(() => {
    if (location.hash === "#new-transaction" && !credit && !editing)
      setFocus("amount");
  }, [location.key, location.hash, credit, editing, setFocus]);
  const cardSearch = useQuery({
    queryKey: ["invoices", ""],
    queryFn: () => request<Invoice[]>("/credit/invoices"),
    enabled: !!search.trim(),
    retry: false,
  });
  const creditMatches =
    cardSearch.data?.flatMap((invoice) =>
      invoice.items
        .filter((item) =>
          item.description
            .toLocaleLowerCase("pt-BR")
            .includes(search.trim().toLocaleLowerCase("pt-BR")),
        )
        .map((item) => ({ invoice, item })),
    ) ?? [];
  const createCategory = useMutation({
    mutationFn: (input: { name: string; kind: "income" | "expense" }) =>
      request<Category>("/categories", {
        method: "POST",
        body: JSON.stringify(input),
      }),
    onSuccess: (category) => {
      client.setQueryData<Category[]>(["categories"], (old) => [
        ...(old ?? []),
        category,
      ]);
      void client.invalidateQueries({ queryKey: ["categories"] });
      if (getValues("kind") === category.kind)
        setValue("category", String(category.id));
      setNewCategory(null);
      requestAnimationFrame(() => setFocus("category"));
    },
  });
  useEffect(() => {
    if (editing) setFocus("description");
  }, [editing, setFocus]);
  const selectedKind = useWatch({ control: form.control, name: "kind" });
  const selectedStatus = useWatch({ control: form.control, name: "status" });
  const selectedCategory = useWatch({
    control: form.control,
    name: "category",
  });
  const mutation = useMutation({
    mutationFn: ({
      id,
      payload,
    }: {
      id?: number;
      payload: Omit<Transaction, "id">;
    }) =>
      request<Transaction>(id ? `/transactions/${id}` : "/transactions", {
        method: id ? "PUT" : "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: (_, variables) => {
      void client.invalidateQueries({ queryKey: ["dashboard"] });
      void client.invalidateQueries({ queryKey: ["projection"] });
      void client.invalidateQueries({ queryKey: ["transactions"] });
      void client.invalidateQueries({ queryKey: ["accounts"] });
      setEditing(null);
      form.reset({
        ...defaults(),
        account: variables.id
          ? soleAccount
          : String(variables.payload.account_id),
        method: variables.id ? "pix" : variables.payload.payment_method,
      });
      if (!variables.id) requestAnimationFrame(() => setFocus("amount"));
      else if (!formVisible || location.hash !== "#new-transaction")
        requestAnimationFrame(() => document.getElementById("search")?.focus());
    },
  });
  const remove = useMutation({
    mutationFn: (id: number) =>
      request<void>(`/transactions/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["transactions"] });
      void client.invalidateQueries({ queryKey: ["accounts"] });
      void client.invalidateQueries({ queryKey: ["dashboard"] });
      void client.invalidateQueries({ queryKey: ["projection"] });
    },
  });
  const submit = (values: Values) =>
    mutation.mutate({
      id: editing?.id,
      payload: {
        kind: values.kind,
        description: values.description,
        amount_minor: parseMoney(values.amount)!,
        currency: "BRL",
        account_id: Number(values.account),
        destination_account_id:
          values.kind === "transfer" ? Number(values.destination) : null,
        category_id:
          (values.kind === "income" || values.kind === "expense") &&
          values.category
            ? Number(values.category)
            : null,
        payment_method: values.method,
        transaction_date: values.date,
        status: values.status,
        settlement_date:
          values.status === "settled" ? values.settlement || values.date : null,
        due_date: values.due || null,
        notes: values.notes.trim() || null,
      },
    });
  const edit = (item: Transaction) => {
    setEditing(item);
    form.reset({
      kind: item.kind,
      description: item.description,
      amount: moneyInput(item.amount_minor),
      account: String(item.account_id),
      destination: item.destination_account_id?.toString() ?? "",
      category: item.category_id?.toString() ?? "",
      method: item.payment_method,
      date: item.transaction_date,
      status: item.status,
      settlement: item.settlement_date ?? "",
      due: item.due_date ?? "",
      notes: item.notes ?? "",
    });
  };
  const filter = (key: keyof typeof filters, value: string) =>
    setFilters((previous) => ({ ...previous, [key]: value }));
  const submitCategory = () => {
    if (
      newCategory?.trim() &&
      (selectedKind === "income" || selectedKind === "expense")
    ) {
      createCategory.mutate({ name: newCategory.trim(), kind: selectedKind });
    }
  };
  const activeFilterCount = Object.values(filters).filter(Boolean).length;
  const showCategory = selectedKind === "income" || selectedKind === "expense";
  const kindField = form.register("kind");

  return (
    <section className="page">
      <p className="eyebrow">Seu dinheiro</p>
      <h1>Transações</h1>
      <p className="lead">
        Registre o que aconteceu e encontre seus lançamentos.
      </p>
      <div className="actions page-actions">
        {!formVisible && (
          <Link className="quick-add" to="/transacoes#new-transaction">
            Adicionar lançamento
          </Link>
        )}
        {formVisible && (
          <button
            type="button"
            className="text-link"
            disabled={mutation.isPending}
            onClick={() => {
              setEditing(null);
              if (editing) form.reset({ ...defaults(), account: soleAccount });
              navigate("/transacoes");
              requestAnimationFrame(() =>
                document.getElementById("search")?.focus(),
              );
            }}
          >
            Ver lista de lançamentos
          </button>
        )}
      </div>
      {mutation.isSuccess && !formVisible && (
        <p role="status" className="success">
          Lançamento salvo.
        </p>
      )}
      {formVisible && (
        <section className="section-block" id="new-transaction">
          <h2>{editing ? "Editar lançamento" : "Adicionar lançamento"}</h2>
          {!editing && (
            <label className="transaction-mode">
              Forma do lançamento
              <select
                value={credit ? "credito" : "comum"}
                onChange={(event) =>
                  setMode(
                    event.target.value === "credito" ? { modo: "credito" } : {},
                  )
                }
              >
                <option value="comum">Lançamento comum</option>
                <option value="credito">Compra no crédito</option>
              </select>
            </label>
          )}
          {credit && !editing && <PurchaseForm />}
          {(!credit || editing) && (accounts.isError || categories.isError) ? (
            <p className="error" role="alert">
              Não foi possível carregar contas ou categorias.{" "}
              <button
                type="button"
                className="text-link"
                onClick={() => {
                  void accounts.refetch();
                  void categories.refetch();
                }}
              >
                Tentar novamente
              </button>
            </p>
          ) : null}
          {(!credit || editing) &&
          (accounts.isPending || categories.isPending) ? (
            <p role="status">Carregando contas e categorias…</p>
          ) : null}
          {(!credit || editing) &&
            accounts.data?.filter((a) => !a.is_archived).length === 0 && (
              <p className="muted">
                Cadastre uma conta antes de lançar.{" "}
                <Link className="text-link" to="/configuracoes#contas">
                  Ir para configurações
                </Link>
              </p>
            )}
          <form
            className={credit && !editing ? "hidden" : "form-grid compact-form"}
            onSubmit={form.handleSubmit(submit)}
            noValidate
          >
            <fieldset className="transaction-types form-wide">
              <legend>Tipo de lançamento</legend>
              <div className="transaction-type-options">
                {Object.entries(kinds).map(([value, label]) => (
                  <label
                    className="transaction-type-option"
                    key={value}
                    data-kind={value}
                  >
                    <input
                      type="radio"
                      value={value}
                      {...kindField}
                      onChange={(event) => {
                        void kindField.onChange(event);
                        setNewCategory(null);
                        form.setValue("category", "");
                        form.setValue("destination", "");
                      }}
                    />
                    <span className="transaction-type-label">
                      <DirectionIcon kind={value} />
                      {label}
                    </span>
                  </label>
                ))}
              </div>
            </fieldset>
            <div>
              <label htmlFor="tx-amount">Valor em reais</label>
              <div className="money-field">
                <span aria-hidden="true">R$</span>
                <input
                  id="tx-amount"
                  inputMode="decimal"
                  placeholder="0,00"
                  aria-invalid={!!form.formState.errors.amount}
                  aria-describedby="tx-amount-error"
                  {...form.register("amount")}
                />
              </div>
              {form.formState.errors.amount && (
                <p id="tx-amount-error" className="error" role="alert">
                  {form.formState.errors.amount.message}
                </p>
              )}
            </div>
            <div className="form-wide">
              <label htmlFor="tx-description">Descrição</label>
              <input
                id="tx-description"
                maxLength={200}
                aria-invalid={!!form.formState.errors.description}
                aria-describedby="tx-description-error"
                {...form.register("description")}
              />
              {form.formState.errors.description && (
                <p id="tx-description-error" className="error" role="alert">
                  {form.formState.errors.description.message}
                </p>
              )}
            </div>
            <div>
              <label htmlFor="tx-date">Data do lançamento</label>
              <input
                id="tx-date"
                type="date"
                aria-invalid={!!form.formState.errors.date}
                aria-describedby="tx-date-error"
                {...form.register("date")}
              />
              {form.formState.errors.date && (
                <p id="tx-date-error" className="error" role="alert">
                  {form.formState.errors.date.message}
                </p>
              )}
            </div>
            <div>
              <label htmlFor="tx-account">
                {selectedKind === "transfer" ? "Conta de origem" : "Conta"}
              </label>
              <select
                id="tx-account"
                aria-invalid={!!form.formState.errors.account}
                aria-describedby="tx-account-error"
                {...form.register("account")}
              >
                <option value="">Selecione</option>
                {accounts.data
                  ?.filter(
                    (a) => !a.is_archived || a.id === editing?.account_id,
                  )
                  .map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name}
                      {a.is_archived ? " (arquivada)" : ""}
                    </option>
                  ))}
              </select>
              {form.formState.errors.account && (
                <p id="tx-account-error" className="error" role="alert">
                  {form.formState.errors.account.message}
                </p>
              )}
            </div>
            {selectedKind === "transfer" && (
              <div>
                <label htmlFor="tx-destination">Conta de destino</label>
                <select
                  id="tx-destination"
                  aria-invalid={!!form.formState.errors.destination}
                  aria-describedby="tx-destination-error"
                  {...form.register("destination")}
                >
                  <option value="">Selecione</option>
                  {accounts.data
                    ?.filter(
                      (a) =>
                        !a.is_archived ||
                        a.id === editing?.destination_account_id,
                    )
                    .map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.name}
                        {a.is_archived ? " (arquivada)" : ""}
                      </option>
                    ))}
                </select>
                {form.formState.errors.destination && (
                  <p id="tx-destination-error" className="error" role="alert">
                    {form.formState.errors.destination.message}
                  </p>
                )}
              </div>
            )}
            {showCategory && (
              <div>
                <label htmlFor="tx-category">Categoria</label>
                <select
                  id="tx-category"
                  value={selectedCategory}
                  {...form.register("category")}
                >
                  <option value="">Sem categoria</option>
                  {categories.data
                    ?.filter(
                      (c) =>
                        c.kind === selectedKind &&
                        (!c.is_archived || c.id === editing?.category_id),
                    )
                    .map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                        {c.is_archived ? " (arquivada)" : ""}
                      </option>
                    ))}
                </select>
                {newCategory === null ? (
                  <button
                    type="button"
                    className="text-link"
                    onClick={() => {
                      setNewCategory("");
                      requestAnimationFrame(() =>
                        document.getElementById("new-category-name")?.focus(),
                      );
                    }}
                  >
                    Criar categoria
                  </button>
                ) : (
                  <div className="inline-category">
                    <label htmlFor="new-category-name">Nome da categoria</label>
                    <input
                      id="new-category-name"
                      maxLength={100}
                      value={newCategory}
                      onChange={(event) => setNewCategory(event.target.value)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter") {
                          event.preventDefault();
                          submitCategory();
                        }
                      }}
                    />
                    <div className="actions">
                      <button
                        type="button"
                        className="text-link"
                        disabled={
                          createCategory.isPending || !newCategory.trim()
                        }
                        onClick={submitCategory}
                      >
                        Salvar categoria
                      </button>
                      <button
                        type="button"
                        className="text-link"
                        onClick={() => setNewCategory(null)}
                      >
                        Cancelar
                      </button>
                    </div>
                    {createCategory.isError && (
                      <p role="alert" className="error">
                        {createCategory.error.message}
                      </p>
                    )}
                  </div>
                )}
              </div>
            )}
            <div>
              <label htmlFor="tx-method">Método</label>
              <select id="tx-method" {...form.register("method")}>
                <option value="pix">PIX</option>
                <option value="debit">Débito</option>
                <option value="cash">Dinheiro</option>
                <option value="boleto">Boleto</option>
                <option value="bank_transfer">Transferência</option>
                <option value="other">Outro</option>
              </select>
              <p className="hint">
                Cartão de crédito será incluído na fase de cartões.
              </p>
            </div>
            <details className="form-wide">
              <summary>Mais detalhes</summary>
              <div className="form-grid">
                <div>
                  <label htmlFor="tx-status">Situação</label>
                  <select id="tx-status" {...form.register("status")}>
                    {Object.entries(statuses).map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </select>
                </div>
                {selectedStatus === "settled" && (
                  <div>
                    <label htmlFor="tx-settlement">
                      Data efetiva de pagamento ou recebimento (opcional)
                    </label>
                    <input
                      id="tx-settlement"
                      type="date"
                      max={today()}
                      {...form.register("settlement")}
                    />
                    <p className="hint">
                      Em branco, usamos a data do lançamento.
                    </p>
                  </div>
                )}
                <div>
                  <label htmlFor="tx-due">Vencimento (opcional)</label>
                  <input id="tx-due" type="date" {...form.register("due")} />
                </div>
                <div>
                  <label htmlFor="tx-notes">Observação (opcional)</label>
                  <input
                    id="tx-notes"
                    maxLength={1000}
                    {...form.register("notes")}
                  />
                </div>
              </div>
            </details>
            <p className="hint form-wide">
              Por padrão, o lançamento é considerado pago ou recebido na data
              informada. Altere a situação e a data efetiva em “Mais detalhes”.
            </p>
            {mutation.isError && (
              <p className="error" role="alert">
                Não foi possível salvar. Confira a conta, as datas e os dados; o
                formulário foi preservado.
              </p>
            )}
            {mutation.isSuccess && (
              <p className="success" role="status">
                Lançamento salvo. Você pode adicionar outro.
              </p>
            )}
            <div className="actions form-wide">
              <Button
                type="submit"
                disabled={
                  mutation.isPending ||
                  accounts.isPending ||
                  categories.isPending
                }
              >
                {mutation.isPending
                  ? "Salvando…"
                  : editing
                    ? "Salvar alterações"
                    : selectedKind === "expense"
                      ? "Salvar despesa"
                      : selectedKind === "income"
                        ? "Salvar receita"
                        : "Salvar lançamento"}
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
        </section>
      )}
      <section className="section-block" id="transaction-history">
        <h2>Seus lançamentos</h2>
        <div className="actions">
          <Link className="text-link" to="/configuracoes#dados">
            Exportar transações
          </Link>
          <Link className="text-link" to="/cartoes#faturas">
            Consultar compras no crédito nas faturas
          </Link>
        </div>
        <div className="form-grid">
          <div>
            <label htmlFor="search">Buscar descrição</label>
            <input
              id="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </div>
          <details>
            <summary>
              Filtros de lançamentos comuns{" "}
              {activeFilterCount > 0 && `(${activeFilterCount} ativos)`}
            </summary>
            <div className="category-form">
              <div>
                <label htmlFor="filter-start">De</label>
                <input
                  id="filter-start"
                  type="date"
                  value={filters.start}
                  onChange={(event) => filter("start", event.target.value)}
                />
              </div>
              <div>
                <label htmlFor="filter-end">Até</label>
                <input
                  id="filter-end"
                  type="date"
                  value={filters.end}
                  onChange={(event) => filter("end", event.target.value)}
                />
              </div>
              <div>
                <label htmlFor="filter-kind">Tipo</label>
                <select
                  id="filter-kind"
                  value={filters.kind}
                  onChange={(event) => filter("kind", event.target.value)}
                >
                  <option value="">Todos</option>
                  {Object.entries(kinds).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="filter-category">Categoria</label>
                <select
                  id="filter-category"
                  value={filters.category_id}
                  onChange={(event) =>
                    filter("category_id", event.target.value)
                  }
                >
                  <option value="">Todas</option>
                  {categories.data?.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name} · {c.kind === "income" ? "Receita" : "Despesa"}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="filter-account">Conta</label>
                <select
                  id="filter-account"
                  value={filters.account_id}
                  onChange={(event) => filter("account_id", event.target.value)}
                >
                  <option value="">Todas</option>
                  {accounts.data?.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="filter-status">Situação</label>
                <select
                  id="filter-status"
                  value={filters.status}
                  onChange={(event) => filter("status", event.target.value)}
                >
                  <option value="">Todas</option>
                  {Object.entries(statuses).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="filter-method">Método</label>
                <select
                  id="filter-method"
                  value={filters.payment_method}
                  onChange={(event) =>
                    filter("payment_method", event.target.value)
                  }
                >
                  <option value="">Todos</option>
                  <option value="pix">PIX</option>
                  <option value="debit">Débito</option>
                  <option value="cash">Dinheiro</option>
                  <option value="boleto">Boleto</option>
                  <option value="bank_transfer">Transferência</option>
                  <option value="other">Outro</option>
                </select>
              </div>
            </div>
          </details>
          {(search || activeFilterCount > 0) && (
            <button
              type="button"
              className="text-link"
              onClick={() => {
                setSearch("");
                setFilters({
                  start: "",
                  end: "",
                  kind: "",
                  category_id: "",
                  account_id: "",
                  status: "",
                  payment_method: "",
                });
              }}
            >
              Limpar busca e filtros
            </button>
          )}
        </div>
        {listing.isPending && <p role="status">Carregando lançamentos…</p>}
        {listing.isError && (
          <p className="error" role="alert">
            Não foi possível carregar lançamentos. Confira o período.{" "}
            <button
              type="button"
              className="text-link"
              onClick={() => void listing.refetch()}
            >
              Tentar novamente
            </button>
          </p>
        )}
        {listing.data && (
          <>
            <p className="hint">
              Totais liquidados de lançamentos comuns: receitas{" "}
              {formatMoney(listing.data.totals_minor.income)} · despesas{" "}
              {formatMoney(listing.data.totals_minor.expense)} · aportes{" "}
              {formatMoney(listing.data.totals_minor.investment_contribution)} ·
              resgates{" "}
              {formatMoney(listing.data.totals_minor.investment_withdrawal)}.
              Transferências não entram nesses totais.
            </p>
            {listing.data.items.length === 0 ? (
              <p className="muted">
                Nenhum lançamento comum encontrado. Adicione um ou altere os
                filtros.
              </p>
            ) : (
              <ul className="category-list">
                {listing.data.items.map((item) => (
                  <li key={item.id}>
                    <div>
                      <strong className="transaction-title">
                        <DirectionIcon kind={item.kind} />
                        {item.description}
                      </strong>
                      <span>
                        {item.transaction_date.split("-").reverse().join("/")} ·{" "}
                        {kinds[item.kind]} · {statuses[item.status]} ·{" "}
                        {accounts.data?.find((a) => a.id === item.account_id)
                          ?.name ?? "Conta"}
                        {item.destination_account_id
                          ? ` → ${accounts.data?.find((a) => a.id === item.destination_account_id)?.name ?? "Conta de destino"}`
                          : ""}
                        {" · "}
                        {
                          {
                            pix: "PIX",
                            debit: "Débito",
                            cash: "Dinheiro",
                            boleto: "Boleto",
                            bank_transfer: "Transferência",
                            other: "Outro",
                          }[item.payment_method]
                        }
                      </span>
                      <span>
                        {formatMoney(item.amount_minor)}
                        {item.category_id
                          ? ` · ${categories.data?.find((c) => c.id === item.category_id)?.name ?? "Categoria"}`
                          : item.kind === "expense" || item.kind === "income"
                            ? " · Sem categoria"
                            : ""}
                      </span>
                    </div>
                    <div className="category-actions">
                      <button type="button" onClick={() => edit(item)}>
                        Editar
                      </button>
                      <button
                        type="button"
                        disabled={remove.isPending}
                        onClick={() => {
                          if (
                            window.confirm(
                              "Excluir este lançamento? Esta ação não pode ser desfeita.",
                            )
                          )
                            remove.mutate(item.id);
                        }}
                      >
                        Excluir
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
        {search.trim() && (
          <section className="credit-search">
            <h3>Compras no crédito</h3>
            <p className="hint">
              Resultados por descrição. Os filtros acima são dos lançamentos
              comuns.
            </p>
            {cardSearch.isPending && (
              <p role="status">Buscando compras no crédito…</p>
            )}
            {cardSearch.isError && (
              <p role="alert">
                Não foi possível buscar compras.{" "}
                <button
                  type="button"
                  className="text-link"
                  onClick={() => void cardSearch.refetch()}
                >
                  Tentar novamente
                </button>
              </p>
            )}
            {cardSearch.data &&
              (creditMatches.length ? (
                <ul className="category-list">
                  {creditMatches.map(({ invoice, item }) => (
                    <li key={item.id}>
                      <div>
                        <strong className="transaction-title">
                          <DirectionIcon kind="expense" />
                          {item.description}
                        </strong>
                        <span>
                          {invoice.card_name} · parcela {item.number}/
                          {item.installment_count} ·{" "}
                          {formatMoney(item.amount_minor)}
                          {item.cancelled ? " · Cancelada" : ""}
                        </span>
                        <span>
                          Vencimento{" "}
                          {invoice.due_date.split("-").reverse().join("/")}
                        </span>
                      </div>
                      <Link
                        className="text-link"
                        to={`/cartoes?fatura=${invoice.id}#faturas`}
                      >
                        Abrir fatura
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="muted">Nenhuma compra no crédito encontrada.</p>
              ))}
          </section>
        )}
        {remove.isError && (
          <p className="error" role="alert">
            Não foi possível excluir o lançamento.
          </p>
        )}
        {remove.isSuccess && (
          <p className="success" role="status">
            Lançamento excluído.
          </p>
        )}
      </section>
    </section>
  );
}
