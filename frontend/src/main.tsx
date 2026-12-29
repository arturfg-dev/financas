import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { SessionGate } from "./features/auth/SessionGate";
import { takeEntry } from "./features/auth/entry";
import "./index.css";
import "./app.css";
import "./features/auth/access.css";

const entry = takeEntry();
window.addEventListener("hashchange", () => {
  if (/^#(invite|reset)=/.test(location.hash)) location.reload();
});
const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: false, refetchOnWindowFocus: false },
    mutations: { retry: false },
  },
});
const root = document.getElementById("root");
if (!root) throw new Error("Elemento raiz ausente");

createRoot(root).render(
  <StrictMode>
    <BrowserRouter>
      <QueryClientProvider client={queryClient}>
        <SessionGate entry={entry} />
      </QueryClientProvider>
    </BrowserRouter>
  </StrictMode>,
);
