import { Component, lazy, type ComponentType, type ReactNode } from "react";

// Depois de uma atualização do site, quem estava com a versão antiga aberta pede
// arquivos que não existem mais (404) e a página ficava em branco. Recarrega uma
// vez para pegar a versão nova; se falhar de novo em 30 s, mostra o erro.
const MARCA = "garrafao-recarregou";

export function recarregarUmaVez(): boolean {
  try {
    const antes = Number(sessionStorage.getItem(MARCA) || 0);
    if (Date.now() - antes < 30_000) return false;
    sessionStorage.setItem(MARCA, String(Date.now()));
  } catch { /* sem sessionStorage: recarrega mesmo assim */ }
  window.location.reload();
  return true;
}

export function pagina<T extends ComponentType<any>>(carregar: () => Promise<{ default: T }>) {
  return lazy(() => carregar().catch((e) => {
    if (recarregarUmaVez()) return new Promise<{ default: T }>(() => undefined); // espera o reload
    throw e;
  }));
}

export class SemTelaBranca extends Component<{ children: ReactNode; chave: string }, { erro: Error | null; chave: string }> {
  state = { erro: null as Error | null, chave: this.props.chave };
  static getDerivedStateFromError(erro: Error) { return { erro }; }
  static getDerivedStateFromProps(p: { chave: string }, s: { chave: string }) {
    return p.chave !== s.chave ? { erro: null, chave: p.chave } : null; // trocou de página: tenta de novo
  }
  render() {
    if (!this.state.erro) return this.props.children;
    return (
      <div className="panel" style={{ padding: 20, maxWidth: 560 }}>
        <h2 style={{ marginTop: 0 }}>Não foi possível abrir esta página</h2>
        <p className="muted">Pode ser uma atualização do site no meio do caminho. Recarregar costuma resolver.</p>
        <p className="muted small">{this.state.erro.message}</p>
        <button className="btn" onClick={() => window.location.reload()}>Recarregar</button>
      </div>
    );
  }
}
