from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Optional, Sequence

HOT_WINDOW_DAYS = 90
HOT_GRAVITY = 1.5
HOT_AGE_OFFSET = 7.0


def hot_window_start(today: Optional[date] = None) -> date:
    day = today or date.today()
    return day - timedelta(days=HOT_WINDOW_DAYS)


def parse_publication_date(
    value: Optional[str],
    *,
    year: Optional[int] = None,
) -> Optional[date]:
    if value:
        text = value.strip()[:10]
        try:
            return date.fromisoformat(text)
        except ValueError:
            pass
    if year:
        try:
            return date(int(year), 6, 30)  # mid-year fallback
        except ValueError:
            return None
    return None


def age_days(pub_date: Optional[date], *, today: Optional[date] = None) -> float:
    day = today or date.today()
    if pub_date is None:
        return float(HOT_WINDOW_DAYS)
    return float(max((day - pub_date).days, 1))


def recent_cites_from_counts_by_year(
    counts_by_year: Optional[Sequence[dict[str, Any]]],
    *,
    cited_by_count: int = 0,
    today: Optional[date] = None,
) -> float:
    """Prefer current-year (+ partial prior-year) citation mass; else lifetime count."""
    day = today or date.today()
    if not counts_by_year:
        return float(cited_by_count)

    by_year: dict[int, int] = {}
    for row in counts_by_year:
        try:
            y = int(row.get("year"))
            c = int(row.get("cited_by_count") or 0)
        except (TypeError, ValueError):
            continue
        by_year[y] = c

    if not by_year:
        return float(cited_by_count)

    current = by_year.get(day.year, 0)
    prior = by_year.get(day.year - 1, 0)
    return float(current + 0.35 * prior)


def compute_hot_score(
    *,
    publication_date: Optional[date],
    cited_by_count: int = 0,
    counts_by_year: Optional[Sequence[dict[str, Any]]] = None,
    today: Optional[date] = None,
) -> float:
    """HN/Reddit-style gravity: attention / (age + offset)^gravity."""
    day = today or date.today()
    recent = recent_cites_from_counts_by_year(
        counts_by_year,
        cited_by_count=cited_by_count,
        today=day,
    )
    age = age_days(publication_date, today=day)
    return (recent + 1.0) / ((age + HOT_AGE_OFFSET) ** HOT_GRAVITY)


def rank_by_hot_score(papers: list[Any]) -> list[Any]:
    """Sort Paper-like objects that already have hot_score set."""
    return sorted(
        papers,
        key=lambda p: (getattr(p, "hot_score", None) or 0.0, getattr(p, "citation_count", 0)),
        reverse=True,
    )
