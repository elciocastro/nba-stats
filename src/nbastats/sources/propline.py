"""Odds de props da PropLine (https://prop-line.com), plano grátis: 1.000
consultas por dia. Uma chamada traz todos os jogos."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

URL = "https://api.prop-line.com/v1/sports/basketball_nba/odds"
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

    def _http(self) -> list[dict[str, Any]]:
        import requests

        r = requests.get(URL, params={"markets": ",".join(MERCADOS), "bookmakers": ",".join(self.casas)},
                         headers={"X-API-Key": self.key}, timeout=40)
        r.raise_for_status()
        return r.json()

    def odds(self, *, now: datetime | None = None) -> list[dict[str, Any]]:
        now = now or datetime.now(timezone.utc)
        out: dict[tuple, dict[str, Any]] = {}
        for ev in self._get():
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
