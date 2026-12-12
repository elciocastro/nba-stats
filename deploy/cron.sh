#!/usr/bin/env bash
# Atualização automática no WSL (ou Linux) via cron.
#
#   deploy/cron.sh instalar   # grava as linhas no crontab do usuário
#   deploy/cron.sh remover    # tira só as linhas do nba-stats
#   deploy/cron.sh mostrar    # o que está instalado
#
# Horários em America/Sao_Paulo (jogos da NBA vão até ~02h):
#   a cada 15 min, 10h-02h: atualizar (estatísticas, agenda, injury report, confere apostas)
#   06:00: sync-daily (fecha os jogos da madrugada)
#   de hora em hora (minuto 20): backup do banco, uma cópia por dia (mantém 14 em
#   data/backup); de hora em hora, para não perder o dia se o PC ligar tarde
#   12:00: saude (escreve ALERTA no log se a carga falhou ou está velha)
#   de hora em hora, 12h-22h: previsoes (foto da chance antes dos jogos)
#   07:00: calibracao (backtest da temporada atual, para a página Calibração)
#   (alertas e resumo do dia pelo Telegram saem do site na VPS: NBASTATS_ALERTAS_MIN)
#   com MONITOR_URL=https://.../api/saude: a cada 5 min confere se o site está no ar
#   e avisa (notificação do Windows e Telegram) depois de duas falhas seguidas.
#   com VPS_BACKUP=1: a carga roda na própria VPS (NBASTATS_CARGA=1 no .env de lá;
#   README "Carga") e o PC só traz a cópia do banco de lá e vigia o site
#   (MONITOR_URL); nenhuma das tarefas acima entra.
#   com VPS_SYNC=1 (VPS_SYNC=1 deploy/cron.sh instalar): 10 min depois de cada
#   atualizar, envia as estatísticas para o site da VPS (deploy/vps.sh dados), e uma
#   vez por dia traz a cópia do banco da VPS (deploy/vps.sh backup)
# flock evita duas cargas ao mesmo tempo. Logs em logs/cron.log.
set -euo pipefail

DIR="$(cd "$(dirname "$0")/.." && pwd)"
TAG="# nba-stats"
BIN="$DIR/.venv/bin/nbastats"
LOCK="/tmp/nba-stats.lock"
LOG="$DIR/logs/cron.log"

linhas() {
  local run="cd $DIR && flock -n $LOCK $BIN"
  # com a carga na VPS (VPS_BACKUP=1), o PC não carrega nada: só vigia o site e
  # traz a cópia do banco de lá
  [ -z "${VPS_BACKUP:-}" ] && cat <<EOF
*/15 0-2,10-23 * * * $run atualizar >> $LOG 2>&1 $TAG
0 6 * * * $run sync-daily >> $LOG 2>&1 $TAG
20 * * * * cd $DIR && $BIN backup --se-faltar >> $LOG 2>&1 $TAG
0 12 * * * cd $DIR && $BIN saude >> $LOG 2>&1 $TAG
5 12-22 * * * $run previsoes >> $LOG 2>&1 $TAG
0 7 * * * $run calibracao >> $LOG 2>&1 $TAG
EOF
  if [ -n "${MONITOR_URL:-}" ]; then
    echo "*/5 * * * * cd $DIR && $BIN monitorar $MONITOR_URL >> $LOG 2>&1 $TAG"
  fi
  if [ -n "${VPS_SYNC:-}" ]; then  # modo antigo: o PC carrega e envia para a VPS
    echo "10,25,40,55 0-2,10-23 * * * cd $DIR && flock -n $LOCK deploy/vps.sh dados >> $LOG 2>&1 $TAG"
  fi
  if [ -n "${VPS_SYNC:-}${VPS_BACKUP:-}" ]; then
    echo "35 * * * * cd $DIR && deploy/vps.sh backup >> $LOG 2>&1 $TAG"
  fi
}

atual() { crontab -l 2>/dev/null | grep -v "$TAG" || true; }

case "${1:-mostrar}" in
  instalar)
    [ -x "$BIN" ] || { echo "Não achei $BIN (crie o .venv e rode pip install -e .)"; exit 1; }
    mkdir -p "$DIR/logs"
    { atual; linhas; } | crontab -
    echo "Instalado:"; crontab -l | grep "$TAG"
    systemctl is-active --quiet cron 2>/dev/null || service cron status >/dev/null 2>&1 \
      || echo "Atenção: o serviço cron não parece ativo (sudo service cron start)."
    ;;
  remover)
    atual | crontab -
    echo "Linhas do nba-stats removidas do crontab."
    ;;
  mostrar)
    crontab -l 2>/dev/null | grep "$TAG" || echo "(nada instalado)"
    ;;
  *)
    echo "uso: $0 instalar|remover|mostrar"; exit 2
    ;;
esac
