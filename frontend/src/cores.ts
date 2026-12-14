// Cor de cada time (paleta oficial; nos times de cor muito escura usa a secundária,
// para aparecer no fundo escuro). Só visual: faixa do cartão do jogo, do resultado e do jogador.
export const COR_TIME: Record<string, string> = {
  ATL: "#E03A3E", BOS: "#007A33", BKN: "#A1A1A4", CHA: "#00788C", CHI: "#CE1141", CLE: "#860038",
  DAL: "#00538C", DEN: "#FEC524", DET: "#C8102E", GSW: "#FFC72C", HOU: "#CE1141", IND: "#FDBB30",
  LAC: "#C8102E", LAL: "#FDB927", MEM: "#5D76A9", MIA: "#98002E", MIL: "#00471B", MIN: "#78BE20",
  NOP: "#85714D", NYK: "#F58426", OKC: "#007AC1", ORL: "#0077C0", PHI: "#006BB6", PHX: "#E56020",
  POR: "#E03A3E", SAC: "#5A2D81", SAS: "#C4CED4", TOR: "#CE1141", UTA: "#F9A01B", WAS: "#E31837",
};

export const corTime = (sigla?: string | null) => (sigla && COR_TIME[sigla]) || "var(--line)";
