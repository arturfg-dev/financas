export function DirectionIcon({ kind }: { kind: string }) {
  if (kind !== "income" && kind !== "expense") return null;
  return (
    <span
      className={`direction-icon direction-icon--${kind}`}
      aria-hidden="true"
    >
      {kind === "income" ? "+" : "−"}
    </span>
  );
}
