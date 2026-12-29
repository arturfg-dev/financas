import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useSearchParams } from "react-router-dom";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { MoneyField, amountText } from "@/components/ui/money-field";
import { getAccounts } from "@/features/accounts/api";
import { request } from "@/lib/api";
import { formatMoney, moneyInput, parseMoney, today } from "@/lib/money";
import {
  getCards,
  write,
  type Card,
  type Invoice,
  type Installment,
} from "./api";

import { EditPurchase } from "./EditPurchase";

const day = z
  .string()
  .regex(/^(?:[1-9]|[12]\d|3[01])$/, "Use um dia de 1 a 31.");
const cardSchema = z.object({
  name: z.string().trim().min(1, "Informe o nome.").max(100),
  closing: day,
  due: day,
  limit: amountText.or(z.literal("")),
});
type CardValues = z.infer<typeof cardSchema>;
const defaults = { name: "", closing: "25", due: "5", limit: "" };
const dateLabel = (value: string) => value.split("-").reverse().join("/");
const statuses = {
  open: "Em aberto",
  partial: "Parcialmente paga",
  overdue: "Vencida",
  paid: "Paga",
  empty: "Sem itens ativos",
};

export function Cards() {
  const client = useQueryClient();
  const [params, setParams] = useSearchParams();
  const openInvoice = params.get("fatura");
  const [editing, setEditing] = useState<Card | null>(null);
  const [cardFilter, setCardFilter] = useState("");
  const [month, setMonth] = useState("");
  const cards = useQuery({
    queryKey: ["cards"],
    queryFn: getCards,
    retry: false,
  });
  const invoices = useQuery({
    queryKey: ["invoices", cardFilter],
    queryFn: () =>
      request<Invoice[]>(
        `/credit/invoices${cardFilter ? `?card_id=${cardFilter}` : ""}`,
      ),
    retry: false,
  });
  const requestedInvoiceLoaded =
    !!openInvoice &&
    !!invoices.data?.some((invoice) => String(invoice.id) === openInvoice);
  useEffect(() => {
    if (requestedInvoiceLoaded)
      document
        .getElementById(`fatura-${openInvoice}`)
        ?.querySelector("summary")
        ?.focus();
  }, [openInvoice, requestedInvoiceLoaded]);
  const form = useForm<CardValues>({
    defaultValues: defaults,
    resolver: zodResolver(cardSchema),
  });
  const save = useMutation({
    mutationFn: ({ id, ...values }: Omit<Card, "id"> & { id?: number }) =>
      write<Card>(
        id ? `/credit/cards/${id}` : "/credit/cards",
        values,
        id ? "PUT" : "POST",
      ),
    onSuccess: async () => {
      setEditing(null);
      form.reset(defaults);
      await Promise.all([
        client.invalidateQueries({ queryKey: ["cards"] }),
        client.invalidateQueries({ queryKey: ["invoices"] }),
        client.invalidateQueries({ queryKey: ["dashboard"] }),
      ]);
    },
  });

  const visibleInvoices = invoices.data?.filter(
    (invoice) =>
      (!openInvoice || String(invoice.id) === openInvoice) &&
      (!month || invoice.due_date.startsWith(month)),
  );
  return (
    <section className="page">
      <h1>Cartões e faturas</h1>
      <Link className="text-link" to="/transacoes?modo=credito#new-transaction">
        Registrar compra no crédito
      </Link>
      <section className="section-block">
        <h2>{editing ? `Editar ${editing.name}` : "Cadastrar cartão"}</h2>
        <form
          className="form-grid"
          onSubmit={form.handleSubmit((values) =>
            save.mutate({
              id: editing?.id,
              name: values.name,
              closing_day: Number(values.closing),
              due_day: Number(values.due),
              limit_minor: parseMoney(values.limit),
              is_archived: editing?.is_archived ?? false,
            }),
          )}
        >
          <label>
            Nome do cartão
            <input {...form.register("name")} maxLength={100} required />
          </label>
          <label>
            Dia de fechamento
            <input
              type="number"
              {...form.register("closing")}
              min="1"
              max="31"
              required
            />
          </label>
          <label>
            Dia de vencimento
            <input
              type="number"
              {...form.register("due")}
              min="1"
              max="31"
              required
            />
          </label>
          <label>
            Limite opcional (R$)
            <MoneyField field={form.register("limit")} placeholder="1.000,00" />
          </label>
          {Object.values(form.formState.errors).map((error) => (
            <p className="error" role="alert" key={error.message}>
              {error.message}
            </p>
          ))}
          {save.isError && (
            <p className="error" role="alert">
              {save.error.message}
            </p>
          )}
          {save.isSuccess && <p role="status">Cartão salvo.</p>}
          <div className="actions">
            <Button type="submit" disabled={save.isPending}>
              Salvar cartão
            </Button>
            {editing && (
              <button
                type="button"
                className="text-link"
                onClick={() => {
                  setEditing(null);
                  form.reset(defaults);
                }}
              >
                Cancelar edição
              </button>
            )}
          </div>
        </form>
        {cards.isPending && <p role="status">Carregando cartões…</p>}
        {cards.isError && (
          <p role="alert">
            Falha ao carregar cartões.{" "}
            <button className="text-link" onClick={() => void cards.refetch()}>
              Tentar novamente
            </button>
          </p>
        )}
        {cards.data?.length === 0 && (
          <p className="muted">Nenhum cartão cadastrado.</p>
        )}
        <ul className="category-list">
          {cards.data?.map((card) => (
            <li key={card.id}>
              <div>
                <strong>{card.name}</strong>
                <span>
                  Fecha dia {card.closing_day} · vence dia {card.due_day}
                  {card.is_archived ? " · Arquivado" : ""}
                </span>
                {card.limit_minor !== null && (
                  <span>Limite {formatMoney(card.limit_minor)}</span>
                )}
              </div>
              <div className="actions">
                <button
                  className="text-link"
                  onClick={() => {
                    setEditing(card);
                    form.reset({
                      name: card.name,
                      closing: String(card.closing_day),
                      due: String(card.due_day),
                      limit: moneyInput(card.limit_minor),
                    });
                    form.setFocus("name");
                  }}
                >
                  Editar
                </button>
                <button
                  className="text-link"
                  disabled={save.isPending}
                  onClick={() =>
                    save.mutate({ ...card, is_archived: !card.is_archived })
                  }
                >
                  {card.is_archived ? "Restaurar" : "Arquivar"}
                </button>
              </div>
            </li>
          ))}
        </ul>
      </section>
      <section className="section-block" id="faturas">
        <h2>Faturas</h2>
        {openInvoice && (
          <button className="text-link" onClick={() => setParams({})}>
            Ver todas as faturas
          </button>
        )}
        <div className="form-grid">
          <label>
            Cartão da fatura
            <select
              value={cardFilter}
              onChange={(event) => setCardFilter(event.target.value)}
            >
              <option value="">Todos os cartões</option>
              {cards.data?.map((card) => (
                <option key={card.id} value={card.id}>
                  {card.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Mês de vencimento
            <input
              type="month"
              value={month}
              onChange={(event) => setMonth(event.target.value)}
            />
          </label>
        </div>
        {invoices.isPending && <p role="status">Carregando faturas…</p>}
        {invoices.isError && (
          <p role="alert">
            Falha ao carregar faturas.{" "}
            <button
              className="text-link"
              onClick={() => void invoices.refetch()}
            >
              Tentar novamente
            </button>
          </p>
        )}
        {visibleInvoices?.length === 0 && (
          <p className="muted">Nenhuma fatura para estes filtros.</p>
        )}
        {visibleInvoices?.map((invoice) => (
          <InvoiceDetails
            key={invoice.id}
            invoice={invoice}
            initiallyOpen={String(invoice.id) === openInvoice}
          />
        ))}
      </section>
    </section>
  );
}

function InvoiceDetails({
  invoice,
  initiallyOpen,
}: {
  invoice: Invoice;
  initiallyOpen: boolean;
}) {
  const [paying, setPaying] = useState(false);
  return (
    <details
      className="invoice-details"
      id={`fatura-${invoice.id}`}
      open={initiallyOpen || undefined}
    >
      <summary>
        {invoice.card_name} · vence {dateLabel(invoice.due_date)} ·{" "}
        {statuses[invoice.status]} · saldo{" "}
        {formatMoney(invoice.outstanding_minor)}
      </summary>
      <p className="hint">
        Fechou em {dateLabel(invoice.closing_date)}. Total{" "}
        {formatMoney(invoice.amount_minor)} · pago{" "}
        {formatMoney(invoice.paid_minor)}.
      </p>
      <ul className="category-list">
        {invoice.items.map((item) => (
          <li key={item.id}>
            <div>
              <strong>{item.description}</strong>
              <span>
                Parcela {item.number}/{item.installment_count} ·{" "}
                {formatMoney(item.amount_minor)} ·{" "}
                {item.cancelled
                  ? "Cancelada"
                  : item.paid_minor === "0"
                    ? "Em aberto"
                    : `Pago ${formatMoney(item.paid_minor)}`}
              </span>
              <span>
                Compra em {dateLabel(item.purchase_date)} · total{" "}
                {formatMoney(item.plan_total_minor)}
              </span>
              <EditPurchase id={item.plan_id} />
              {!item.cancelled && item.paid_minor === "0" && (
                <InstallmentChange item={item} due={invoice.due_date} />
              )}
            </div>
          </li>
        ))}
      </ul>
      {invoice.payments.length > 0 && (
        <>
          <h3>Pagamentos registrados</h3>
          <ul className="category-list">
            {invoice.payments.map((payment) => (
              <li key={payment.id}>
                {dateLabel(payment.paid_date)} ·{" "}
                {formatMoney(payment.amount_minor)}
              </li>
            ))}
          </ul>
        </>
      )}
      {invoice.outstanding_minor !== "0" && (
        <button
          className="text-link"
          onClick={() => setPaying(!paying)}
          aria-expanded={paying}
        >
          {paying ? "Fechar pagamento" : "Registrar pagamento"}
        </button>
      )}
      {paying && invoice.outstanding_minor !== "0" && (
        <PaymentForm invoice={invoice} />
      )}
    </details>
  );
}

const paymentSchema = z.object({
  account: z.string().min(1),
  date: z.string().min(1),
  amount: amountText,
});

function PaymentForm({ invoice }: { invoice: Invoice }) {
  const client = useQueryClient();
  const accounts = useQuery({
    queryKey: ["accounts"],
    queryFn: getAccounts,
    retry: false,
  });
  const form = useForm<z.infer<typeof paymentSchema>>({
    resolver: zodResolver(paymentSchema),
    defaultValues: { account: "", date: today(), amount: "" },
  });
  const pay = useMutation({
    mutationFn: (values: z.infer<typeof paymentSchema>) =>
      write<Invoice>(`/credit/invoices/${invoice.id}/payments`, {
        account_id: Number(values.account),
        paid_date: values.date,
        amount_minor: parseMoney(values.amount),
      }),
    onSuccess: async () => {
      form.reset();
      await Promise.all([
        client.invalidateQueries({ queryKey: ["invoices"] }),
        client.invalidateQueries({ queryKey: ["accounts"] }),
        client.invalidateQueries({ queryKey: ["dashboard"] }),
      ]);
    },
  });
  return (
    <form
      className="form-grid"
      onSubmit={form.handleSubmit((values) => pay.mutate(values))}
    >
      <p className="hint">O pagamento reduz o saldo da conta e da fatura.</p>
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
      {accounts.data?.every((account) => account.is_archived) && (
        <p className="muted">
          Cadastre uma conta ativa para registrar o pagamento.
        </p>
      )}
      <label>
        Conta de origem
        <select {...form.register("account")} required>
          <option value="">Selecione</option>
          {accounts.data
            ?.filter((account) => !account.is_archived)
            .map((account) => (
              <option key={account.id} value={account.id}>
                {account.name}
              </option>
            ))}
        </select>
      </label>
      <label>
        Data do pagamento
        <input type="date" {...form.register("date")} max={today()} required />
      </label>
      <label>
        Valor pago (R$)
        <MoneyField field={form.register("amount")} required />
      </label>
      {form.formState.errors.amount && (
        <p role="alert" className="error">
          {form.formState.errors.amount.message}
        </p>
      )}
      {pay.isError && (
        <p role="alert" className="error">
          {pay.error.message}
        </p>
      )}
      {pay.isSuccess && <p role="status">Pagamento registrado.</p>}
      <div>
        <Button type="submit" disabled={pay.isPending}>
          Confirmar pagamento
        </Button>
      </div>
    </form>
  );
}

type Change = { action: "move" | "cancel"; cycle: string | null };
type Impact = {
  old_cycle: string;
  new_cycle: string | null;
  old_closing_date: string;
  new_closing_date: string | null;
  old_due_date: string;
  new_due_date: string | null;
  old_remaining_minor: string;
  new_remaining_minor: string | null;
};

function InstallmentChange({ item, due }: { item: Installment; due: string }) {
  const client = useQueryClient();
  const [action, setAction] = useState<Change["action"]>("move");
  const [cycle, setCycle] = useState("");
  const path = `/credit/installments/${item.id}`;
  const preview = useMutation({
    mutationFn: (change: Change) => write<Impact>(`${path}/preview`, change),
  });
  const apply = useMutation({
    mutationFn: ({ change, impact }: { change: Change; impact: Impact }) =>
      write(`${path}/change`, { ...change, confirmed_impact: impact }),
    onSuccess: async () => {
      preview.reset();
      await Promise.all([
        client.invalidateQueries({ queryKey: ["invoices"] }),
        client.invalidateQueries({ queryKey: ["dashboard"] }),
      ]);
    },
  });
  return (
    <details>
      <summary>Corrigir parcela</summary>
      <form
        className="form-grid"
        onSubmit={(event) => {
          event.preventDefault();
          apply.reset();
          preview.mutate({
            action,
            cycle: action === "move" ? `${cycle}-01` : null,
          });
        }}
      >
        <label>
          Alteração
          <select
            value={action}
            onChange={(event) => {
              setAction(event.target.value === "cancel" ? "cancel" : "move");
              preview.reset();
            }}
          >
            <option value="move">Mover para outra fatura</option>
            {due >= today() && <option value="cancel">Cancelar parcela</option>}
          </select>
        </label>
        {action === "move" && (
          <label>
            Novo mês de fechamento
            <input
              type="month"
              value={cycle}
              onChange={(event) => {
                setCycle(event.target.value);
                preview.reset();
              }}
              required
            />
          </label>
        )}
        <div>
          <Button type="submit" disabled={preview.isPending || apply.isPending}>
            Revisar impacto
          </Button>
        </div>
      </form>
      {preview.isError && (
        <p role="alert" className="error">
          {preview.error.message}
        </p>
      )}
      {apply.isError && (
        <p role="alert" className="error">
          {apply.error.message}
        </p>
      )}
      {apply.isSuccess && <p role="status">Alteração registrada.</p>}
      {preview.data && preview.variables && (
        <div>
          <p>
            Saldo da fatura com fechamento em{" "}
            {dateLabel(preview.data.old_closing_date)} e vencimento em{" "}
            {dateLabel(preview.data.old_due_date)} após a alteração{" "}
            {formatMoney(preview.data.old_remaining_minor)}.
          </p>
          {preview.data.new_due_date &&
            preview.data.new_remaining_minor !== null && (
              <p>
                Novo fechamento em{" "}
                {preview.data.new_closing_date &&
                  dateLabel(preview.data.new_closing_date)}{" "}
                · vencimento em {dateLabel(preview.data.new_due_date)} · saldo
                da fatura {formatMoney(preview.data.new_remaining_minor)}.
              </p>
            )}
          <Button
            type="button"
            disabled={apply.isPending}
            onClick={() => {
              if (preview.data && preview.variables)
                apply.mutate({
                  change: preview.variables,
                  impact: preview.data,
                });
            }}
          >
            Confirmar alteração
          </Button>
        </div>
      )}
    </details>
  );
}
