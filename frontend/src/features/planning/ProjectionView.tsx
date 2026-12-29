import type { ReactNode } from "react";
import { formatMoney } from "@/lib/money";
import {
  dateLabel,
  type Comparison,
  type Line,
  type Month,
  type Projection,
} from "./api";

const monthFormatter = new Intl.DateTimeFormat("pt-BR", {
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});
const sources = {
  commitment: "Compromisso",
  invoice: "Fatura",
  recurring: "Recorrência",
  main_income: "Renda principal",
  purchase: "Compra simulada",
};
const money = (value: string | null) =>
  value === null ? "Desconhecido" : formatMoney(value);

function Alert({ status }: { status: Month["base_alert"] }) {
  if (!status) return null;
  return (
    <small className="planning-alert">
      {status === "negative" ? "Saldo negativo" : "Abaixo do limite"}
    </small>
  );
}

function MonthTable({
  months,
  purchase,
  alternative,
  alternativeMonths,
}: {
  months: Month[];
  purchase: Comparison | null;
  alternative: Comparison | null;
  alternativeMonths: Month[] | null;
}) {
  return (
    <div
      className="table-wrap"
      tabIndex={0}
      role="region"
      aria-label="Saldo projetado por mês"
    >
      <table>
        <caption>
          Saldos ao fim do mês. A diferença é o custo acumulado da compra.
        </caption>
        <thead>
          <tr>
            <th scope="col">Mês</th>
            <th scope="col">Entradas</th>
            <th scope="col">Saídas atuais</th>
            <th scope="col">Saldo atual projetado</th>
            {purchase && (
              <>
                <th scope="col">Com a compra</th>
                <th scope="col">Diferença</th>
              </>
            )}
            {alternative && (
              <>
                <th scope="col">{alternative.scenario_name}</th>
                <th scope="col">Diferença</th>
              </>
            )}
          </tr>
        </thead>
        <tbody>
          {months.map((month, index) => {
            const other = alternativeMonths?.[index];
            return (
              <tr key={month.month}>
                <th scope="row">
                  {monthFormatter.format(new Date(`${month.month}T00:00:00Z`))}
                </th>
                <td>{formatMoney(month.inflows_minor)}</td>
                <td>{formatMoney(month.outflows_minor)}</td>
                <td>
                  {money(month.base_balance_minor)}
                  <Alert status={month.base_alert} />
                </td>
                {purchase && (
                  <>
                    <td>
                      {money(month.purchased_balance_minor)}
                      <Alert status={month.purchase_alert} />
                    </td>
                    <td>
                      {formatMoney(month.difference_minor)}
                      {month.purchase_outflow_minor !== "0" && (
                        <small className="hint planning-amount">
                          No mês {formatMoney(month.purchase_outflow_minor)}
                        </small>
                      )}
                    </td>
                  </>
                )}
                {other && (
                  <>
                    <td>
                      {money(other.purchased_balance_minor)}
                      <Alert status={other.purchase_alert} />
                    </td>
                    <td>
                      {formatMoney(other.difference_minor)}
                      {other.purchase_outflow_minor !== "0" && (
                        <small className="hint planning-amount">
                          No mês {formatMoney(other.purchase_outflow_minor)}
                        </small>
                      )}
                    </td>
                  </>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function PurchaseSchedule({ comparison }: { comparison: Comparison }) {
  const label = comparison.scenario_name ?? comparison.purchase.description;
  return (
    <div
      className="table-wrap"
      tabIndex={0}
      role="region"
      aria-label={`Pagamentos de ${label}`}
    >
      <table>
        <caption>Calendário estimado · {label}</caption>
        <thead>
          <tr>
            <th scope="col">Pagamento</th>
            <th scope="col">Vencimento</th>
            <th scope="col">Valor</th>
          </tr>
        </thead>
        <tbody>
          {comparison.schedule.map((item) => (
            <tr key={item.number}>
              <th scope="row">
                {item.kind === "down_payment"
                  ? "Entrada"
                  : comparison.purchase.installment_count === 1
                    ? "Pagamento único"
                    : `Parcela ${item.number}`}
              </th>
              <td>{dateLabel(item.due_date)}</td>
              <td>{formatMoney(item.amount_minor)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {comparison.remaining_after_horizon_minor !== "0" && (
        <p className="hint">
          Pagamentos após o horizonte{" "}
          {formatMoney(comparison.remaining_after_horizon_minor)}.
        </p>
      )}
    </div>
  );
}

function LineList({ lines }: { lines: Line[] }) {
  return (
    <ul className="category-list">
      {lines.map((line, index) => (
        <li
          key={`${line.source}-${line.description}-${line.original_date}-${index}`}
        >
          <div>
            <strong>{line.description}</strong>
            <span>
              {sources[line.source]} ·{" "}
              {line.direction === "in" ? "Entrada" : "Saída"}
              {line.estimated ? " estimada" : ""}
            </span>
            <span>
              {line.overdue
                ? `Vencimento em ${dateLabel(line.original_date)} · projetado em ${dateLabel(line.projected_date)}`
                : dateLabel(line.projected_date)}
              {line.restricted
                ? " · Uso restrito, fora do saldo projetado"
                : ""}
            </span>
          </div>
          <strong>{money(line.amount_minor)}</strong>
        </li>
      ))}
    </ul>
  );
}

export function ProjectionView({
  projection,
  actions,
}: {
  projection: Projection;
  actions?: ReactNode;
}) {
  const overdue = projection.lines.filter((line) => line.overdue);
  const scheduled = projection.lines.filter((line) => !line.overdue);
  return (
    <>
      <section className="section-block" aria-labelledby="planning-result">
        <h2 id="planning-result" tabIndex={-1}>
          {projection.purchase
            ? "Cenário atual e com a compra"
            : "Cenário atual"}
        </h2>
        <p className="muted">
          Projeção de {dateLabel(projection.reference_date)} a{" "}
          {dateLabel(projection.end_date)}.
        </p>
        <p className="muted">
          Saldo de partida {money(projection.opening_minor)}.{" "}
          {projection.complete
            ? "Valores sujeitos a mudanças nas previsões."
            : "Projeção parcial com os valores conhecidos."}
        </p>
        {projection.alert_threshold_minor !== "0" && (
          <p className="hint">
            Alerta abaixo de {formatMoney(projection.alert_threshold_minor)}.
          </p>
        )}
        {projection.purchase && (
          <p className="hint">
            Compra simulada · {projection.purchase.purchase.description} ·{" "}
            {formatMoney(projection.purchase.purchase.amount_minor)}
          </p>
        )}
        <MonthTable
          months={projection.months}
          purchase={projection.purchase}
          alternative={projection.alternative}
          alternativeMonths={projection.alternative_months}
        />
        {projection.purchase && (
          <PurchaseSchedule comparison={projection.purchase} />
        )}
        {projection.alternative && (
          <PurchaseSchedule comparison={projection.alternative} />
        )}
      </section>
      {actions}
      <section className="section-block">
        <h2>Premissas e lacunas</h2>
        {projection.gaps.length > 0 && (
          <ul className="planning-notes">
            {projection.gaps.map((gap) => (
              <li key={gap}>{gap}</li>
            ))}
          </ul>
        )}
        {projection.assumptions.length > 0 && (
          <ul className="planning-notes">
            {projection.assumptions.map((assumption) => (
              <li key={assumption}>{assumption}</li>
            ))}
          </ul>
        )}
        <details className="invoice-details">
          <summary>Saldos das contas e caixa já realizado</summary>
          <p className="hint">
            Neste mês até a data de referência, entradas de{" "}
            {formatMoney(projection.realized_inflows_minor)} e saídas de{" "}
            {formatMoney(projection.realized_outflows_minor)} já refletidas nos
            saldos.
          </p>
          {projection.balances.length ? (
            <ul className="category-list">
              {projection.balances.map((balance) => (
                <li key={balance.account_id}>
                  <strong>
                    {balance.name}
                    {balance.restricted ? " · Uso restrito" : ""}
                  </strong>
                  <span>{money(balance.amount_minor)}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">Nenhuma conta cadastrada.</p>
          )}
        </details>
      </section>
      <section className="section-block">
        <h2>Compromissos vencidos</h2>
        {overdue.length ? (
          <LineList lines={overdue} />
        ) : (
          <p className="muted">Nenhum compromisso vencido na projeção.</p>
        )}
        <details className="invoice-details">
          <summary>Entradas e saídas previstas</summary>
          {scheduled.length ? (
            <LineList lines={scheduled} />
          ) : (
            <p className="muted">
              Nenhuma movimentação prevista neste horizonte.
            </p>
          )}
        </details>
      </section>
    </>
  );
}
