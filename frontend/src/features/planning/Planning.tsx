import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { MoneyField } from "@/components/ui/money-field";
import { moneyInput, parseMoney } from "@/lib/money";
import {
  convertScenario,
  dateLabel,
  getProjection,
  getSavedProjection,
  getScenarios,
  removeScenario,
  renameScenario,
  saveScenario,
  simulatePurchase,
  type Horizon,
  type Projection,
  type Scenario,
  type Simulation,
} from "./api";
import { ProjectionView } from "./ProjectionView";
import { PurchaseForm } from "./PurchaseForm";

export function Planning() {
  const client = useQueryClient();
  const [horizon, setHorizon] = useState<Horizon>(3);
  const [loaded, setLoaded] = useState<Scenario | null>(null);
  const [formVersion, setFormVersion] = useState(0);
  const [savedId, setSavedId] = useState<number | null>(null);
  const [result, setResult] = useState<Projection | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [name, setName] = useState("");
  const [rename, setRename] = useState<{ id: number; name: string } | null>(
    null,
  );
  const [message, setMessage] = useState("");
  const limitForm = useForm({ defaultValues: { threshold: "" } });
  const thresholdValue = useWatch({
    control: limitForm.control,
    name: "threshold",
  });
  const threshold = readThreshold(thresholdValue);
  const scenarios = useQuery({
    queryKey: ["scenarios"],
    queryFn: getScenarios,
    retry: false,
  });
  const baseline = useQuery({
    queryKey: ["projection", horizon, threshold],
    queryFn: () => getProjection(horizon, threshold ?? 0),
    enabled: threshold !== null,
    retry: false,
  });
  const analysis = useMutation({
    mutationFn: (input: Simulation | Scenario) =>
      "id" in input ? getSavedProjection(input.id) : simulatePurchase(input),
    onSuccess: (data, input) => {
      setResult(data);
      const saved = "id" in input;
      setSavedId(saved ? input.id : null);
      setName(saved ? input.name : (data.purchase?.purchase.description ?? ""));
    },
  });
  const refreshScenarios = () =>
    client.invalidateQueries({ queryKey: ["scenarios"] });
  const save = useMutation({
    mutationFn: (input: Parameters<typeof saveScenario>[0]) =>
      saveScenario(input),
    onSuccess: async (scenario) => {
      setSavedId(scenario.id);
      setMessage("Cenário salvo.");
      await refreshScenarios();
    },
  });
  const update = useMutation({
    mutationFn: ({ id, name }: { id: number; name: string }) =>
      renameScenario(id, name),
    onSuccess: async () => {
      setRename(null);
      setMessage("Cenário renomeado.");
      await refreshScenarios();
    },
  });
  const remove = useMutation({
    mutationFn: removeScenario,
    onSuccess: async (_, id) => {
      if (id === savedId) resetResult();
      if (id === loaded?.id) setLoaded(null);
      setMessage("Cenário excluído.");
      await refreshScenarios();
    },
  });
  const convert = useMutation({
    mutationFn: ({ id, projection }: { id: number; projection: Projection }) =>
      convertScenario(id, projection.purchase?.schedule ?? []),
    onSuccess: async (scenario) => {
      resetResult();
      setLoaded(null);
      setMessage(`Lançamento criado para ${scenario.name}.`);
      await Promise.all(
        [
          "scenarios",
          "projection",
          "dashboard",
          "accounts",
          "transactions",
          "invoices",
        ].map((key) => client.invalidateQueries({ queryKey: [key] })),
      );
    },
  });
  const busy = analysis.isPending || save.isPending || convert.isPending;
  const resetResult = () => {
    setResult(null);
    setSavedId(null);
    setConfirming(false);
  };
  const openScenario = (scenario: Scenario) => {
    resetResult();
    setLoaded(scenario);
    setFormVersion((version) => version + 1);
    setHorizon(scenario.horizon_months);
    limitForm.reset({ threshold: moneyInput(scenario.alert_threshold_minor) });
    setMessage(`Cenário aberto · ${scenario.name}.`);
    analysis.mutate(scenario);
  };
  const shown = result ?? baseline.data;
  const purchase = result?.purchase;
  const alertField = limitForm.register("threshold");

  useEffect(() => {
    if (result) document.getElementById("planning-result")?.focus();
  }, [result]);
  const scenarioActions = result && purchase && (
    <section className="section-block">
      {!savedId ? (
        <>
          <h2>Salvar hipótese</h2>
          <form
            className="form-grid"
            onSubmit={(event) => {
              event.preventDefault();
              if (name.trim())
                save.mutate({
                  ...purchase.purchase,
                  name,
                  horizon_months: horizon,
                  alert_threshold_minor: Number(result.alert_threshold_minor),
                });
            }}
          >
            <label>
              Nome do cenário
              <input
                value={name}
                onChange={(event) => setName(event.target.value)}
                required
                maxLength={100}
              />
            </label>
            <div>
              <Button type="submit" disabled={busy}>
                Salvar cenário
              </Button>
            </div>
          </form>
          {save.isError && (
            <p role="alert" className="error">
              {save.error.message}
            </p>
          )}
        </>
      ) : (
        <>
          <h2>Efetivar compra</h2>
          {purchase.convertible ? (
            <button
              className="text-link"
              type="button"
              aria-expanded={confirming}
              disabled={busy}
              onClick={() => setConfirming(!confirming)}
            >
              {confirming
                ? "Cancelar confirmação"
                : "Transformar em lançamento"}
            </button>
          ) : (
            <p className="muted">
              Para efetivar uma compra no crédito, aguarde a data da compra e
              use um cartão ativo. Pagamentos fora do cartão exigem uma conta
              ativa sem restrição.
            </p>
          )}
          {confirming && purchase.convertible && (
            <div className="form-grid">
              <p>
                Confirme o registro de {purchase.purchase.description}. Valores
                à vista, entrada e parcelas sem cartão serão registrados como
                pendentes. Compras no crédito entram nas faturas nas datas do
                calendário.
              </p>
              <div>
                <Button
                  type="button"
                  disabled={busy}
                  onClick={() =>
                    convert.mutate({ id: savedId, projection: result })
                  }
                >
                  Confirmar lançamento real
                </Button>
              </div>
            </div>
          )}
          {convert.isError && (
            <p role="alert" className="error">
              {convert.error.message}
            </p>
          )}
        </>
      )}
    </section>
  );

  return (
    <section className="page">
      <h1>Planejamento</h1>
      <p className="lead">
        Projete o caixa e compare o efeito de uma compra mês a mês.
      </p>
      <section className="section-block">
        <h2>Configurar projeção</h2>
        <div className="form-grid planning-form">
          <label>
            Horizonte
            <select
              value={horizon}
              disabled={busy}
              onChange={(event) => {
                setHorizon(
                  event.target.value === "12"
                    ? 12
                    : event.target.value === "6"
                      ? 6
                      : 3,
                );
                resetResult();
              }}
            >
              <option value={3}>3 meses</option>
              <option value={6}>6 meses</option>
              <option value={12}>12 meses</option>
            </select>
          </label>
          <label>
            Limite para alerta (R$)
            <MoneyField
              field={{
                ...alertField,
                onChange: (event) => {
                  resetResult();
                  return alertField.onChange(event);
                },
              }}
            />
          </label>
        </div>
        {threshold === null && (
          <p className="error" role="alert">
            Informe um limite de alerta válido, igual ou maior que zero.
          </p>
        )}
      </section>

      <section className="section-block">
        <div className="actions">
          <h2>Simular compra</h2>
          {loaded && (
            <button
              type="button"
              className="text-link"
              disabled={busy}
              onClick={() => {
                setLoaded(null);
                resetResult();
              }}
            >
              Nova hipótese
            </button>
          )}
        </div>
        <PurchaseForm
          key={`${loaded?.id ?? "new"}-${formVersion}`}
          scenario={loaded}
          scenarios={scenarios.data ?? []}
          horizon={horizon}
          threshold={threshold ?? 0}
          pending={busy}
          disabled={threshold === null}
          onChange={() => {
            if (!busy) resetResult();
          }}
          onSimulate={(input) => {
            if (threshold === null) return;
            resetResult();
            setMessage("");
            analysis.mutate(input);
          }}
        />
        {analysis.isError && (
          <p className="error" role="alert">
            {analysis.error.message}
          </p>
        )}
      </section>

      {threshold !== null && baseline.isPending && !result && (
        <p role="status">Carregando projeção…</p>
      )}
      {baseline.isError && !result && (
        <p className="error" role="alert">
          {baseline.error.message}{" "}
          <button className="text-link" onClick={() => void baseline.refetch()}>
            Tentar novamente
          </button>
        </p>
      )}
      {shown && <ProjectionView projection={shown} actions={scenarioActions} />}

      <section className="section-block">
        <h2>Cenários salvos</h2>
        {message && <p role="status">{message}</p>}
        {scenarios.isPending && <p role="status">Carregando cenários…</p>}
        {scenarios.isError && (
          <p role="alert">
            Falha ao carregar cenários.{" "}
            <button
              className="text-link"
              onClick={() => void scenarios.refetch()}
            >
              Tentar novamente
            </button>
          </p>
        )}
        {scenarios.data?.length === 0 && (
          <p className="muted">Nenhum cenário salvo.</p>
        )}
        {update.isError && (
          <p role="alert" className="error">
            {update.error.message}
          </p>
        )}
        {remove.isError && (
          <p role="alert" className="error">
            {remove.error.message}
          </p>
        )}
        <ul className="category-list">
          {scenarios.data?.map((scenario) => (
            <li key={scenario.id}>
              <div>
                <strong>{scenario.name}</strong>
                <span>
                  {scenario.horizon_months} meses · compra em{" "}
                  {dateLabel(scenario.purchase_date)}
                </span>
                {scenario.converted_date && (
                  <span>
                    Efetivado em {dateLabel(scenario.converted_date)} ·{" "}
                    <Link
                      className="text-link"
                      to={
                        scenario.converted_plan_id
                          ? "/cartoes#faturas"
                          : "/transacoes"
                      }
                    >
                      Ver registros
                    </Link>
                  </span>
                )}
                {rename?.id === scenario.id && (
                  <form
                    className="form-grid"
                    onSubmit={(event) => {
                      event.preventDefault();
                      if (rename.name.trim()) update.mutate(rename);
                    }}
                  >
                    <label>
                      Novo nome
                      <input
                        value={rename.name}
                        onChange={(event) =>
                          setRename({ ...rename, name: event.target.value })
                        }
                        required
                        maxLength={100}
                      />
                    </label>
                    <div className="actions">
                      <Button type="submit" disabled={update.isPending}>
                        Salvar nome
                      </Button>
                      <button
                        className="text-link"
                        type="button"
                        onClick={() => setRename(null)}
                      >
                        Cancelar
                      </button>
                    </div>
                  </form>
                )}
              </div>
              <div className="actions">
                {!scenario.converted_date && (
                  <button
                    className="text-link"
                    type="button"
                    disabled={busy}
                    onClick={() => openScenario(scenario)}
                  >
                    Abrir {scenario.name}
                  </button>
                )}
                <button
                  className="text-link"
                  type="button"
                  disabled={update.isPending}
                  onClick={() =>
                    setRename({ id: scenario.id, name: scenario.name })
                  }
                >
                  Renomear
                </button>
                <button
                  className="text-link"
                  type="button"
                  disabled={remove.isPending || busy}
                  onClick={() => {
                    if (window.confirm(`Excluir o cenário “${scenario.name}”?`))
                      remove.mutate(scenario.id);
                  }}
                >
                  Excluir
                </button>
              </div>
            </li>
          ))}
        </ul>
      </section>
    </section>
  );
}

function readThreshold(value: string) {
  try {
    return parseMoney(value) ?? 0;
  } catch {
    return null;
  }
}
