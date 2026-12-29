import type { UseFormRegisterReturn } from "react-hook-form";
import { z } from "zod";
import { formatMoney, parseMoney } from "@/lib/money";

export const amountText = z.string().refine((value) => {
  try {
    return (parseMoney(value) ?? 0) > 0;
  } catch {
    return false;
  }
}, "Informe um valor maior que zero.");

export function MoneyField({
  field,
  required,
  placeholder = "0,00",
}: {
  field: UseFormRegisterReturn;
  required?: boolean;
  placeholder?: string;
}) {
  return (
    <span className="money-field">
      <span aria-hidden="true">R$</span>
      <input
        {...field}
        required={required}
        inputMode="decimal"
        placeholder={placeholder}
        onBlur={(event) => {
          try {
            const amount = parseMoney(event.target.value);
            if (amount !== null) {
              event.target.value = formatMoney(amount).slice(3);
              void field.onChange(event);
            }
          } catch {
            // Preserve invalid input so the form can explain the error.
          }
          void field.onBlur(event);
        }}
      />
    </span>
  );
}
