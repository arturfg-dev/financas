import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  XAxis,
  YAxis,
} from "recharts";
import type { Forecast } from "@/features/recurring/Recurring";
import { request } from "@/lib/api";
import { formatMoney, today } from "@/lib/money";

type Metric = { amount_minor: string; transaction_ids: (number | string)[] };
type Bucket = {
  key: string;
  label: string;
  metric: Metric;
  percent: string;
  plot_value: number;
};
type Month = {
  month: number;
  income: Metric;
  expense: Metric;
  income_plot: number;
  expense_plot: number;
};
type Transaction = {
  id: number | string;
  description: string;
  kind: string;
  amount_minor: number;
  transaction_date: string;
  settlement_date: string | null;
  due_date: string | null;
  status: string;
};
type Period = {
  start: string;
  end: string;
  income: Metric;
  expense: Metric;
  investment_contribution: Metric;
  investment_withdrawal: Metric;
  net_investment: Metric;
  operational_result: Metric;
  result_after_investment: Metric;
  cash_flow: Metric;
  cash_income: Metric;
  cash_expense: Metric;
  cash_invoice_payment: Metric;
  cash_contribution: Metric;
  cash_withdrawal: Metric;
  categories: Bucket[];
  methods: Bucket[];
  months: Month[];
  upcoming_ids: number[];
  upcoming_invoices: {
    id: number;
    card_name: string;
    due_date: string;
    outstanding_minor: string;
  }[];
  recurring_forecasts: Forecast[];
  has_data: boolean;
};
type Report = {
  current: Period;
  previous: Period | null;
  transactions: Transaction[];
};
type Selected = { key: string; title: string; metric: Metric };
const colors = [
  "#28745a",
  "#559b7a",
  "#98bca1",
  "#c29b65",
  "#b87568",
  "#797fa4",
  "#7d978e",
  "#a59789",
];
const monthNames = [
  "Janeiro",
  "Fevereiro",
  "Março",
  "Abril",
  "Maio",
  "Junho",
  "Julho",
  "Agosto",
  "Setembro",
  "Outubro",
  "Novembro",
  "Dezembro",
];
const kindNames: Record<string, string> = {
  income: "Receita",
  expense: "Despesa",
  investment_contribution: "Aporte",
  investment_withdrawal: "Resgate",
  transfer: "Transferência",
  invoice_payment: "Pagamento de fatura",
};
const dateLabel = (value: string) => value.split("-").reverse().join("/");

export function Dashboard() {
  const initial = today();
  const [year, setYear] = useState(initial.slice(0, 4));
  const [month, setMonth] = useState(initial.slice(5, 7));
  const [annual, setAnnual] = useState(false);
  const [selected, setSelected] = useState<Selected | null>(null);
  const detailHeading = useRef<HTMLHeadingElement>(null);
  const detailTrigger = useRef<HTMLElement | null>(null);
  const yearValid =
    /^\d{1,4}$/.test(year) && Number(year) >= 2 && Number(year) <= 9998;
  const queryString = new URLSearchParams({
    year,
    ...(annual ? {} : { month: String(Number(month)) }),
  }).toString();
  const report = useQuery({
    queryKey: ["dashboard", queryString],
    queryFn: () => request<Report>(`/dashboard?${queryString}`),
    enabled: yearValid,
    retry: false,
  });
  const choose = (title: string, metric: Metric) => {
    detailTrigger.current =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null;
    setSelected({ key: queryString, title, metric });
  };
  const closeDetails = () => {
    setSelected(null);
    detailTrigger.current?.focus();
  };
  const metricButton = (label: string, item: Metric) => (
    <button
      type="button"
      className="metric-button"
      onClick={() => choose(label, item)}
    >
      <span>{label}</span>
      <strong>{formatMoney(item.amount_minor)}</strong>
    </button>
  );
  const visibleSelection = selected?.key === queryString ? selected : null;
  useEffect(() => {
    if (visibleSelection) detailHeading.current?.focus();
  }, [visibleSelection]);

  const selectedIds = new Set(visibleSelection?.metric.transaction_ids);
  const entries =
    report.data?.transactions.filter((item) => selectedIds.has(item.id)) ?? [];

  return (
    <section className="page dashboard">
      <p className="eyebrow">Seu dinheiro</p>
      <h1>Visão geral</h1>
      <p className="lead">Receitas, gastos e movimentações do período.</p>
      <Link className="quick-add" to="/transacoes#new-transaction">
        Adicionar lançamento →
      </Link>
      <div className="dashboard-period">
        <label htmlFor="dashboard-view">Visão</label>
        <select
          id="dashboard-view"
          value={annual ? "annual" : "monthly"}
          onChange={(event) => {
            setAnnual(event.target.value === "annual");
            setSelected(null);
          }}
        >
          <option value="monthly">Mensal</option>
          <option value="annual">Anual</option>
        </select>
        {!annual && (
          <>
            <label htmlFor="dashboard-month">Mês</label>
            <select
              id="dashboard-month"
              value={month}
              onChange={(event) => {
                setMonth(event.target.value);
                setSelected(null);
              }}
            >
              {monthNames.map((name, index) => (
                <option key={name} value={String(index + 1).padStart(2, "0")}>
                  {name}
                </option>
              ))}
            </select>
          </>
        )}
        <label htmlFor="dashboard-year">Ano</label>
        <input
          id="dashboard-year"
          type="number"
          min="2"
          max="9998"
          value={year}
          onChange={(event) => {
            setYear(event.target.value);
            setSelected(null);
          }}
          aria-invalid={!yearValid}
          aria-describedby={yearValid ? undefined : "dashboard-year-error"}
        />
      </div>
      {!yearValid && (
        <p id="dashboard-year-error" className="error" role="alert">
          Informe um ano entre 2 e 9998.
        </p>
      )}
      {yearValid && report.isPending && (
        <p role="status">Carregando visão geral…</p>
      )}
      {report.isError && (
        <p className="error" role="alert">
          Não foi possível carregar a visão geral.{" "}
          <button
            type="button"
            className="text-link"
            onClick={() => void report.refetch()}
          >
            Tentar novamente
          </button>
        </p>
      )}
      {yearValid && report.data && (
        <ReportView
          report={report.data}
          annual={annual}
          choose={choose}
          metricButton={metricButton}
        />
      )}
      {visibleSelection && (
        <section className="section-block" aria-labelledby="detail-title">
          <div className="actions">
            <h2 id="detail-title" ref={detailHeading} tabIndex={-1}>
              {visibleSelection.title}
            </h2>
            <button type="button" className="text-link" onClick={closeDetails}>
              Fechar detalhamento
            </button>
          </div>
          <p>
            <strong>{formatMoney(visibleSelection.metric.amount_minor)}</strong>
          </p>
          {entries.length === 0 ? (
            <p className="muted">Nenhum lançamento compõe este valor.</p>
          ) : (
            <ul className="category-list">
              {entries.map((item) => (
                <li key={item.id}>
                  <div>
                    <strong>{item.description}</strong>
                    <span>
                      {kindNames[item.kind] ?? item.kind} · data do lançamento{" "}
                      {dateLabel(item.transaction_date)}
                      {item.due_date &&
                        ` · vencimento ${dateLabel(item.due_date)}`}
                      {item.settlement_date &&
                        ` · liquidação ${dateLabel(item.settlement_date)}`}
                    </span>
                    <span>{formatMoney(item.amount_minor)}</span>
                  </div>
                </li>
              ))}
            </ul>
          )}
          <Link className="text-link" to="/transacoes">
            Gerenciar lançamentos
          </Link>
        </section>
      )}
    </section>
  );
}

function ReportView({
  report,
  annual,
  choose,
  metricButton,
}: {
  report: Report;
  annual: boolean;
  choose: (label: string, metric: Metric) => void;
  metricButton: (label: string, metric: Metric) => React.ReactNode;
}) {
  const p = report.current;
  const upcomingIds = new Set(p.upcoming_ids);
  const upcoming = report.transactions.filter(
    (item) => typeof item.id === "number" && upcomingIds.has(item.id),
  );
  const hasMonthlyActivity = p.months.some(
    (month) => month.income_plot > 0 || month.expense_plot > 0,
  );
  return (
    <>
      <section className="section-block dashboard-summary">
        <h2>Resumo {annual ? "do ano" : "do mês"}</h2>
        <p className="hint">
          Selecione qualquer valor para ver seus lançamentos.
        </p>
        {!p.has_data && (
          <p className="muted">
            Nenhum lançamento realizado nesta competência.
          </p>
        )}
        <div className="metric-grid primary-metrics">
          {metricButton("Receitas", p.income)}
          {metricButton("Despesas de consumo", p.expense)}
          {metricButton("Resultado operacional", p.operational_result)}
          {metricButton("Fluxo líquido de caixa", p.cash_flow)}
        </div>
        <p className="hint">
          Resultado operacional = receitas − despesas, por competência. O fluxo
          líquido considera pagamentos e recebimentos efetivos, incluindo
          aportes, resgates e faturas.
        </p>
        <details className="dashboard-breakdown">
          <summary>
            Como os valores são calculados e detalhes de investimentos e caixa
          </summary>
          <p className="hint">
            Receitas e despesas liquidadas usam a data do lançamento. O crédito
            entra pelo vencimento da fatura, inclusive antes do pagamento.
          </p>
          <div className="metric-grid">
            {metricButton("Aportes", p.investment_contribution)}
            {metricButton("Resgates", p.investment_withdrawal)}
            {metricButton(
              "Aporte líquido: aportes − resgates",
              p.net_investment,
            )}
            {metricButton(
              "Resultado após investimentos",
              p.result_after_investment,
            )}
          </div>
          <p className="hint">
            Resultado após investimentos = receitas − despesas − aportes +
            resgates. Transferências ficam fora.
          </p>
          <h3>Caixa efetivo</h3>
          <p className="hint">
            Entradas e saídas pela data efetiva de pagamento ou recebimento, sem
            saldo inicial e sem transferências internas.
          </p>
          {p.cash_flow.transaction_ids.length === 0 && (
            <p className="muted">
              Nenhuma movimentação de caixa neste período.
            </p>
          )}
          <div className="metric-grid">
            {metricButton("Recebimentos", p.cash_income)}
            {metricButton("Pagamentos de despesas à vista", p.cash_expense)}
            {metricButton("Pagamentos de faturas", p.cash_invoice_payment)}
            {metricButton("Aportes pagos", p.cash_contribution)}
            {metricButton("Resgates recebidos", p.cash_withdrawal)}
          </div>
        </details>
        <nav
          className="actions dashboard-shortcuts"
          aria-label="Análises do período"
        >
          {annual && (
            <a className="text-link" href="#evolucao">
              Evolução mensal
            </a>
          )}
          <a className="text-link" href="#categorias">
            Categorias
          </a>
          <a className="text-link" href="#metodos">
            Métodos
          </a>
          <a className="text-link" href="#compromissos">
            Compromissos
          </a>
        </nav>
      </section>
      {annual && (
        <section className="section-block" id="evolucao">
          <h2>Evolução mensal</h2>
          <p className="hint">
            Receitas e despesas por competência; barras proporcionais, valores
            exatos na tabela.
          </p>
          <p className="hint">Receitas: verde · Despesas: coral.</p>
          {hasMonthlyActivity ? (
            <div className="chart" aria-hidden="true">
              <ResponsiveContainer width="100%" height={240}>
                <BarChart data={p.months} accessibilityLayer={false}>
                  <XAxis
                    dataKey="month"
                    tickFormatter={(value: number) =>
                      monthNames[value - 1].slice(0, 3)
                    }
                  />
                  <Bar
                    dataKey="income_plot"
                    fill="#28745a"
                    isAnimationActive={false}
                    onClick={(_, index) =>
                      choose(
                        `Receitas de ${monthNames[index]}`,
                        p.months[index].income,
                      )
                    }
                  />
                  <Bar
                    dataKey="expense_plot"
                    fill="#b87568"
                    isAnimationActive={false}
                    onClick={(_, index) =>
                      choose(
                        `Despesas de ${monthNames[index]}`,
                        p.months[index].expense,
                      )
                    }
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <p className="muted">
              Nenhuma receita ou despesa de consumo realizada neste ano.
            </p>
          )}
          <div
            className="table-wrap"
            tabIndex={0}
            role="region"
            aria-label="Evolução mensal em tabela"
          >
            <table>
              <caption>Receitas e despesas mensais por competência</caption>
              <thead>
                <tr>
                  <th scope="col">Mês</th>
                  <th scope="col">Receitas</th>
                  <th scope="col">Despesas</th>
                </tr>
              </thead>
              <tbody>
                {p.months.map((m) => (
                  <tr key={m.month}>
                    <th scope="row">{monthNames[m.month - 1]}</th>
                    <td>
                      <button
                        type="button"
                        className="text-link"
                        onClick={() =>
                          choose(
                            `Receitas de ${monthNames[m.month - 1]}`,
                            m.income,
                          )
                        }
                      >
                        {formatMoney(m.income.amount_minor)}
                      </button>
                    </td>
                    <td>
                      <button
                        type="button"
                        className="text-link"
                        onClick={() =>
                          choose(
                            `Despesas de ${monthNames[m.month - 1]}`,
                            m.expense,
                          )
                        }
                      >
                        {formatMoney(m.expense.amount_minor)}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      <Buckets
        id="categorias"
        title="Para onde foi o dinheiro?"
        caption="Despesas de consumo por categoria"
        buckets={p.categories}
        total={p.expense}
        choose={choose}
      />
      <Buckets
        id="metodos"
        title="Como você pagou?"
        caption="Despesas de consumo por método"
        buckets={p.methods}
        choose={choose}
      />
      <section className="section-block">
        <h2>Comparação com {annual ? "ano" : "mês"} anterior</h2>
        {report.previous ? (
          <>
            <p className="hint">
              Valores realizados por competência no período anterior (
              {dateLabel(report.previous.start)} a{" "}
              {dateLabel(report.previous.end)}).
            </p>
            <div
              className="table-wrap"
              tabIndex={0}
              role="region"
              aria-label="Comparação de períodos"
            >
              <table>
                <thead>
                  <tr>
                    <th scope="col">Indicador</th>
                    <th scope="col">Atual</th>
                    <th scope="col">Anterior</th>
                  </tr>
                </thead>
                <tbody>
                  {(
                    [
                      ["Receitas", p.income, report.previous.income],
                      ["Despesas", p.expense, report.previous.expense],
                      [
                        "Aportes",
                        p.investment_contribution,
                        report.previous.investment_contribution,
                      ],
                      [
                        "Resgates",
                        p.investment_withdrawal,
                        report.previous.investment_withdrawal,
                      ],
                      [
                        "Resultado operacional",
                        p.operational_result,
                        report.previous.operational_result,
                      ],
                    ] as const
                  ).map(([label, current, prior]) => (
                    <tr key={label}>
                      <th scope="row">{label}</th>
                      <td>
                        <button
                          type="button"
                          className="text-link"
                          onClick={() => choose(label, current)}
                        >
                          {formatMoney(current.amount_minor)}
                        </button>
                      </td>
                      <td>
                        <button
                          type="button"
                          className="text-link"
                          onClick={() =>
                            choose(`${label} · período anterior`, prior)
                          }
                        >
                          {formatMoney(prior.amount_minor)}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <p className="muted">
            Não há lançamentos realizados no período anterior para comparar.
          </p>
        )}
      </section>
      <section className="section-block" id="compromissos">
        <h2>Compromissos e entradas previstos</h2>
        <p className="hint">
          Pendências, faturas com saldo em aberto e recorrências previstas com
          vencimento no período.
        </p>
        {upcoming.length ||
        p.upcoming_invoices.length ||
        p.recurring_forecasts.length ? (
          <ul className="category-list">
            {p.upcoming_invoices.map((invoice) => (
              <li key={`invoice-${invoice.id}`}>
                <div>
                  <Link
                    className="text-link"
                    to={`/cartoes?fatura=${invoice.id}`}
                  >
                    Fatura {invoice.card_name}
                  </Link>
                  <span>
                    {dateLabel(invoice.due_date)} · Saldo{" "}
                    {formatMoney(invoice.outstanding_minor)}
                  </span>
                </div>
              </li>
            ))}
            {p.recurring_forecasts.map((item) => (
              <li key={`recurring-${item.rule_id}-${item.scheduled_date}`}>
                <div>
                  <strong>{item.description}</strong>
                  <span>
                    {dateLabel(item.scheduled_date)} ·{" "}
                    {item.subscription
                      ? "Assinatura"
                      : item.kind === "income"
                        ? "Receita recorrente"
                        : "Despesa recorrente"}
                  </span>
                  <span>
                    {item.amount_minor === null
                      ? "Valor desconhecido"
                      : `${formatMoney(item.amount_minor)}${item.variable ? " estimados" : ""}`}
                  </span>
                </div>
              </li>
            ))}
            {upcoming.map((item) => (
              <li key={item.id}>
                <div>
                  <strong>{item.description}</strong>
                  <span>
                    {kindNames[item.kind]} ·{" "}
                    {item.status === "pending" ? "Pendente" : "Previsto"} ·{" "}
                    {dateLabel(item.due_date ?? item.transaction_date)}
                  </span>
                  <span>{formatMoney(item.amount_minor)}</span>
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">
            Não há compromissos ou entradas previstos neste período.
          </p>
        )}
      </section>
    </>
  );
}

function Buckets({
  id,
  title,
  caption,
  buckets,
  total,
  choose,
}: {
  id: string;
  title: string;
  caption: string;
  buckets: Bucket[];
  total?: Metric;
  choose: (label: string, metric: Metric) => void;
}) {
  const pie = total !== undefined;
  return (
    <section className="section-block" id={id}>
      <h2>{title}</h2>
      <p className="hint">
        {caption}. Inclui despesas liquidadas e compras confirmadas no crédito.
      </p>
      {buckets.length === 0 ? (
        <p className="muted">Nenhuma despesa de consumo neste período.</p>
      ) : (
        <>
          {total && (
            <>
              <p>
                Total de consumo{" "}
                <button
                  type="button"
                  className="text-link"
                  onClick={() => choose("Despesas de consumo", total)}
                >
                  {formatMoney(total.amount_minor)}
                </button>
              </p>
              <p className="muted">
                Maior categoria{" "}
                <button
                  type="button"
                  className="text-link"
                  onClick={() => choose(buckets[0].label, buckets[0].metric)}
                >
                  {buckets[0].label} (
                  {formatMoney(buckets[0].metric.amount_minor)})
                </button>
              </p>
            </>
          )}
          <div className="chart" aria-hidden="true">
            <ResponsiveContainer width="100%" height={240}>
              {pie ? (
                <PieChart accessibilityLayer={false}>
                  <Pie
                    data={buckets}
                    dataKey="plot_value"
                    nameKey="label"
                    innerRadius={55}
                    outerRadius={90}
                    isAnimationActive={false}
                    onClick={(_, index) =>
                      choose(buckets[index].label, buckets[index].metric)
                    }
                  >
                    {buckets.map((bucket, index) => (
                      <Cell
                        key={bucket.key}
                        fill={colors[index % colors.length]}
                      />
                    ))}
                  </Pie>
                </PieChart>
              ) : (
                <BarChart
                  data={buckets}
                  layout="vertical"
                  accessibilityLayer={false}
                >
                  <XAxis type="number" hide />
                  <YAxis
                    type="category"
                    dataKey="label"
                    width={108}
                    interval={0}
                    tick={{ fontSize: 12 }}
                  />
                  <Bar
                    dataKey="plot_value"
                    fill="#28745a"
                    isAnimationActive={false}
                    onClick={(_, index) =>
                      choose(buckets[index].label, buckets[index].metric)
                    }
                  />
                </BarChart>
              )}
            </ResponsiveContainer>
          </div>
          <div
            className="table-wrap"
            tabIndex={0}
            role="region"
            aria-label={caption}
          >
            <table>
              <caption>{caption}</caption>
              <thead>
                <tr>
                  <th scope="col">{pie ? "Categoria" : "Método"}</th>
                  <th scope="col">Valor</th>
                  <th scope="col">Participação</th>
                </tr>
              </thead>
              <tbody>
                {buckets.map((bucket, index) => (
                  <tr key={bucket.key}>
                    <th scope="row">
                      {pie && (
                        <span
                          aria-hidden="true"
                          className="chart-dot"
                          style={{
                            backgroundColor: colors[index % colors.length],
                          }}
                        />
                      )}
                      {bucket.label}
                    </th>
                    <td>
                      <button
                        type="button"
                        className="text-link"
                        onClick={() => choose(bucket.label, bucket.metric)}
                        aria-label={`Ver lançamentos de ${bucket.label}: ${formatMoney(bucket.metric.amount_minor)}`}
                      >
                        {formatMoney(bucket.metric.amount_minor)}
                      </button>
                    </td>
                    <td>{bucket.percent.replace(".", ",")}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
