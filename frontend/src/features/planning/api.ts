import { request } from "@/lib/api";

export type Horizon = 3 | 6 | 12;
export type Method =
  "pix" | "debit" | "cash" | "boleto" | "bank_transfer" | "other";

export type Purchase = {
  description: string;
  amount_minor: number;
  purchase_date: string;
  installment_count: number;
  first_due_date: string | null;
  down_payment_minor: number;
  account_id: number | null;
  card_id: number | null;
  payment_method: Method;
};

export type Scenario = Purchase & {
  id: number;
  name: string;
  horizon_months: Horizon;
  alert_threshold_minor: number;
  converted_date: string | null;
  converted_plan_id: number | null;
  converted_transaction_ids: number[];
};

export type Simulation = {
  purchase: Purchase;
  horizon_months: Horizon;
  alert_threshold_minor: number;
  comparison_id: number | null;
};

type Source =
  "commitment" | "invoice" | "recurring" | "main_income" | "purchase";

export type Line = {
  source: Source;
  description: string;
  direction: "in" | "out";
  amount_minor: string | null;
  original_date: string;
  projected_date: string;
  overdue: boolean;
  estimated: boolean;
  restricted: boolean;
};

type Alert = "negative" | "below_threshold" | null;

export type Month = {
  month: string;
  inflows_minor: string;
  outflows_minor: string;
  base_balance_minor: string | null;
  purchased_balance_minor: string | null;
  purchase_outflow_minor: string;
  difference_minor: string;
  base_alert: Alert;
  purchase_alert: Alert;
};

export type PaymentDate = {
  kind: "down_payment" | "installment";
  number: number;
  due_date: string;
  amount_minor: number;
  cycle: string | null;
};

export type Comparison = {
  scenario_name: string | null;
  purchase: Purchase;
  schedule: PaymentDate[];
  remaining_after_horizon_minor: string;
  convertible: boolean;
};

export type Projection = {
  reference_date: string;
  end_date: string;
  complete: boolean;
  opening_minor: string | null;
  realized_inflows_minor: string;
  realized_outflows_minor: string;
  alert_threshold_minor: string;
  balances: {
    account_id: number;
    name: string;
    amount_minor: string | null;
    restricted: boolean;
  }[];
  gaps: string[];
  assumptions: string[];
  lines: Line[];
  months: Month[];
  purchase: Comparison | null;
  alternative: Comparison | null;
  alternative_months: Month[] | null;
};

const path = "/planning";

export const getScenarios = () => request<Scenario[]>(`${path}/scenarios`);

export const getProjection = (horizon: Horizon, threshold: number) =>
  request<Projection>(
    `${path}/projection?horizon_months=${horizon}&alert_threshold_minor=${threshold}`,
  );

export const getSavedProjection = (id: number) =>
  request<Projection>(`${path}/scenarios/${id}/projection`);

export const simulatePurchase = (input: Simulation) =>
  request<Projection>(`${path}/simulate`, {
    method: "POST",
    body: JSON.stringify(input),
  });

export const saveScenario = (
  input: Purchase & {
    name: string;
    horizon_months: Horizon;
    alert_threshold_minor: number;
  },
) =>
  request<Scenario>(`${path}/scenarios`, {
    method: "POST",
    body: JSON.stringify(input),
  });

export const renameScenario = (id: number, name: string) =>
  request<Scenario>(`${path}/scenarios/${id}`, {
    method: "PUT",
    body: JSON.stringify({ name }),
  });

export function removeScenario(id: number) {
  return request<void>(`${path}/scenarios/${id}`, { method: "DELETE" });
}

export const convertScenario = (id: number, schedule: PaymentDate[]) =>
  request<Scenario>(`${path}/scenarios/${id}/convert`, {
    method: "POST",
    body: JSON.stringify({ confirmed: true, schedule }),
  });

export const dateLabel = (value: string) =>
  value.split("-").reverse().join("/");
