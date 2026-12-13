import { createContext, lazy, Suspense, useContext, useState } from "react";
import { pagina, SemTelaBranca } from "./recarregar";
import { QueryClient, QueryClientProvider, useMutation, useQuery } from "@tanstack/react-query";
import { BrowserRouter, Navigate, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { api, api2, Meta, Modo, SenhaError } from "./api";
import Inicio from "./pages/Inicio";
const JogadorPage = pagina(() => import("./pages/Jogador"));
const Props = pagina(() => import("./pages/Props"));
const AoVivo = pagina(() => import("./pages/AoVivo"));
const Apostas = pagina(() => import("./pages/Apostas"));
const Comparar = pagina(() => import("./pages/Comparar"));
const Lesoes = pagina(() => import("./pages/Lesoes"));
const Ranking = pagina(() => import("./pages/Ranking"));
const Valor = pagina(() => import("./pages/Valor"));
const Jogos = pagina(() => import("./pages/Jogos"));
const Admin = pagina(() => import("./pages/Admin"));
const Calibracao = pagina(() => import("./pages/Calibracao"));
const Glossario = pagina(() => import("./pages/Glossario"));
const Tendencias = pagina(() => import("./pages/Tendencias"));
const MultiplaPage = pagina(() => import("./pages/Multipla"));
import { BarraMultipla } from "./multipla";
import { BotaoTema, Logo, MarcaNome, Site, useMarca } from "./marca";
import { ArrowLeftRight, BookOpen, ChartBar, CircleDollarSign, Ellipsis, Gem, Home, KeyRound, Layers, LayoutGrid, ListOrdered, LucideIcon, Radio, RotateCw,
  LogOut, Settings, Stethoscope, Target, TrendingUp } from "lucide-react";
import { Aviso } from "./icones";

type Prefs = { data: string; setData: (d: string) => void; betaniag: boolean; setBetaniag: (b: boolean) => void };
const Ctx = createContext<Prefs>(null!);
export const usePrefs = () => useContext(Ctx);

// Dia de jogos: o de Nova York, que só vira às 4h de lá (6h de Brasília). Pela data
// do aparelho, depois da meia-noite o site dizia "nenhum jogo" com jogo em andamento.
const today = () => new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit" })
  .format(new Date(Date.now() - 4 * 3600_000));

const qc = new QueryClient({
  defaultOptions: { queries: { staleTime: 60_000, retry: (n, e) => !(e instanceof SenhaError) && n < 1 } },
});

function Login({ modo, onOk, site }: { modo: Modo; onOk: () => void; site?: Site | null }) {
  const [login, setLogin] = useState("");
  const [s, setS] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <div className="login-bg">
    {!poucoMovimento() && (
      <Suspense fallback={null}>
        <Raios className="raios" raysOrigin="top-center" raysColor={site?.cor_destaque ?? "#f97316"} raysSpeed={0.6}
          lightSpread={0.9} rayLength={1.6} intensity={0.75} followMouse mouseInfluence={0.06} noiseAmount={0.05} />
      </Suspense>)}
    <Quadra />
    <div className="login-grade">
      <section className="login-intro">
        <h1 className="brand"><Logo size={44} /><MarcaNome nome={site?.nome ?? "NBA Stats"} /></h1>
        {site?.subtitulo && <p className="login-sub">{site.subtitulo}</p>}
        <ul className="login-itens">
          <li><Target size={18} strokeWidth={1.75} />Props com a linha e a odd das casas, e a chance do modelo</li>
          <li><TrendingUp size={18} strokeWidth={1.75} />Tendências do dia contra a linha da casa</li>
          <li><Radio size={18} strokeWidth={1.75} />Apostas acompanhadas ao vivo, com aviso no Telegram</li>
        </ul>
      </section>
      <form className="login cartao" onSubmit={async (e) => {
      e.preventDefault();
      setBusy(true);
      try { await api.login(login, s); onOk(); } catch (x) { setErr((x as Error).message); } finally { setBusy(false); }
    }}>
      <h2 className="login-tit">Entrar</h2>
      {modo === "usuarios" && <input className="input" placeholder="Login" value={login} autoFocus autoComplete="username"
        autoCapitalize="none" onChange={(e) => setLogin(e.target.value)} />}
      <input className="input" type="password" placeholder="Senha" value={s} autoFocus={modo !== "usuarios"}
        autoComplete="current-password" onChange={(e) => setS(e.target.value)} />
      <button className="btn primary" disabled={busy}>Entrar</button>
      {err && <div className="err">{err}</div>}
      </form>
    </div>
    </div>
  );
}

/** Meia quadra desenhada atrás do login (linhas finas na cor de destaque). */
function Quadra() {
  return (
    <svg className="quadra" viewBox="0 0 500 470" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
      <g fill="none" stroke="currentColor" strokeWidth="2">
        <rect x="10" y="10" width="480" height="450" />
        <rect x="170" y="10" width="160" height="190" />
        <circle cx="250" cy="200" r="60" />
        <path d="M30 10 V150 A220 220 0 0 0 470 150 V10" />
        <path d="M220 52 H280" /><circle cx="250" cy="62" r="8" />
        <path d="M190 460 A60 60 0 0 1 310 460" />
      </g>
    </svg>
  );
}

function TrocarSenha({ obrigatoria, onOk }: { obrigatoria?: boolean; onOk: () => void }) {
  const [f, setF] = useState({ atual: "", nova: "", repete: "" });
  const [err, setErr] = useState("");
  const [ok, setOk] = useState(false);
  return (
    <form className="login" onSubmit={async (e) => {
      e.preventDefault();
      if (f.nova !== f.repete) return setErr("As senhas novas não conferem.");
      try { await api.trocarSenha(f.atual, f.nova); setOk(true); setErr(""); onOk(); } catch (x) { setErr((x as Error).message); }
    }}>
      <h1>{obrigatoria ? "Crie sua senha" : "Trocar senha"}</h1>
      {obrigatoria && <p className="muted small" style={{ margin: 0 }}>Você entrou com uma senha provisória. Escolha a sua (mínimo 8 caracteres).</p>}
      <input className="input" type="password" placeholder={obrigatoria ? "Senha provisória" : "Senha atual"} value={f.atual}
        autoComplete="current-password" onChange={(e) => setF({ ...f, atual: e.target.value })} />
      <input className="input" type="password" placeholder="Nova senha" value={f.nova} autoComplete="new-password" onChange={(e) => setF({ ...f, nova: e.target.value })} />
      <input className="input" type="password" placeholder="Repita a nova senha" value={f.repete} autoComplete="new-password" onChange={(e) => setF({ ...f, repete: e.target.value })} />
      <button className="btn primary">Salvar</button>
      {ok && !obrigatoria && <div className="over">Senha trocada ✓</div>}
      {err && <div className="err">{err}</div>}
      {obrigatoria && <button type="button" className="btn" onClick={async () => { await api.sair(); qc.clear(); onOk(); }}>Sair</button>}
    </form>
  );
}

const sair = async () => { await api.sair(); qc.clear(); window.location.assign("/"); };

/** Carregando: blocos no formato do conteúdo, em vez de texto solto. */
export function Esqueleto({ linhas = 4 }: { linhas?: number }) {
  return <div className="esqueleto" aria-busy="true" aria-label="Carregando">{Array.from({ length: linhas }, (_, i) => <i key={i} />)}</div>;
}

const Raios = lazy(() => import("./reactbits/LightRays"));
const poucoMovimento = () => { try { return window.matchMedia("(prefers-reduced-motion: reduce)").matches; } catch { return true; } };

function Shell() {
  const { pathname } = useLocation();
  const [data, setData] = useState(today());
  const [betaniag, setB] = useState(() => { try { return localStorage.getItem("betaniag") === "1"; } catch { return false; } });
  const setBetaniag = (b: boolean) => { try { localStorage.setItem("betaniag", b ? "1" : "0"); } catch { /* sem storage */ } setB(b); };
  const meta = useQuery({ queryKey: ["meta"], queryFn: api.meta, refetchInterval: 5 * 60_000 });
  const saude = useQuery({ queryKey: ["saude"], queryFn: api.saude, staleTime: 600_000 });
  const marca = useMarca(meta.data?.site ?? saude.data?.site);
  const [, force] = useState(0);
  const reload = () => { qc.clear(); force((x) => x + 1); };
  if (meta.error instanceof SenhaError) return <Login modo={meta.error.modo} onOk={reload} site={saude.data?.site} />;
  if (meta.data?.usuario?.trocar_senha) return <TrocarSenha obrigatoria onOk={reload} />;
  const m = meta.data;

  return (
    <Ctx.Provider value={{ data, setData, betaniag, setBetaniag }}>
      <header className="top">
        <NavLink to="/" className="brand"><Logo /><MarcaNome nome={m?.site?.nome ?? "NBA Stats"} /></NavLink>
        <nav className="nav">
          <NavLink to="/" end>Início</NavLink>
          <NavLink to="/props">Props</NavLink>
          <NavLink to="/valor">Valor</NavLink>
          <NavLink to="/tendencias">Tendências</NavLink>
          <NavLink to="/lesoes">Lesões</NavLink>
          <NavLink to="/aovivo">Ao Vivo</NavLink>
          <NavLink to="/apostas">Apostas</NavLink>
          <NavLink to="/comparar">Comparar</NavLink>
          <NavLink to="/ranking">Ranking</NavLink>
          <NavLink to="/jogos">Jogos</NavLink>
        </nav>
        <span className="sp" />
        <Atualizar ultima={m?.atualizado ?? null} />
        <label className="toggle" title="BetânIAG"><input type="checkbox" checked={betaniag} onChange={(e) => setBetaniag(e.target.checked)} />BetânIAG</label>
        <input className="input" type="date" value={data} onChange={(e) => e.target.value && setData(e.target.value)} />
        <BotaoTema {...marca} />
        {m && <Conta meta={m} />}
      </header>
      {m?.alerta && <div className="alerta"><Aviso /> {m.alerta}</div>}
      <main className="main">
        <SemTelaBranca chave={pathname}>
        <Suspense fallback={<Esqueleto />}>
        <div className="pagina" key={pathname.split("/")[1] || "inicio"}>
        <Routes>
          <Route path="/" element={<Inicio />} />
          <Route path="/jogador/:id" element={<JogadorPage />} />
          <Route path="/props" element={<Props />} />
          <Route path="/valor" element={<Valor />} />
          <Route path="/tendencias" element={<Tendencias />} />
          <Route path="/multipla" element={<MultiplaPage />} />
          <Route path="/aovivo" element={<AoVivo />} />
          <Route path="/apostas" element={<Apostas />} />
          <Route path="/comparar" element={<Comparar />} />
          <Route path="/lesoes" element={<Lesoes />} />
          <Route path="/noticias" element={<Navigate to="/lesoes" replace />} />
          <Route path="/ranking" element={<Ranking />} />
          <Route path="/jogos" element={<Jogos />} />
          <Route path="/jogos/:id" element={<Jogos />} />
          <Route path="/conferencia" element={<Calibracao />} />
          <Route path="/calibracao" element={<Navigate to="/conferencia" replace />} />
          <Route path="/admin" element={m ? <Admin meta={m} /> : null} />
          <Route path="/conta" element={<TrocarSenha onOk={() => null} />} />
          <Route path="/mais" element={<Mais meta={m} />} />
          <Route path="/glossario" element={<Glossario />} />
        </Routes>
        </div>
        </Suspense>
        </SemTelaBranca>
      </main>
      <BarraMultipla />
      <nav className="bottom">
        <NavLink to="/" end><b><Home size={20} /></b>Início</NavLink>
        <NavLink to="/props"><b><ListOrdered size={20} /></b>Props</NavLink>
        <NavLink to="/aovivo"><b><Radio size={20} /></b>Ao Vivo</NavLink>
        <NavLink to="/apostas"><b><CircleDollarSign size={20} /></b>Apostas</NavLink>
        <MaisLink />
      </nav>
    </Ctx.Provider>
  );
}

const podeAdmin = (m: Meta) => m.modo !== "usuarios" || m.usuario?.papel === "admin";

function Conta({ meta }: { meta: Meta }) {
  const u = meta.usuario;
  return (
    <details className="conta">
      <summary title={u ? `${u.nome} (${u.papel})` : "Conta"}>{u ? u.nome.slice(0, 1).toUpperCase() : <Settings size={15} />}</summary>
      <div className="menu" onClick={(e) => { (e.currentTarget.closest("details") as HTMLDetailsElement).open = false; }}>
        {u && <div className="muted small" style={{ padding: "4px 10px" }}>{u.nome} · {u.papel}</div>}
        <NavLink to="/glossario">Glossário (siglas)</NavLink>
        <NavLink to="/conferencia">Conferência das estatísticas</NavLink>
        {podeAdmin(meta) && <NavLink to="/admin">Administração</NavLink>}
        {u && <NavLink to="/conta">Trocar senha</NavLink>}
        {meta.modo !== "aberto" && <a href="#" onClick={(e) => { e.preventDefault(); sair(); }}>Sair</a>}
      </div>
    </details>
  );
}

/** "15:30" (hoje), "ontem 22:10" ou "13/11 09:00", no horário do aparelho. */
export function quandoAtualizou(iso: string | null): string {
  if (!iso) return "nunca";
  const d = new Date(iso), hoje = new Date();
  const hm = d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  const ontem = new Date(hoje); ontem.setDate(hoje.getDate() - 1);
  if (d.toDateString() === hoje.toDateString()) return hm;
  if (d.toDateString() === ontem.toDateString()) return `ontem ${hm}`;
  return `${d.toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" })} ${hm}`;
}

function Atualizar({ ultima }: { ultima: string | null }) {
  const m = useMutation({
    mutationFn: () => api2.atualizar(true),
    onSuccess: () => { qc.invalidateQueries(); setTimeout(() => m.reset(), 4000); },
  });
  const label = m.isPending ? "Atualizando…" : m.isSuccess ? "Atualizado ✓" : m.isError ? "Falhou" : "Atualizar dados";
  const velho = ultima != null && Date.now() - new Date(ultima).getTime() > 3 * 3600_000;
  return (
    <span className="upd-wrap">
      <span className={`ult ${velho ? "aviso" : ""}`} title="Última atualização dos dados (box scores, injury report, agenda e notícias)">
        dados de {quandoAtualizou(ultima)}</span>
      <button className="btn upd" disabled={m.isPending}
        title={m.isError ? String((m.error as Error).message) : `Atualizar agora (última: ${quandoAtualizou(ultima)})`}
        onClick={() => m.mutate()}><RotateCw size={14} className={m.isPending ? "gira" : ""} /> <span className="lbl">{label}</span></button>
    </span>);
}

function MaisLink() {
  const { pathname } = useLocation();
  const on = ["/mais", "/glossario", "/comparar", "/lesoes", "/ranking", "/jogos", "/conferencia", "/admin", "/conta"].some((p) => pathname.startsWith(p));
  return <NavLink to="/mais" className={on ? "active" : ""}><b><Ellipsis size={20} /></b>Mais</NavLink>;
}

function Mais({ meta }: { meta?: Meta }) {
  const items: [string, LucideIcon, string, string][] = [["/valor", Gem, "Valor", "Props com edge: nossa chance acima da que a odd paga"],
                 ["/tendencias", TrendingUp, "Tendências do dia", "O que vem se repetindo contra a linha da casa"],
                 ["/multipla", Layers, "Criar aposta (múltipla)", "A chance real do conjunto, com a correlação entre as pernas"],
                 ["/lesoes", Stethoscope, "Lesões", "Injury report, efeito cascata e quem pode voltar"],
                 ["/comparar", ArrowLeftRight, "Comparar", "Jogador × jogador, time × time e tendências"],
                 ["/ranking", ChartBar, "Ranking", "Médias, últimos jogos, por 36 min e arremesso"],
                 ["/jogos", LayoutGrid, "Jogos", "Box score completo de cada jogo"],
                 ["/conferencia", Target, "Conferência", "Quando o site disse X%, quanto acertou"],
                 ["/glossario", BookOpen, "Glossário", "O que quer dizer cada sigla (PRA, H2H, DvP, CLV...)"]];
  if (meta && podeAdmin(meta)) items.push(["/admin", Settings, "Administração", "Usuários, acessos, carga e backup"]);
  if (meta?.usuario) items.push(["/conta", KeyRound, "Trocar senha", meta.usuario.nome]);
  return (
    <>
      <h1>Mais</h1>
      <div className="games">{items.map(([to, Icone, t, s]) => (
        <NavLink key={to} to={to} className="game mais-item" style={{ color: "inherit" }}>
          <b style={{ fontSize: "1.05rem" }}><Icone size={18} className="ico" /> {t}</b><div className="d">{s}</div></NavLink>))}
        {meta && meta.modo !== "aberto" && <a href="#" className="game" style={{ color: "inherit" }} onClick={(e) => { e.preventDefault(); sair(); }}>
          <b style={{ fontSize: "1.05rem" }}><LogOut size={18} className="ico" /> Sair</b><div className="d">Encerrar a sessão neste aparelho</div></a>}
      </div>
    </>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={qc}>
      <BrowserRouter><Shell /></BrowserRouter>
    </QueryClientProvider>
  );
}
