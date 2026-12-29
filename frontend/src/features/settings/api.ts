import { request } from "@/lib/api";

export type Settings = {
  onboarding: "new" | "skipped" | "completed";
  locale: "pt-BR";
  currency: "BRL";
  timezone: "America/Sao_Paulo";
  income_day_mode: "unset" | "fixed" | "irregular";
  main_income_day: number | null;
  main_income_amount_minor: number | null;
  main_income_name: string | null;
  main_income_variable: boolean;
};

export const getSettings = () => request<Settings>("/settings");
export const saveSettings = (settings: Settings) =>
  request<Settings>("/settings", {
    method: "PUT",
    body: JSON.stringify(settings),
  });
