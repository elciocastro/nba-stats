"""Odds de props da PropLine (https://prop-line.com), plano grátis: 1.000
consultas por dia. Uma chamada traz todos os jogos."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

URL = "https://api.prop-line.com/v1/sports/basketball_nba/odds"
JOGO = ("totals", "spreads", "h2h")  # total, handicap e vencedor do jogo: vêm na mesma chamada
MERCADOS = {
    "player_points": "pts", "player_rebounds": "reb", "player_assists": "ast", "player_threes": "fg3m",
    "player_points_rebounds_assists": "pra", "player_points_rebounds": "pr", "player_points_assists": "pa",
    "player_rebounds_assists": "ra", "player_steals": "stl", "player_blocks": "blk", "player_turnovers": "turnover",
}


def decimal(american: float) -> float:
    """Odd americana (-110, +120) em decimal."""
    return round(1 + (american / 100 if american > 0 else 100 / -american), 3)


class PropLine:
    def __init__(self, key: str, casas: list[str], margem_min: float = 0.0, margem_max: float = 0.2, get=None):
        self.key, self.casas = key, casas
        self.margem = (margem_min, margem_max)
        self._get = get or self._http
        self._eventos: list[dict[str, Any]] | None = None

    def _http(self) -> list[dict[str, Any]]:
        import requests

        r = requests.get(URL, params={"markets": ",".join([*MERCADOS, *JOGO]), "bookmakers": ",".join(self.casas)},
                         headers={"X-API-Key": self.key}, timeout=40)
        r.raise_for_status()
        return r.json()

    def _events(self) -> list[dict[str, Any]]:
        """Uma chamada por busca: ``odds`` e ``games`` leem a mesma resposta."""
        if self._eventos is None:
            self._eventos = self._get()
        return self._eventos

    def games(self, *, now: datetime | None = None) -> list[dict[str, Any]]:
        """Linhas do jogo por casa, antes do início: total (o maior dos totais
        principais; os outros são de cada time), handicap e odd do mandante e
        vencedor (moneyline). {date, home_team_id, visitor_team_id, book, total,
        total_over, total_under, spread_home, spread_home_odd, spread_away_odd,
        ml_home, ml_away, starts_at}."""
        now = now or datetime.now(timezone.utc)
        out = []
        for ev in self._events():
            start = datetime.fromisoformat(ev["commence_time"].replace("Z", "+00:00"))
            hid, aid = str(ev.get("home_team_id") or ""), str(ev.get("away_team_id") or "")
            if ev.get("live") or ev.get("completed") or start <= now or not hid.startswith("nba:") \
                    or not aid.startswith("nba:"):
                continue
            day = start.astimezone(ZoneInfo("America/New_York")).date().isoformat()
            apelido = (ev.get("home_team") or "").split()[-1].lower() if ev.get("home_team") else ""
            for book in ev.get("bookmakers", []):
                if book["key"] not in self.casas:
                    continue
                row: dict[str, Any] = {"date": day, "home_team_id": int(hid[4:]), "visitor_team_id": int(aid[4:]),
                                       "book": book["key"], "starts_at": start.isoformat(timespec="seconds")}
                totais = []
                for m in book.get("markets", []):
                    if m.get("line_type") != "main" or m.get("period") or m.get("suspended_at"):
                        continue
                    oc = m.get("outcomes") or []
                    if m["key"] == "totals":
                        par = {o.get("name"): o for o in oc}
                        if "Over" in par and "Under" in par and par["Over"].get("point") is not None:
                            totais.append((float(par["Over"]["point"]), decimal(par["Over"]["price"]),
                                           decimal(par["Under"]["price"])))
                    elif m["key"] in ("spreads", "h2h") and len(oc) == 2:
                        casa = next((o for o in oc if apelido and apelido in (o.get("name") or "").lower()), oc[0])
                        fora = oc[1] if casa is oc[0] else oc[0]
                        if m["key"] == "spreads" and casa.get("point") is not None:
                            row.update(spread_home=float(casa["point"]), spread_home_odd=decimal(casa["price"]),
                                       spread_away_odd=decimal(fora["price"]))
                        elif m["key"] == "h2h":
                            row.update(ml_home=decimal(casa["price"]), ml_away=decimal(fora["price"]))
                if totais:
                    t = max(totais)
                    row.update(total=t[0], total_over=t[1], total_under=t[2])
                if "total" in row or "spread_home" in row:
                    out.append({k: row.get(k) for k in ("date", "home_team_id", "visitor_team_id", "book", "total",
                                                        "total_over", "total_under", "spread_home", "spread_home_odd",
                                                        "spread_away_odd", "ml_home", "ml_away", "starts_at")})
        return out

    def odds(self, *, now: datetime | None = None) -> list[dict[str, Any]]:
        now = now or datetime.now(timezone.utc)
        out: dict[tuple, dict[str, Any]] = {}
        for ev in self._events():
            start = datetime.fromisoformat(ev["commence_time"].replace("Z", "+00:00"))
            if ev.get("live") or ev.get("completed") or start <= now:
                continue  # depois do início fica a última odd de antes do jogo
            day = start.astimezone(ZoneInfo("America/New_York")).date().isoformat()
            for book in ev.get("bookmakers", []):
                pares: dict[tuple, dict[str, float]] = {}
                for m in book.get("markets", []):
                    stat = MERCADOS.get(m["key"])
                    if not stat or book["key"] not in self.casas or m.get("line_type") != "main" \
                            or m.get("period") or m.get("suspended_at"):
                        continue
                    for x in m.get("outcomes", []):
                        pid = str(x.get("player_id") or "")
                        if x.get("name") not in ("Over", "Under") or x.get("point") is None or not x.get("price") \
                                or not pid.startswith("nba:"):
                            continue
                        pares.setdefault((int(pid[4:]), stat, float(x["point"])), {})[x["name"]] = decimal(x["price"])
                for (pid, stat, line), par in pares.items():
                    if len(par) < 2:
                        continue
                    o, u = par["Over"], par["Under"]
                    if not self.margem[0] <= 1 / o + 1 / u - 1 <= self.margem[1]:
                        continue
                    k = (day, pid, stat, book["key"])
                    # mais de uma linha principal: fica a mais equilibrada
                    if k in out and abs(out[k]["odd_over"] - out[k]["odd_under"]) <= abs(o - u):
                        continue
                    out[k] = {"date": day, "player_id": pid, "market": stat, "book": book["key"], "line": line,
                              "odd_over": o, "odd_under": u, "starts_at": start.isoformat(timespec="seconds")}
        return list(out.values())
