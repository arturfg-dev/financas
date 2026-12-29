import { request } from "@/lib/api";

export type Card = {
  id: number;
  name: string;
  closing_day: number;
  due_day: number;
  limit_minor: number | null;
  is_archived: boolean;
};

export type Installment = {
  id: number;
  plan_id: number;
  description: string;
  number: number;
  installment_count: number;
  purchase_date: string;
  plan_total_minor: number;
  amount_minor: number;
  paid_minor: string;
  cancelled: boolean;
};

export type Invoice = {
  id: number;
  card_id: number;
  card_name: string;
  cycle: string;
  closing_date: string;
  due_date: string;
  amount_minor: string;
  paid_minor: string;
  outstanding_minor: string;
  status: "empty" | "paid" | "overdue" | "partial" | "open";
  items: Installment[];
  payments: {
    id: number;
    account_id: number;
    paid_date: string;
    amount_minor: number;
  }[];
};

export type Category = {
  id: number;
  name: string;
  kind: "income" | "expense";
  is_archived: boolean;
};

export const getCards = () => request<Card[]>("/credit/cards");
export const getCategories = () => request<Category[]>("/categories");

export function write<T>(path: string, data: object, method = "POST") {
  return request<T>(path, { method, body: JSON.stringify(data) });
}
