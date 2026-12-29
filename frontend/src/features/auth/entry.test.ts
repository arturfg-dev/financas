import { afterEach, expect, test } from "vitest";
import { takeEntry } from "./entry";

afterEach(() => history.replaceState(null, "", "/"));
test.each(["invite", "reset"])(
  "consome o fragmento de %s antes de montar a interface",
  (kind) => {
    const synthetic = "X".repeat(43);
    history.replaceState(null, "", "/conta#" + kind + "=" + synthetic);
    const grant = takeEntry();
    expect(grant?.kind === kind).toBe(true);
    expect(location.hash === "" && location.pathname === "/").toBe(true);
    expect(takeEntry()).toBeNull();
    expect(localStorage.length + sessionStorage.length).toBe(0);
  },
);
test("limpa links inválidos sem remover âncoras financeiras", () => {
  history.replaceState(null, "", "/#reset=invalido");
  expect(takeEntry()).toEqual({ kind: "invalid" });
  expect(window.location.hash).toBe("");
  history.replaceState(null, "", "/configuracoes#dados");
  expect(takeEntry()).toBeNull();
  expect(window.location.hash).toBe("#dados");
});
