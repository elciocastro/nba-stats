// Ícones do site: um conjunto só (Lucide), no lugar de emoji e símbolos soltos.
import { Ban, CheckCircle2, Clock, TriangleAlert, Undo2, XCircle } from "lucide-react";

const STATUS: Record<string, { Icone: typeof Clock; cor: string; nome: string }> = {
  ganha: { Icone: CheckCircle2, cor: "var(--over)", nome: "ganha" },
  perdida: { Icone: XCircle, cor: "var(--under)", nome: "perdida" },
  devolvida: { Icone: Undo2, cor: "var(--muted)", nome: "devolvida" },
  anulada: { Icone: Ban, cor: "var(--muted)", nome: "anulada" },
  pendente: { Icone: Clock, cor: "var(--muted)", nome: "pendente" },
};

/** Situação de uma aposta (ou perna): ganha, perdida, devolvida, anulada, pendente. */
export function StatusIcon({ s, size = 14 }: { s: string; size?: number }) {
  const st = STATUS[s];
  if (!st) return null;
  return <st.Icone className="ico" size={size} color={st.cor} aria-label={st.nome} />;
}

/** Aviso em linha (limites, avisos do servidor). */
export function Aviso({ size = 14 }: { size?: number }) {
  return <TriangleAlert className="ico" size={size} aria-hidden="true" />;
}
