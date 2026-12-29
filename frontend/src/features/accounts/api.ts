import { request } from "@/lib/api";

export type Account = {
  id: number;
  name: string;
  kind: "checking" | "savings" | "cash" | "wallet" | "other";
  opening_balance_minor: number | null;
  opening_balance_date: string;
  is_restricted: boolean;
  is_archived: boolean;
  balance_minor: string | null;
};
export type AccountInput = Omit<Account, "id" | "balance_minor"> & {
  confirm_opening_change?: boolean;
};
export const getAccounts = () => request<Account[]>("/accounts");
