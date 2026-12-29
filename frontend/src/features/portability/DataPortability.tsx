import { useState } from "react";
import { downloadCsv } from "@/lib/api";
export function DataPortability() {
  const [state, setState] = useState<"ready" | "loading" | "error">("ready");
  return (
    <section
      className="section-block"
      id="dados"
      aria-labelledby="data-heading"
    >
      <h2 id="data-heading">Exportação financeira</h2>
      <p className="muted">
        Seu CSV reúne lançamentos comuns, parcelas de cartão e pagamentos de
        fatura.
      </p>
      <div className="actions data-actions">
        <button
          type="button"
          className="text-link"
          disabled={state === "loading"}
          onClick={async () => {
            setState("loading");
            try {
              await downloadCsv();
              setState("ready");
            } catch {
              setState("error");
            }
          }}
        >
          {state === "loading"
            ? "Preparando arquivo…"
            : "Baixar transações em CSV"}
        </button>
        {state === "error" && (
          <p role="alert">Não foi possível baixar o CSV. Tente novamente.</p>
        )}
      </div>
    </section>
  );
}
