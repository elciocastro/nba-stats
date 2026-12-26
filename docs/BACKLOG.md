# Backlog do nba-stats

Atualizado em 2026-12-13. Ordem de cima para baixo = ordem sugerida.
Legenda: **[P0]** bloqueia o resto · **[P1]** necessário para o MVP ·
**[P2]** melhoria · **[?]** depende de decisão com o colega.

## Estado atual

Atualizado em 2026-12-13 (288 testes, mais 5 de contrato). Detalhes do que o site faz no README.

- **Dados**: nba_api validada contra o nba.com (seção 1); duas temporadas na
  base; agenda, injury report oficial (a cada 15 min) e zonas de arremesso.
- **Análise**: 18 mercados, DvP, posição estimada, projeção calibrada (2% a
  4% melhor que o L10), margem e risco de blowout, com/sem companheiro,
  chance de over/under calibrada contra a linha.
- **Site**: Props com tabela de calor no computador e cartões no celular,
  página do jogador (H2H, recortes, minutos), Comparar, Notícias, Apostas,
  Linhas, Matchups (tabela), DvP e as antigas. Protocolo BetânIAG e IA
  configurados e desligados por padrão.
- **Feito por PR**: #1 fonte nba_api · #2 matchups e DvP · #3 fase 1 (dados)
  · #4 fase 2 (projeção) · #5 fase 3 (linhas e visual) · #6 fase 4
  (apostas) · fase 5 (BetânIAG, H2H, computador) no PR seguinte.

**Fase 8 (2026-11-15)**: Ranking e Jogos no site novo, login por usuário com
painel de administração, cron, backup, alerta de carga e CI
(`docs/decisoes/0010-acesso-operacao-e-diferenciais.md`).

**Fase 9 (2026-11-15)**: calibração pública, efeito cascata, alertas e resumo
no Telegram (desligados até criar o bot), sem lavadas, diário de apostas,
jogo responsável, filtros salvos e PWA (`docs/decisoes/0011-fase9-diferenciais.md`).

**Fase 12 (2026-12-03 a 05)**: página Valor (edge, #21, #25), carga que busca
os dias perdidos (#22), empate na linha inteira (#23), backups do PC e da VPS
(#24), visual de Props e Jogos (#26), Streamlit como legado (#27), Início A
com jogos clicáveis e linhas ao vivo (#28, #29), odds automáticas da PropLine
(#30, #31), desempenho (#32: contas da temporada uma vez só e aquecimento a
cada carga; 41 s → 4,7 s na VPS) e CLV nas apostas.

**11 a 13/12**: carga, backup e Telegram na VPS (12i, 12k–12m), apostas ao vivo (12n), tendências em frases (12o), alvos e movimento da linha (12p), múltipla com correlação e registro (12q), total/handicap do jogo (12r) e revisão visual (12s).

**Próximo**: comparar a chance do site com a das casas
(2f, a partir de ~20/12), validar o selo (5i) e mostrar ao colega (2.1).

## 12. Operação e odds — [P1]

- [x] **12a. Odds carregadas na VPS.** A carga roda no PC (o stats.nba.com
  bloqueia a VPS) e, com o PC desligado, nada entra: de 04/12 01:00 a 05/12
  20:48 não houve carga, e as odds de fechamento desses jogos se perderam (a
  PropLine só mostra odd de antes do jogo). A PropLine responde de qualquer
  lugar. *Feito:* o site na VPS busca sozinho a cada 15 min
  (`NBASTATS_ODDS_MIN=15` e `PROPLINE_API_KEY` no `/opt/nba-stats/.env`), sem
  gravar no `sync_log`; o PC continua buscando no `atualizar` e, na
  importação, vale a odd mais nova das duas máquinas.
- [x] **12b. Comparar casas** (9j): página do jogador com a tabela das casas
  (linha, odds e valor esperado; em negrito a melhor de cada lado; clique usa a
  linha), "N casas" em Props; o Valor já escolhia a melhor casa.
- [x] **12c. Aviso de site fora do ar** (6.6): `nbastats monitorar <url>` no cron
  do PC a cada 5 min (`MONITOR_URL=... deploy/cron.sh instalar`); duas falhas
  seguidas avisam uma vez (notificação do Windows e Telegram, se ligado) e
  avisam de novo quando volta. Com o PC desligado não há aviso: para isso, um
  monitor externo (UptimeRobot, grátis) em `/api/saude`.
- [x] **12i. Telegram pelo site (VPS)**: alertas e resumo saem do site
  (`NBASTATS_ALERTAS_MIN` no .env da VPS), com a configuração da tela
  (Administração → Configurações → Alertas: ligar, grupo, hora do resumo...),
  "Procurar grupos" e "Enviar teste". Token só no .env. O cron do PC não envia
  mais (o aviso de site fora do ar continua no PC).
- [x] **12j. "Nenhum jogo" com jogo no dia**: (1) o site usava a data do
  aparelho, que vira à meia-noite de Brasília com jogos de Nova York em
  andamento; agora o dia de jogos é o de Nova York e só vira às 6h de Brasília
  (`nba_day`, no site e na API). (2) A final da Copa NBA (gameId 006…, 11/12)
  era descartada pela agenda; agora entra (não conta nas estatísticas, então
  aposta nela não é conferida sozinha).
- [x] **12k. Aviso de dados atrasados no Telegram**: a carga roda no PC (o
  stats.nba.com bloqueia a VPS) e parou com o PC desligado/dormindo (08/12
  00:45 a 10/12 21:15; 11/12 01:15 a 17:30). O site avisa no privado (ou no
  grupo) se a última carga passar de `aviso_carga_horas` (2 h) no horário de
  carga, uma vez por parada, e avisa quando volta.
- [x] **12l. VPS sem depender do PC**: em 11/12 o stats.nba.com respondeu
  normalmente à VPS (a carga inteira levou 11 s, ~100 MB); a carga passou a
  rodar no site da VPS (`nbastats/carga.py`, `NBASTATS_CARGA=1`), com os
  horários do cron. O PC só traz a cópia do banco e vigia o site. Se a NBA
  voltar a bloquear: aviso no Telegram e volta para o PC (README, "Carga").
- [x] **12m. Backup na VPS e PC enxuto**: com a carga na VPS, ela faz uma cópia
  por dia do próprio banco (5h, `data/backup`, 14 cópias). O cron do PC
  (`VPS_BACKUP=1`) ficou só com o aviso de site fora do ar e a cópia horária do
  banco da VPS: sem carga repetida na NBA e na PropLine.
- [x] **12n. Suas apostas ao vivo e registro rápido** (ideia do Pikkit): no Ao
  Vivo, "Suas apostas de hoje" com o parcial contra a linha, o final projetado
  e a chance de ganhar; over ganha na hora em que passa, under perde na hora em
  que estoura, o resto no fim do jogo. Aviso no Telegram (conversa de aviso)
  quando cada aposta se decide (`apostas_ao_vivo`). Botão "+ apostar" no
  Início, no Valor e em Props, sem abrir a página do jogador.
- [x] **12o. Tendências do dia em frases** (Props.Cash/Linemate): página
  Tendências, bloco no Início e 3 frases no resumo das 17h. Só linha da casa;
  últimos 5/10/20, contra o adversário, temporada, casa/fora e sem descanso,
  com a força pelo limite de Wilson (`config/tendencias.yaml`).
- [x] **12p. Alvos e movimento da linha**: a carga guarda cada mudança de
  linha/odd (`odds_history`). Selo "linha mexeu" em Props e no jogador (▼1 ou
  "over +6pp"), tabela por casa em "Movimento da linha". "Me avise quando…" na
  página do jogador (odd, linha ou valor esperado; todas as casas, a cada 5
  min; avisa uma vez no Telegram) e a lista de alvos em Apostas.
- [x] **12q. Criar aposta (múltipla) com correlação**: "+ Adicionar à múltipla"
  no registro rápido, boletim no aparelho e página /multipla com a chance de
  cada perna, a correlação de cada par (jogos passados; encolhida com pouca
  amostra; under inverte; jogos diferentes = 0), a chance do conjunto
  (cópula gaussiana), a odd justa e o valor esperado com a odd da casa.
  Registro em Apostas ("Registrar múltipla" com a odd da casa): tabelas
  `parlays`/`parlay_legs`, conferida junto com as simples (uma perna perdida
  perde tudo; devolvida/anulada sai da conta e a odd é recalculada), resumo
  à parte e unidades contando no jogo responsável.
- [x] **12r. Total e handicap do jogo** (PropLine, na mesma chamada das props):
  `game_odds`; chips "total 221.5 · alto" e "casa: ORL −7.5" no Início (âmbar
  quando difere do nosso modelo em 6+ pontos), linha da casa, nível do total e
  pontos esperados de cada time na página do jogador, e no bloco de jogos do
  resumo. Não entra na projeção (só contexto).
- [x] **12f. Glossário** das siglas (menu ⚙ e "Mais"; link na página do jogador).
- [x] **12g. Tela branca depois de atualizar o site** (arquivo da versão antiga):
  recarrega sozinho uma vez; outros erros mostram aviso com "Recarregar".
- [x] **12d. Dois layouts do Início**: "Jogos primeiro" (A) e "Apostas
  primeiro" (B: a oportunidade de maior valor esperado em destaque, com a
  chance que a odd paga ao lado; depois as outras, em alta e os jogos; sem
  notícias). A escolha fica no aparelho; `?layout=apostas` também escolhe.
- [x] **12e. Tema claro e fotos/logos** conferidos (Início, Props, Jogador,
  Apostas; 1300 e 390 px). As fotos não apareciam nos testes porque o CDN da
  NBA recusa navegador headless; com user agent normal carregam.
- [x] **12h. Jogo em andamento gravado como "Final"**: o LeagueGameLog já traz
  o jogo em andamento com placar e números parciais (WL vazio). Ficava como
  encerrado na Última rodada e nos destaques, e a conferência de apostas
  poderia fechar uma aposta no meio do jogo. Agora a carga ignora jogo sem WL
  (entra na carga seguinte ao fim do jogo). E o jogo só é gravado junto com
  os jogadores: logo depois do fim, o log dos times fecha antes do dos
  jogadores, e um "Final" sem jogadores faria a conferência anular apostas.
- [x] **12s. Visual sem cara de IA** (PR #53 e revisão das páginas restantes):
  fonte de texto no lugar de terminal nos rótulos e cabeçalhos, sem brilho e
  menos laranja, ícones Lucide no lugar de emojis/símbolos soltos e ponto
  decimal consistente.

---

## 1. Validar a fonte de dados (no WSL) — [P0]

- [x] **1.1 Instalar e rodar os testes**
  `pip install -e ".[api,nbaapi,injury,dev]" && pytest`
  *Feito em 2026-11-14:* 26 testes passando.
- [x] **1.2 Primeira carga pequena com nba_api**
  `nbastats sync-daily --days 7`. Pronto quando: `nbastats jogo GSW CHI` (ou
  outro confronto da semana) mostrar o placar e os jogadores batendo com o site
  da NBA.
  *Feito em 2026-11-14:* 51 jogos e 1145 linhas em ~5 s (07/11 a 14/11),
  `sync_log` com `status = 'ok'`. Conferido `nbastats jogo SAS GSW`
  (13/11, GSW 85 @ SAS 123): a soma dos pontos bate com o placar dos dois
  times, os minutos somam 240 e o +/- soma −190 (5 × −38). Observações para
  o 1.3: os minutos vêm inteiros e jogadores DNP não aparecem.
- [x] **1.3 Conferir os dados contra uma fonte oficial**
  Escolher 2 ou 3 jogos e comparar pontos, rebotes, assistências e minutos com
  o box score do nba.com. Atenção: jogo com prorrogação, jogador que não
  entrou (DNP) e jogo adiado.
  *Feito em 2026-11-14:* comparados com o `BoxScoreTraditionalV3` (o box
  score da página do jogo no nba.com) WAS 140 × DET 144 (12/11, duas
  prorrogações, 290 min), IND 106 × NYK 104 e ORL 107 × MIL 99 (13/11).
  Placar, pontos, rebotes e assistências de todos os jogadores idênticos;
  minutos batem, mas gravados inteiros (perde os segundos). DNP: não entram
  na base (18 nos 3 jogos), o que é o certo para as médias. Adiado: o
  `LeagueGameLog` só traz jogo disputado, então não há registro a corrigir;
  todos os 1498 jogos estão `Final`.
- [x] **1.4 Carga das duas temporadas**
  `nbastats sync-season 2025` e `nbastats sync-season 2026`. Medir o tempo e
  anotar aqui. Se o stats.nba.com der timeout, aumentar a pausa em
  `nba_api_source._default_fetcher` (hoje 0,7 s).
  *Feito em 2026-11-14:* 2025 → 1315 jogos e 28 572 linhas em 6,4 s;
  2026 → 183 jogos e 4126 linhas em 4,5 s. Sem timeout; a pausa ficou como
  está.
- [x] **1.5 Se algo falhar**, o erro fica em `sync_log` (`status = 'error'`).
  Ajustar o mapeamento em `sources/nba_api_source.py` e criar um teste com a
  resposta real que quebrou.
  *2026-11-14:* nenhuma falha; `sync_log` sem nenhum `status = 'error'`.

## 2. Validar com o colega — [P0] [?]

- [ ] **2.1 Mostrar o site rodando** (https://nba.elciocastro.com)
  e anotar o que ele usaria e o que falta.
- [ ] **2.2 Definir os critérios reais de "jogador em potencial"**
  Hoje os pesos em `config/potencial.yaml` são um chute. Pedir 3 a 5
  critérios concretos (ex.: "até 3 anos de liga, minutos subindo e +20% de
  rebotes nos últimos 10 jogos").
- [ ] **2.3 Listar as 3 perguntas que ele mais quer responder** com o site.
  Elas viram as próximas telas.
- [ ] **2.4 Decidir: seguir com nba_api ou assinar a BALLDONTLIE**
  Assinar quando: o site for para um servidor, ou o nba_api ficar instável,
  ou faltar dado que só a BALLDONTLIE tem. Ao trocar, recarregar o banco do
  zero (ver `docs/decisoes/0002-validar-com-nba-api.md`).

## 3. Dados — [P1]

- [x] **3.1 Draft e posição com nba_api**
  O `LeagueGameLog` não traz. Buscar uma vez por jogador
  (`commonplayerinfo` ou `commonallplayers`) e gravar em `players`. Sem isso o
  filtro de anos de liga não funciona com nba_api.
  *Feito em 2026-11-14:* `PlayerIndex`, uma chamada por carga. Posição só em
  G/F/C (ver `docs/decisoes/0003-matchup-dvp.md`).
- [x] **3.2 Time do jogador por jogo** (Ranking mostra "GSW/CHI"; 2026-11-15)
  Hoje `players.team_id` é o time mais recente; quem foi trocado aparece no
  time novo em toda a temporada no ranking. Usar `player_game_stats.team_id`
  nas médias ou mostrar "GSW/CHI".
- [x] **3.3 Conferência e divisão com nba_api**: tabela fixa dos 30 times
  (entra na próxima carga).
- [x] **3.4 Atualização diária automática** (`deploy/cron.sh instalar`)
  Cron no WSL (exemplo no README). Verificar que o WSL está ligado no
  horário; se não, Agendador de Tarefas do Windows chamando `wsl -e`.
- [x] **3.5 Alerta de falha da carga** (faixa no topo, `nbastats saude`)
  Se o último `sync_log` for erro ou tiver mais de 36 h, avisar
  (e-mail, Telegram ou só um aviso no topo do site).
- [x] **3.6 Backup do `data/nba.db`** (`nbastats backup`, diário no cron,
  14 cópias em `data/backup`; botão na Administração).

## 3b. Matchups (L5/L10 × DvP) — [P0]

Pedido do colega em 2026-11-14. Método em `docs/decisoes/0003-matchup-dvp.md`
e `0004-dados-fase1.md`. Uma fase por PR.

**Fase 0 — base (PR #2, feito)**: L5/L10, uso, DvP temporada e 15 dias,
ritmo, saldo, desfalques, nota por critério, agenda, telas Matchups e DvP,
`nbastats matchup` e `backtest`.

**Fase 1 — dados**
- [x] 1a. Mercados: PRA, PR, PA, RA, 2FM/2FA, 3FM/3FA, FTM/FTA, roubos,
  tocos, turnovers, duplo e triplo-duplo.
- [x] 1b. Injury report oficial: Out sai da lista; Doubtful, Questionable e
  Probable ficam marcados; desfalques do relatório.
- [x] 1c. 5 posições estimadas (o DvP segue G/F/C; ver 0004).
- [x] 1d. `nbastats atualizar` com intervalo mínimo e botão "Atualizar agora".
- [x] 1e. Cron a cada 15 min no WSL (`deploy/cron.sh`; instalado em 2026-11-15).

**Fase 2 — análise** (método e números em `docs/decisoes/0005-projecao.md`)
- [x] 2a. Projeção com número; fora da amostra erra 2% a 4% menos que o L10
  em todos os mercados. `nbastats calibrar` refaz a calibração.
- [x] 2b. Com e sem o companheiro desfalcado.
- [x] 2c. Margem esperada e risco de blowout pelos saldos, mando e desfalques.
- [x] 2d. Amostra pequena: temporada anterior vale 5 jogos; DvP encolhido
  pela amostra.
- [x] 2e. Zonas de arremesso e encaixe com o adversário (ainda sem validação
  retroativa: é uma fotografia da temporada).
- [x] 2f. Recalibrar com a temporada 2026-27. *Testado em 2026-12-03 e adiado:*
  com 1667 a 2119 jogador-jogo de novembro, pts, reb, ast e pra erraram 0,2% a
  0,5% mais do que com os parâmetros de 2025. Tentar de novo em janeiro.
  *Testado em 2026-12-04:* a projeção média sai 1% a 2% baixa em todas as
  temporadas, mas subi-la (ajuste em 2025, medida em nov/2026) aumentou o erro
  médio em todos os mercados e piorou o Brier de pts, pra, pr e pa. Deslocar a
  chance por mercado só melhorou além do acaso em pr, fta e fg3a, e pouco.
  Mantido como está. *Conferido em 2026-12-08* (537 apostas de 05 a 07/12, chance
  gravada antes do jogo × odd da casa × resultado): quanto maior o valor
  esperado, mais o modelo exagerava (+20% dava 65% e bateu 46%; a casa dava
  48%); a casa previu melhor (Brier 0,2418 × 0,2450) e a melhor mistura foi
  20–30% modelo. Agora, com odd da casa, a chance final é 30% modelo + 70% casa
  sem margem (`mistura_mercado.peso_modelo`, editável na tela). As previsões
  seguem guardando a chance pura do modelo. **Recalibrar o peso por volta de
  20/12** (e ver se algum mercado merece mais peso do modelo).
  *Recalibrado em 2026-12-26* (6.420 linhas da casa de 05 a 25/12, chance
  gravada antes do jogo × casa sem margem × resultado): o modelo sozinho errou
  mais que a casa em todos os mercados (Brier 0,2499 × 0,2466); o melhor peso
  ficou em 0,1-0,2 nas duas metades do período (até 15/12 e depois). **Peso
  baixou de 0,3 para 0,2.** Peso por mercado não se sustentou: escolhido na
  primeira metade (pts 0,3, pra 0) e medido na segunda, ficou igual ao fixo.
  Valor esperado ≥5% na segunda metade: 0,3 deu 178 apostas e −3,6%; 0,2 deu
  58 e −0,7%. Ou seja, o modelo não bate a casa com folga; o peso menor só tira
  "valor" falso da tela. Rever em janeiro com mais dados.
- [x] 2h. Pesos das tendências por tipo (`config/tendencias.yaml`, `pesos` e
  `h2h_sozinho`). Backtest 04–10/12 (300 frases × resultado, odd da casa):
  casa/fora 79% de acerto (+37%), L10 63% (+9%), H2H 53% (−4%), "5 de 5" 50%
  (−13%); todas juntas 57% e 0%. Com os pesos novos: 63% e +9% (as 10 do dia:
  72% e +25%). Pesos ajustados nos mesmos dias que mediram, então **rever em
  20/12 com 11–19/12**, que o ajuste não viu. *Revisto em 2026-12-26* (11 a
  25/12, 14 rodadas, dias que o ajuste não viu): as frases perdem para a linha
  da casa com qualquer peso. Antes do ajuste: 769 frases, 51%, −10%; com os
  pesos de 13/12: 748, 54%, −6% (as 10 do dia: −19%). O +9% de 13/12 era
  sobreajuste. Nem "modelo concorda" salva (−7%; com valor esperado ≥0, −17%).
  Pesos mantidos (perdem menos que os antigos); tendência é informação, não
  palpite.
- [x] 2g. Fotografia diária das zonas (`shot_zones_daily`, desde 15/11/2026);
  validar o encaixe quando houver alguns meses.

**Fase 3 — linhas de aposta e visual** (ver `docs/decisoes/0006-linhas-e-visual.md`)
- [x] 3a. Linha e odds digitadas (detalhe do jogador, página Linhas ou
  `nbastats linha`); taxa de acerto (L5, L10, L20, temporada, casa, fora,
  contra o adversário); diferença para a projeção.
- [x] 3c. Chance de over/under calibrada por mercado (binomial negativa ou
  normal), odd justa e valor esperado.
- [x] 3d. Página Props dinâmica: tema escuro, abas de mercado, chips dos
  jogos, janela L5/L10/L20/temporada, foto, barras contra a linha, detalhe.
- [x] 3b. Odds automáticas da PropLine (tabela `odds`; DraftKings, FanDuel,
  BetMGM e Pinnacle; `config/odds.yaml`). A digitada vale mais (#30).
  Casas brasileiras (Stake, 1win, 99play...) não estão na PropLine.

**Fase 4 — registro de apostas** (ver `docs/decisoes/0007-registro-de-apostas.md`)
- [x] 4a. Guardar aposta (jogador, mercado, linha, lado, odd, unidades, casa)
  com a fotografia do momento (chance, projeção, valor esperado).
- [x] 4b. Conferência automática depois do jogo (ganha, perdida, devolvida,
  anulada se não jogou), no `atualizar`, no botão do site e em `nbastats apostas`.
- [x] 4c. Página Apostas: acerto real x chance média, lucro, ROI, curva e
  desempenho por mercado, unidades, faixa de chance e lado.
- [x] 4d. CLV (closing line value): a última odd da casa antes do jogo é a de
  fechamento; o CLV é o retorno esperado da aposta pelo preço justo (sem a
  margem) dessa odd. Linha diferente é convertida pela distribuição do
  mercado. Usa a casa da aposta se a PropLine a trouxer; senão a primeira de
  `config/odds.yaml`. Página Apostas: coluna, média e % que bateu o fechamento.

**Fase 5 — Protocolo BetânIAG** (0008 e `docs/decisoes/0009-fase5-betaniag-desktop-h2h.md`)
- [x] 5a. Texto do protocolo recebido e analisado.
- [x] 5b. Respostas do colega (0009): paleta de cores, unidades em espera,
  IA configurada sem executar, sem banca, futebol/MMA preparados.
- [x] 5c. Chance do mercado sem a margem da casa e vantagem no checklist.
- [x] 5d. Selo BetânIAG na lista (cor e nível; unidade sugerida desligada).
- [x] 5e. Checklist do protocolo na página do jogador e selo de validação.
- [x] 5f. Página Comparar: jogador × jogador, time × time, tendências.
- [x] 5g. Relatório BetânIAG com IA e pergunta livre (desligado:
  `ia.habilitado`, `ANTHROPIC_API_KEY`, `pip install -e ".[ia]"`).
- [x] 5j. H2H em todas as temporadas; janelas temporada/H2H/L5/L10/L20/anterior.
- [x] 5k. Notícias: mudanças entre injury reports e quem pode voltar, com
  "PRA com X minutos".
- [x] 5m. Página inicial com destaques: jogos do dia, melhores
  oportunidades e jogadores em alta.
- [x] 5n. Cores nos valores (jogo a jogo e H2H) contra a média do jogador.
- [ ] 5i. Validar as faixas do selo e ligar a unidade sugerida quando o
  registro de apostas tiver amostra (dezenas de apostas por faixa).
- ~~5h. Gestão de banca~~: fora do escopo (o site é de estatística).
- [ ] 5l. Futebol e MMA: só quando houver fonte de dados (YAML pronto).

**Fase 6 — visual**
- [x] 6a. Primeira versão dinâmica (página Props, fase 3d).
- [x] 6b. Props no celular: cartões compactos, abas com rolagem lateral,
  filtros recolhidos, detalhe enxuto (conferido em 390 px e 1280 px).
- [x] 6d. Acesso pelo celular: rede espelhada do WSL ou `portproxy`, porta
  8100 do site novo (passo a passo no README); criar usuários antes de abrir.
- [x] 6e. Computador: tabela de calor (temporada, H2H, L5, L10, L20,
  anterior, projeção, DvP), layout escolhido pelo navegador ou na barra
  lateral, página do jogador em duas colunas (conferido em 1280 e 390 px).
- [x] 6c. **Trocar o front** (feito na fase 7) (Streamlit limita interação: cada clique
  recarrega a página, sem hover, tabelas e gráficos pouco customizáveis).
  Proposta: API FastAPI sobre `metrics/` + front React, página a página
  (Início e Jogador primeiro). Aguardando decisão.

**Fase 7 — API + site novo** (pedido em 2026-11-14, com sugestões do Coni)
- [x] 7a. API FastAPI (`src/nbastats/api/`) sobre `metrics/`, sem regra nova:
  jogos do dia, props por mercado (com linhas), jogador (histórico, H2H,
  janelas, recortes, minutos), destaques, notícias, DvP, linhas (gravar),
  apostas, favoritos.
- [x] 7b. Front React (Vite + TypeScript, TanStack Table, gráficos
  interativos), servido pela própria API; Streamlit segue até cobrir tudo.
- [x] 7c. Início e Jogador primeiro.
- [x] 7d. **Props integrado** (Coni): Props, Linhas, Matchups, DvP, Jogador
  e Potenciais como abas de uma só área, com o mesmo jogo/mercado/filtro.
- [x] 7e. **Ao Vivo**: jogos em andamento com placar e, por jogador, o
  parcial de pontos/rebotes/assistências/3 pts contra a média e a linha
  (ritmo atual → projeção do final); destaca quem está a caminho de bater.
  Fonte: placar ao vivo do CDN da NBA (`nba_api.live`), validado em 2026-11-14
  com jogos em andamento; responde também de servidor na nuvem (CDN).
- [x] 7f. **Favoritos**: jogadores, times e jogos (tabela `favorites`),
  filtro "só favoritos" e destaque no Início.
- [x] 7g. Docker com API + front num contêiner; `deploy/vps.sh` igual.
- [x] 7h. **Apostas** (registro, conferência automática, acerto × chance,
  lucro em u e R$, ROI, curva, desempenho por grupo; "Registrar aposta" na
  página do jogador), **Comparar** (jogador × jogador, time × time com DvP por
  posição, tendências) e **Notícias** (mudanças no injury report, quem pode
  voltar com "com X minutos"); botão "Atualizar dados" no topo; no celular,
  barra inferior com Início, Props, Ao Vivo, Apostas e Mais.
- [x] 7i. **Ranking** (temporada, últimos N, diferença, por 36 min, playoffs,
  arremesso, CSV) e **Jogos** (box score completo) no site novo.
- [x] 7j. *(2026-12-03: em `legado/streamlit`, tag `legado-streamlit`)* Aposentar o Streamlit (tirar do Docker e do README) depois de uma
  semana usando só o site novo.

**Fase 8 — acesso e operação** (0010)
- [x] 8a. Usuários com login e senha, senha provisória e troca obrigatória,
  sessões, papéis admin/usuário, acesso até uma data, registro de acessos e
  bloqueio por tentativas. Painel **Administração** (Usuários, Acessos,
  Sistema). `nbastats usuario criar|listar|senha|ativar|desativar`.
- [x] 8b. Cron, backup diário e alerta de carga (3.4, 3.5, 3.6).
- [x] 8c. CI no GitHub Actions: pytest e build do front em cada PR (6.5).
- [x] 8d. **Favoritos por usuário**: no primeiro acesso cada um recebe uma
  cópia da lista compartilhada; os alertas olham os favoritos de todos.
- [x] 8e. (a VPS tem 2 admins em 2026-12-03) Criar o primeiro admin no site da VPS quando subir de novo
  (Administração → criar; a senha única deixa de valer).

**Fase 9 — diferenciais** (pesquisa em 0010; ordem sugerida)
- [x] 9a. **Calibração pública**: curva "o site disse X%, bateu Y%" com os
  jogos disputados (backtest) e com as apostas registradas.
- [x] 9b. **Efeito cascata da lesão**: quando o injury report muda, recalcular
  e mostrar quem ganha minutos/uso e a nova projeção contra a linha.
- [x] 9c. **Alertas** (Telegram; bot @GarrafaoNBA_bot, envio pelo site, 12i) para favoritos: mudança de status,
  linha com valor, jogador a caminho de bater no Ao Vivo.
- [x] 9d. **Resumo do dia** às 17h (Telegram/e-mail): jogos, desfalques e as
  melhores oportunidades.
- [x] 9e. **Médias sem garbage time** (jogos decididos por 20+ no 4º quarto)
  como opção nas janelas e na projeção de minutos.
- [x] 9f. **Diário de apostas**: motivo/etiqueta por aposta, notas, e quais
  motivos dão lucro; CLV quando houver odds (4d).
- [x] 9g. **Jogo responsável**: limite de unidades por dia/semana e aviso de
  sequência de perdas (configurável por usuário).
- [x] 9h. **Filtros salvos** na página Props (ex.: "PRA, chance ≥ 60%, só
  favoritos").
- [x] 9i. **PWA**: instalar no celular, ícone, funcionar com conexão ruim.
- [x] 9j. **Comparar linhas entre casas** (12b).
- [x] 9k. Alertas ao vivo dos favoritos: "a caminho de bater" (chance ≥ 70%
  no ritmo atual) e "bateu"; cron a cada 15 min até 2h (Telegram desligado).
- [~] 9l. **Testado e descartado** (0012): os titulares perdem ~12% dos
  minutos em lavadas, mas aplicar isso pelo risco do jogo mudou o erro médio
  em menos de 0,1% em 2025 e 2026. Rever se a margem projetada melhorar.
- [x] 9m. Otimismo na faixa 70–80%: era amostra pequena (13 palpites de pontos)
  somada a um excesso real de confiança nos mercados de pontuação. Corrigido
  com **encolhimento** por mercado ajustado fora da amostra (0012); faixas
  com menos de 30 palpites ficam marcadas. Reavaliar antes do selo (5i).

**Fase 10 — calibração, configurações e identidade** (ver `docs/decisoes/0012-calibracao-configuracoes-identidade.md`)
- [x] 10a. Encolhimento da chance por mercado (9m).
- [x] 10b. Parâmetros editáveis em Administração → Configurações (5.5).
- [x] 10c. Identidade "Garrafão": nome, logo, cor de destaque, tema escuro/claro/sistema.
- [ ] 10d. Gráficos novos (ideias em 0012): leque de distribuição na página
  do jogador, minutos × produção, calibração por mercado, curva de lucro
  com a banca. Escolher com o colega.

**Fase 11 — página inicial e organização** (ver `docs/decisoes/0013-pagina-inicial-e-organizacao.md`)
- [x] 11a. Página inicial com a liga: última rodada, destaques (Game Score),
  classificação, líderes, manchetes (ESPN) e transações (NBA, em português).
- [x] 11b. Início carrega a liga na hora e o "Hoje" à parte; páginas sob demanda.
- [x] 11c. "Notícias" → **Lesões**; Calibração → **Conferência das
  estatísticas** (fora do menu principal).
- [x] 11d. Login com quadra ao fundo e bola animada.
- [x] 11e. CI sem o aviso de Node 20 (actions v7, Node 24).
- [ ] 11f. Avaliar com o colega onde mais cabem gráficos e estatísticas (10d).
- [ ] 11g. Manchetes em português, se aparecer uma fonte boa.

## 4. Métricas e análises — [P1] [?]

Dependem do item 2.3. Candidatas:

- [x] **4.1 Médias por 36 minutos** (Ranking).
- [x] **4.2 Porcentagens de arremesso** (FG%, 3P%, FT%, TS%) no Ranking e no
  box score.
- [x] **4.3 Comparar dois jogadores** lado a lado (página Comparar).
- [x] **4.4 Desempenho contra um adversário** (H2H na página do jogador).
- [x] **4.5 Casa e fora** (recortes na página do jogador).
- [x] **4.6 Filtro de playoffs**: Ranking e janela "PO" do jogador. A
  projeção segue só com a temporada regular (playoffs entram quando houver).
- [ ] **4.7 Métricas avançadas** (usage, PER, on/off). Exigem outros
  endpoints; só se o colega pedir.

## 5. Site — [P1]

- [x] **5.1 Busca de jogo por time e data**: chips dos jogos do dia na
  página Props (o box score ainda usa siglas).
- [x] **5.2 Nomes de colunas legíveis** (site novo).
- [x] **5.3 Exportar tabela em CSV**: Ranking, Props e Apostas.
- [x] **5.6 Filtro de playoffs** nas janelas do jogador ("PO").
- [x] **5.4 Mostrar a data da última atualização** (do `sync_log`).
- [x] **5.5 Editar os critérios pelo site**: Administração → Configurações
  (potencial, matchup, projeção, BetânIAG, apostas, alertas e identidade).

## 6. Colocar no ar — [P1]

Pré-requisito: item 2.4 decidido (no servidor, só BALLDONTLIE funciona).

- [x] **6.1 Dockerfile** (fase 7); o job diário na VPS ainda não (lá o
  stats.nba.com bloqueia o IP).
- [x] **6.2 Onde hospedar** (VPS do NetSentinel; README): uma VM pequena (o SQLite fica no disco) ou
  container com volume. Decidir e registrar em `docs/decisoes/`.
- [x] **6.3 Acesso privado de verdade**: login por usuário com painel de
  administração (8a). Opcional depois: Cloudflare Access na frente.
- [x] **6.4 HTTPS e domínio** (nba.elciocastro.com) (pode usar o domínio do site pessoal).
- [x] **6.5 CI no GitHub Actions** rodando `pytest` e o build do front a cada PR.
- [x] **6.6 Logs e monitoramento** (12c): a saúde da carga já aparece (8b); falta
  monitorar o site no ar (uptime) quando for para a VPS.

## 7. Qualidade técnica — [P2]

- [x] **7.1 Migrations do schema**: `db.migrate` adiciona colunas novas em
  bancos antigos (lista `COLUMNS`); renomear/apagar coluna ainda é manual.
- [x] **7.2 Lint** (ruff) no CI.
- [x] **7.3 Teste de contrato das fontes**: `NBASTATS_CONTRATO=1 pytest -m
  contrato` (fora do CI) chama stats.nba.com, o CDN e o injury report.
- [ ] **7.4 Postgres** se houver escrita concorrente ou hospedagem sem disco
  persistente.

## Ideias para depois (fora do MVP)

- Dados ao vivo durante os jogos
- Histórico de várias temporadas e comparação entre épocas
- Modelo de previsão (ML) para "potencial"
- Acesso público
