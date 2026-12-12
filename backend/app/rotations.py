"""Gera as rotações de um modo de endgame: uma nova a cada 6 semanas.

Usado pelo script scripts/seed_rotations.py e pela rota POST /endgames/rotations (admin).
"""
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.endgame_modes import ROTATION_DAYS
from app.models import Endgame

MAX_ROTATIONS_PER_CALL = 60  # trava contra um "até" digitado errado (ex.: ano 2207)


@dataclass
class RotationResult:
    created: list[Endgame]
    skipped: list[date]  # datas que já tinham endgame deste modo


def rotation_dates(first_start: date, until: date, period_days: int = ROTATION_DAYS) -> list[tuple[date, date]]:
    """(início, fim) de cada rotação que começa entre first_start e until, inclusive.

    Cada rotação termina no dia anterior ao início da seguinte.
    """
    dates = []
    start = first_start
    while start <= until:
        dates.append((start, start + timedelta(days=period_days - 1)))
        start += timedelta(days=period_days)
    return dates


def season_name(first_start: date, number: int) -> str:
    return f"{first_start.year} · Rotação {number}"


def create_rotations(
    db: Session,
    mode: str,
    first_start: date,
    until: date,
    period_days: int = ROTATION_DAYS,
) -> RotationResult:
    """Cria os endgames que faltam. Não faz commit: quem chama decide."""
    dates = rotation_dates(first_start, until, period_days)
    if len(dates) > MAX_ROTATIONS_PER_CALL:
        raise ValueError(f"Isso criaria {len(dates)} rotações; o máximo por vez é {MAX_ROTATIONS_PER_CALL}.")

    existing = set(
        db.scalars(
            select(Endgame.starts_at).where(Endgame.mode == mode, Endgame.starts_at.in_([s for s, _ in dates]))
        )
    )
    result = RotationResult(created=[], skipped=[])
    for number, (starts_at, ends_at) in enumerate(dates, start=1):
        if starts_at in existing:
            result.skipped.append(starts_at)
            continue
        endgame = Endgame(
            mode=mode,
            season=season_name(first_start, number),
            starts_at=starts_at,
            ends_at=ends_at,
        )
        db.add(endgame)
        result.created.append(endgame)
    return result
