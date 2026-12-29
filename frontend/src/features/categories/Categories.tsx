import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { request } from "@/lib/api";

type Category = {
  id: number;
  name: string;
  kind: "income" | "expense";
  is_archived: boolean;
  sort_order: number;
};
const schema = z.object({
  name: z
    .string()
    .trim()
    .min(1, "Informe um nome.")
    .max(100, "Use até 100 caracteres."),
  kind: z.enum(["income", "expense"]),
});
type Values = z.infer<typeof schema>;

export function Categories() {
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<Category | null>(null);
  const categories = useQuery({
    queryKey: ["categories"],
    queryFn: () => request<Category[]>("/categories"),
    retry: false,
  });
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { name: "", kind: "expense" },
  });
  const mutation = useMutation({
    mutationFn: ({
      path,
      method,
      body,
    }: {
      path: string;
      method: "POST" | "PUT";
      body: unknown;
    }) =>
      request<Category | Category[]>(path, {
        method,
        body: JSON.stringify(body),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["categories"] });
    },
  });
  const submit = (values: Values) => {
    mutation.mutate(
      {
        path: editing ? `/categories/${editing.id}` : "/categories",
        method: editing ? "PUT" : "POST",
        body: {
          ...values,
          is_archived: editing?.is_archived ?? false,
          sort_order: editing?.sort_order ?? categories.data?.length ?? 0,
        },
      },
      {
        onSuccess: () => {
          setEditing(null);
          form.reset({ name: "", kind: "expense" });
        },
      },
    );
  };
  const edit = (category: Category) => {
    setEditing(category);
    form.reset({ name: category.name, kind: category.kind });
  };
  const move = (index: number, direction: number) => {
    const ids = categories.data?.map((item) => item.id) ?? [];
    const target = index + direction;
    if (target < 0 || target >= ids.length) return;
    [ids[index], ids[target]] = [ids[target], ids[index]];
    mutation.mutate({
      path: "/categories/order",
      method: "PUT",
      body: { ids },
    });
  };

  return (
    <section className="section-block">
      <h2>Categorias</h2>
      <p className="muted">Organize suas receitas e despesas do seu jeito.</p>
      <form
        className="category-form"
        onSubmit={form.handleSubmit(submit)}
        noValidate
      >
        <div>
          <label htmlFor="category-name">Nome da categoria</label>
          <input
            id="category-name"
            aria-invalid={!!form.formState.errors.name}
            aria-describedby="category-error"
            {...form.register("name")}
          />
          {form.formState.errors.name && (
            <p id="category-error" className="error" role="alert">
              {form.formState.errors.name.message}
            </p>
          )}
        </div>
        <div>
          <label htmlFor="category-kind">Tipo</label>
          <select id="category-kind" {...form.register("kind")}>
            <option value="expense">Despesa</option>
            <option value="income">Receita</option>
          </select>
        </div>
        <div className="actions">
          <Button type="submit" disabled={mutation.isPending}>
            {editing ? "Salvar categoria" : "Adicionar categoria"}
          </Button>
          {editing && (
            <button
              type="button"
              className="text-link"
              onClick={() => {
                setEditing(null);
                form.reset({ name: "", kind: "expense" });
              }}
            >
              Cancelar edição
            </button>
          )}
        </div>
      </form>
      {mutation.isError && (
        <p className="error" role="alert">
          Não foi possível salvar a categoria. Tente novamente.
        </p>
      )}
      {mutation.isSuccess && (
        <p className="success" role="status">
          Categoria atualizada.
        </p>
      )}
      {categories.isPending && <p role="status">Carregando categorias…</p>}
      {categories.isError && (
        <div role="alert">
          <p>Não foi possível carregar as categorias.</p>
          <button
            type="button"
            className="text-link"
            onClick={() => void categories.refetch()}
          >
            Tentar novamente
          </button>
        </div>
      )}
      {categories.isSuccess && categories.data.length === 0 && (
        <p className="muted">
          Nenhuma categoria cadastrada. Adicione a primeira acima.
        </p>
      )}
      {categories.data && (
        <ul className="category-list">
          {categories.data.map((category, index) => (
            <li key={category.id}>
              <div>
                <strong>{category.name}</strong>
                <span>
                  {category.kind === "income" ? "Receita" : "Despesa"}
                  {category.is_archived ? " · Arquivada" : ""}
                </span>
              </div>
              <div className="category-actions">
                <button
                  type="button"
                  aria-label={`Mover ${category.name} para cima`}
                  disabled={index === 0 || mutation.isPending}
                  onClick={() => move(index, -1)}
                >
                  ↑
                </button>
                <button
                  type="button"
                  aria-label={`Mover ${category.name} para baixo`}
                  disabled={
                    index === categories.data.length - 1 || mutation.isPending
                  }
                  onClick={() => move(index, 1)}
                >
                  ↓
                </button>
                <button type="button" onClick={() => edit(category)}>
                  Editar
                </button>
                <button
                  type="button"
                  disabled={mutation.isPending}
                  onClick={() =>
                    mutation.mutate({
                      path: `/categories/${category.id}`,
                      method: "PUT",
                      body: {
                        name: category.name,
                        kind: category.kind,
                        is_archived: !category.is_archived,
                        sort_order: category.sort_order,
                      },
                    })
                  }
                >
                  {category.is_archived ? "Restaurar" : "Arquivar"}
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
