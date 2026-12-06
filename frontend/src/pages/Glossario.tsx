import { useMemo, useState } from "react";

// Siglas e termos do site. Texto de ajuda: os números e regras ficam em metrics/ e config/.
const GRUPOS: [string, [string, string][]][] = [
  ["Mercados (tipos de aposta)", [
    ["Pontos, Rebotes, Assist.", "Pontos, rebotes e assistências do jogador no jogo."],
    ["PRA", "Pontos + Rebotes + Assistências somados."],
    ["PR", "Pontos + Rebotes."],
    ["PA", "Pontos + Assistências."],
    ["RA", "Rebotes + Assistências."],
    ["3FM / 3FA", "Bolas de 3 convertidas (made) / tentadas (attempted)."],
    ["2FM / 2FA", "Arremessos de 2 convertidos / tentados."],
    ["FTM / FTA", "Lances livres convertidos / tentados."],
    ["Roubos, Tocos, Turnovers", "Bolas roubadas, bloqueios e erros que entregam a posse ao adversário."],
    ["Duplo-duplo / Triplo-duplo", "10 ou mais em duas (ou três) categorias entre pontos, rebotes, assistências, roubos e tocos."],
  ]],
  ["Janelas e recortes", [
    ["L5 / L10 / L20", "Últimos 5, 10 ou 20 jogos (last). A % é quantas vezes passou da linha."],
    ["26/27, 25/26", "Temporada atual e a anterior."],
    ["H2H", "Head to head: só os jogos contra o adversário de hoje, em todas as temporadas."],
    ["PO", "Playoffs."],
    ["Casa / Fora", "Jogos em casa ou fora."],
    ["Sem descanso", "Jogo no dia seguinte a outro (back-to-back)."],
    ["Sem lavada", "Tira os jogos decididos por 20+ pontos no 4º quarto (garbage time), em que os titulares saem cedo."],
    ["8/18 · méd 9", "Passou da linha em 8 de 18 jogos; média de 9 no período."],
  ]],
  ["Análise", [
    ["Projeção", "Quanto o site espera que o jogador faça hoje: forma recente, temporada, minutos, adversário, ritmo e desfalques."],
    ["DvP", "Defense vs Position: quanto o adversário cede à posição do jogador. 1º = cede menos; 30º = cede mais (bom para o over)."],
    ["Posição (estimada)", "G armador, F ala, C pivô; PG/SG/SF/PF/C estimadas pelo perfil do jogador."],
    ["Ritmo", "Posses por jogo (pace). Ritmo alto = mais chances de pontuar."],
    ["Saldo", "Pontos feitos menos sofridos por jogo."],
    ["Margem esperada / blowout", "Por quanto um time deve vencer e a chance de lavada (titulares jogam menos)."],
    ["Uso", "Quanto das jogadas do time terminam com o jogador."],
    ["Game Score", "Nota de um jogo do jogador (pontos, arremessos, rebotes, assistências, roubos, tocos, erros)."],
    ["TS%", "True shooting: aproveitamento que junta 2, 3 e lances livres."],
    ["Por 36 min", "Média ajustada como se jogasse 36 minutos."],
    ["E se jogar X minutos?", "Refaz a projeção com outros minutos (ex.: se o titular sair cedo)."],
  ]],
  ["Linhas e apostas", [
    ["Linha", "O número da casa: over = acima dele, under = abaixo."],
    ["Linha ref", "Sem linha da casa, o site usa o L10 arredondado para x,5 só como referência."],
    ["Odd", "Quanto a casa paga por unidade (decimal: 1,90 paga 0,90 de lucro)."],
    ["Chance (Over / Under)", "Probabilidade calculada pelo site de passar ou ficar abaixo da linha."],
    ["Odd justa", "1 ÷ chance: a odd que empataria no longo prazo. Odd da casa acima dela = valor."],
    ["Valor esp. (EV)", "Retorno esperado por unidade apostada. +5% = em média ganha 0,05 u por aposta."],
    ["Edge", "Nossa chance menos a chance que a odd paga."],
    ["Empate (push)", "Linha inteira (ex.: 20) e o jogador faz exatamente 20: a aposta é devolvida."],
    ["Casas", "DraftKings, FanDuel, BetMGM e Pinnacle (PropLine). Em negrito, a de maior valor esperado em cada lado."],
    ["CLV", "Closing line value: a sua odd contra a da casa no início do jogo, sem a margem. Positivo = pegou preço melhor que o mercado final."],
    ["u (unidade)", "Tamanho padrão da aposta; o valor em R$ fica nas Configurações."],
    ["ROI", "Lucro ÷ total apostado."],
  ]],
  ["Lesões (injury report)", [
    ["Out", "Fora do jogo."],
    ["Doubtful", "Dúvida, provavelmente fora (~25% de jogar)."],
    ["Questionable", "Dúvida (~50%)."],
    ["Probable", "Deve jogar (~75%+)."],
    ["Efeito cascata", "Quem ganha minutos e uso quando um companheiro sai."],
  ]],
  ["BetânIAG", [
    ["Selo (Forte, Boa, Especulativa, Neutra)", "Nível da oportunidade pela chance e pelo valor esperado; Especulativa = valor pequeno ou incerto."],
    ["Sem valor", "A odd não paga a chance calculada."],
    ["Pré-análise", "Ainda falta o injury report perto do jogo, ou há dúvida relevante."],
    ["Validada", "Injury report recente sem dúvidas relevantes."],
    ["Em andamento / encerrado", "O jogo já começou / já terminou."],
  ]],
  ["Conferência", [
    ["Calibração", "Quando o site disse 60%, quantas vezes bateu. Perto da diagonal = honesto."],
    ["Brier", "Erro das chances (0 = perfeito; 0,25 = chute de 50%)."],
  ]],
];

const sem = (s: string) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

export default function Glossario() {
  const [q, setQ] = useState("");
  const grupos = useMemo(() => GRUPOS.map(([g, itens]) => [g, itens.filter(([t, d]) => !q || sem(t + " " + d).includes(sem(q)))] as const)
    .filter(([, itens]) => itens.length), [q]);
  return (
    <>
      <h1>Glossário</h1>
      <input className="input" placeholder="Buscar sigla ou termo (ex.: DvP, H2H, CLV)" value={q} onChange={(e) => setQ(e.target.value)}
        style={{ width: "100%", maxWidth: 420, marginBottom: 12 }} />
      {grupos.map(([g, itens]) => (
        <section key={g} className="panel" style={{ marginBottom: 12 }}>
          <h2 style={{ marginTop: 0 }}>{g}</h2>
          <dl className="glossario">{itens.map(([t, d]) => <div key={t}><dt>{t}</dt><dd>{d}</dd></div>)}</dl>
        </section>))}
      {!grupos.length && <p className="muted">Nada encontrado.</p>}
    </>
  );
}
