import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { Link } from "react-router-dom";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { MoneyField, amountText } from "@/components/ui/money-field";
import { parseMoney, today } from "@/lib/money";
import { getCards, getCategories, write } from "./api";

const schema = z.object({
  card: z.string().min(1, "Selecione um cartão."),
  description: z.string().trim().min(1, "Informe a descrição.").max(200),
  amount: amountText,
  purchaseDate: z.string().min(1, "Informe a data."),
  installments: z
    .string()
    .regex(/^(?:[1-9]|[1-9]\d|1[01]\d|120)$/, "Informe de 1 a 120 parcelas."),
  category: z.string(),
});
type Values = z.infer<typeof schema>;
const defaults = (): Values => ({
  card: "",
  description: "",
  amount: "",
  purchaseDate: today(),
  installments: "1",
  category: "",
});

export function PurchaseForm() {
  const client = useQueryClient();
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
  const form = useForm<Values>({
    defaultValues: defaults(),
    resolver: zodResolver(schema),
  });
  const purchase = useMutation({
    mutationFn: (values: Values) =>
      write("/credit/purchases", {
        card_id: Number(values.card),
        description: values.description,
        amount_minor: parseMoney(values.amount),
        purchase_date: values.purchaseDate,
        installment_count: Number(values.installments),
        category_id: values.category ? Number(values.category) : null,
      }),
    onSuccess: async () => {
      form.reset(defaults());
      await Promise.all([
        client.invalidateQueries({ queryKey: ["invoices"] }),
        client.invalidateQueries({ queryKey: ["dashboard"] }),
      ]);
    },
  });
  if (cards.isPending || categories.isPending)
    return <p role="status">Carregando cartões e categorias…</p>;
  if (cards.isError || categories.isError)
    return (
      <p role="alert">
        Falha ao carregar cartões ou categorias.{" "}
        <button
          className="text-link"
          onClick={() => {
            void cards.refetch();
            void categories.refetch();
          }}
        >
          Tentar novamente
        </button>
      </p>
    );
  const active = cards.data.filter((card) => !card.is_archived);
  if (!active.length)
    return (
      <p className="muted">
        <Link className="text-link" to="/cartoes">
          Cadastre um cartão
        </Link>{" "}
        para lançar uma compra no crédito.
      </p>
    );

  return (
    <form
      className="form-grid"
      onSubmit={form.handleSubmit((values) => purchase.mutate(values))}
    >
      <label>
        Cartão
        <select {...form.register("card")} required>
          <option value="">Selecione</option>
          {active.map((card) => (
            <option key={card.id} value={card.id}>
              {card.name}
            </option>
          ))}
        </select>
      </label>
      <label>
        Descrição
        <input {...form.register("description")} required maxLength={200} />
      </label>
      <label>
        Valor total (R$)
        <MoneyField
          field={form.register("amount")}
          placeholder="1.000,00"
          required
        />
      </label>
      <label>
        Data da compra
        <input
          type="date"
          {...form.register("purchaseDate")}
          required
          max={today()}
        />
      </label>
      <label>
        Parcelas
        <input
          type="number"
          {...form.register("installments")}
          min="1"
          max="120"
          required
        />
      </label>
      <label>
        Categoria
        <select {...form.register("category")}>
          <option value="">Sem categoria</option>
          {categories.data
            .filter(
              (category) =>
                category.kind === "expense" && !category.is_archived,
            )
            .map((category) => (
              <option key={category.id} value={category.id}>
                {category.name}
              </option>
            ))}
        </select>
      </label>
      {Object.values(form.formState.errors).map((error) => (
        <p className="error" role="alert" key={error.message}>
          {error.message}
        </p>
      ))}
      {purchase.isError && (
        <p className="error" role="alert">
          {purchase.error.message}
        </p>
      )}
      {purchase.isSuccess && (
        <p role="status">
          Compra registrada.{" "}
          <Link className="text-link" to="/cartoes">
            Ver parcelas nas faturas
          </Link>
        </p>
      )}
      <div>
        <Button type="submit" disabled={purchase.isPending}>
          Registrar compra
        </Button>
      </div>
    </form>
  );
}
