import os
from datetime import date

from .balldontlie import BallDontLie
from .base import DataSource, InjurySource, NewsSource, OddsSource
from .injury_report import NbaInjuryReport
from .nba_api_source import NbaApiSource, season_of
from .noticias import NbaNewsFeed
from .propline import PropLine

FONTES = ("nba_api", "balldontlie")


def build_source(name: str, settings) -> DataSource:
    """Cria a fonte de dados pelo nome (NBASTATS_FONTE ou --fonte)."""
    if name == "nba_api":
        return NbaApiSource()
    if name == "balldontlie":
        return BallDontLie(settings.api_key, rpm=settings.rpm)
    raise ValueError(f"Fonte desconhecida: {name}. Use uma de {FONTES}")


def build_odds_source(cfg: dict) -> OddsSource | None:
    """PropLine, se ligada em config/odds.yaml e com PROPLINE_API_KEY no ambiente."""
    key = os.getenv("PROPLINE_API_KEY", "").strip()
    if not key or not cfg.get("habilitado"):
        return None
    return PropLine(key, list(cfg.get("casas") or []), cfg.get("margem_min", 0.0), cfg.get("margem_max", 0.2))


def build_injury_source(day: date | None = None) -> InjurySource:
    """Injury report oficial da temporada do dia (padrão: hoje)."""
    return NbaInjuryReport(season_of((day or date.today()).isoformat()))


def build_news_source() -> NewsSource:
    """Manchetes (ESPN) e transações (NBA)."""
    return NbaNewsFeed()


__all__ = [
    "DataSource", "InjurySource", "NewsSource", "OddsSource", "NbaNewsFeed", "PropLine", "build_news_source",
    "BallDontLie", "NbaApiSource", "NbaInjuryReport",
    "FONTES", "build_source", "build_injury_source", "build_odds_source",
]
