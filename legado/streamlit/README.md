# Site antigo (Streamlit), só para consulta

Primeira versão do site, de novembro de 2026, trocada pelo site em React (`frontend/`).
Este código não é testado nem vai para o servidor.

Para rodar como era:

```bash
git worktree add ../nba-stats-legado legado-streamlit
cd ../nba-stats-legado
python -m venv .venv && .venv/bin/pip install -e ".[web,nbaapi,injury]"
NBASTATS_DB=/caminho/da/copia.db .venv/bin/streamlit run src/nbastats/web/app.py
```

Use uma cópia do banco: a versão antiga pode não combinar com o banco atual.

## O que aprendemos

- Serviu bem para testar ideias rápido, só com Python.
- Cada clique recarregava a página inteira, e tabelas e gráficos eram difíceis de ajustar.
- A regra de negócio já ficava em `metrics/`, então a troca do site não mexeu nas contas.
- Por que trocamos: `docs/BACKLOG.md`, itens 6c e fase 7.
