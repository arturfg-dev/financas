const moneyPattern = /^(?:\d+|\d{1,3}(?:\.\d{3})+)(?:,\d{1,2})?$/;

export function parseMoney(value: string): number | null {
  if (!value.trim()) return null;
  if (!moneyPattern.test(value.trim()))
    throw new Error("Informe um valor válido, como 1.234,56.");
  const [whole, decimals = ""] = value.trim().replaceAll(".", "").split(",");
  const minor = BigInt(whole) * 100n + BigInt(decimals.padEnd(2, "0"));
  if (minor > BigInt(Number.MAX_SAFE_INTEGER))
    throw new Error("Valor muito alto.");
  return Number(minor);
}

export function moneyInput(value: number | null): string {
  if (value === null) return "";
  const amount = BigInt(value);
  const sign = amount < 0n ? "-" : "";
  const absolute = amount < 0n ? -amount : amount;
  return `${sign}${absolute / 100n},${(absolute % 100n).toString().padStart(2, "0")}`;
}

export function formatMoney(value: string | number): string {
  const amount = BigInt(value);
  const absolute = amount < 0n ? -amount : amount;
  const whole = (absolute / 100n)
    .toString()
    .replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return `${amount < 0n ? "-" : ""}R$ ${whole},${(absolute % 100n).toString().padStart(2, "0")}`;
}

export function today(): string {
  return new Intl.DateTimeFormat("sv-SE", {
    timeZone: "America/Sao_Paulo",
  }).format(new Date());
}
