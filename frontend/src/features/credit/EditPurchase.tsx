import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { MoneyField, amountText } from "@/components/ui/money-field";
import { request } from "@/lib/api";
import { formatMoney, moneyInput, parseMoney } from "@/lib/money";
import { getCategories, write } from "./api";

type Edit = {
  description: string;
  amount_minor: number;
  category_id: number | null;
};
type Purchase = Edit & { id: number; installment_count: number };
type Impact = {
  before: Purchase;
  after: Edit;
  installments: {
    id: number;
    number: number;
    due_date: string;
    old_amount_minor: number;
    new_amount_minor: number;
  }[];
};
const schema = z.object({
  description: z.string().trim().min(1, "Informe a descrição.").max(200),
  amount: amountText,
  category: z.string(),
});
type Values = z.infer<typeof schema>;

export function EditPurchase({ id }: { id: number }) {
  const [open, setOpen] = useState(false);
  return (
    <div>
      <button
        className="text-link"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        {open ? "Fechar edição da compra" : "Editar compra"}
      </button>
      {open && <LoadPurchase id={id} close={() => setOpen(false)} />}
    </div>
  );
}

function LoadPurchase({ id, close }: { id: number; close: () => void }) {
  const purchase = useQuery({
    queryKey: ["purchase", id],
    queryFn: () => request<Purchase>(`/credit/purchases/${id}`),
    staleTime: 0,
  });
  if (purchase.isPending) return <p role="status">Carregando compra…</p>;
  if (purchase.isError)
    return (
      <p role="alert">
        {purchase.error.message}{" "}
        <button className="text-link" onClick={() => void purchase.refetch()}>
          Tentar novamente
        </button>
      </p>
    );
  return <PurchaseEditor purchase={purchase.data} close={close} />;
}

function PurchaseEditor({
  purchase,
  close,
}: {
  purchase: Purchase;
  close: () => void;
}) {
  const client = useQueryClient();
  const categories = useQuery({
    queryKey: ["categories"],
    queryFn: getCategories,
  });
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      description: purchase.description,
      amount: moneyInput(purchase.amount_minor),
      category:
        purchase.category_id === null ? "" : String(purchase.category_id),
    },
  });
  const path = `/credit/purchases/${purchase.id}`;
  const preview = useMutation({
    mutationFn: (edit: Edit) => write<Impact>(`${path}/preview`, edit),
  });
  const save = useMutation({
    mutationFn: (impact: Impact) =>
      write(
        path,
        {
          ...impact.after,
          confirmed_impact: impact,
        },
        "PUT",
      ),
    onSuccess: async () => {
      await client.invalidateQueries();
      close();
    },
  });
  return (
    <section aria-label="Editar compra no crédito">
      <p>
        A alteração se aplica à compra inteira e redistribui o total em{" "}
        {purchase.installment_count} parcela(s), preservando as faturas e datas
        existentes. Compras com parcelas pagas ou canceladas têm a edição
        bloqueada.
      </p>
      <form
        className="form-grid"
        onChange={() => {
          preview.reset();
          save.reset();
        }}
        onSubmit={form.handleSubmit((values) => {
          save.reset();
          preview.mutate({
            description: values.description,
            amount_minor: parseMoney(values.amount)!,
            category_id: values.category ? Number(values.category) : null,
          });
        })}
      >
        <fieldset disabled={preview.isPending || save.isPending}>
          <label>
            Descrição da compra
            <input {...form.register("description")} maxLength={200} required />
          </label>
          <label>
            Valor total da compra (R$)
            <MoneyField field={form.register("amount")} required />
          </label>
          <label>
            Categoria da compra
            <select {...form.register("category")} disabled={!categories.data}>
              <option value="">Sem categoria</option>
              {categories.data
                ?.filter(
                  (c) =>
                    (c.kind === "expense" && !c.is_archived) ||
                    c.id === purchase.category_id,
                )
                .map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                    {c.is_archived ? " · Arquivada" : ""}
                  </option>
                ))}
            </select>
          </label>
          {categories.isError && (
            <p role="alert">
              Falha ao carregar categorias.{" "}
              <button
                type="button"
                className="text-link"
                onClick={() => void categories.refetch()}
              >
                Tentar novamente
              </button>
            </p>
          )}
          {Object.values(form.formState.errors).map((e) => (
            <p role="alert" className="error" key={e.message}>
              {e.message}
            </p>
          ))}
          <Button type="submit" disabled={!categories.data}>
            Revisar edição da compra
          </Button>
        </fieldset>
      </form>
      {preview.isError && (
        <p role="alert" className="error">
          {preview.error.message}
        </p>
      )}
      {save.isError && (
        <p role="alert" className="error">
          {save.error.message}
        </p>
      )}
      {preview.data && (
        <div>
          <p>
            Total de {formatMoney(preview.data.before.amount_minor)} para{" "}
            {formatMoney(preview.data.after.amount_minor)}.
          </p>
          <ul>
            {preview.data.installments.map((part) => (
              <li key={part.id}>
                Parcela {part.number} · vence{" "}
                {part.due_date.split("-").reverse().join("/")} ·{" "}
                {formatMoney(part.old_amount_minor)} →{" "}
                {formatMoney(part.new_amount_minor)}
              </li>
            ))}
          </ul>
          <Button
            disabled={save.isPending}
            onClick={() => {
              if (preview.data) save.mutate(preview.data);
            }}
          >
            Confirmar edição da compra
          </Button>
        </div>
      )}
      <button className="text-link" disabled={save.isPending} onClick={close}>
        Cancelar edição da compra
      </button>
    </section>
  );
}
