"""Insere alguns endgames de exemplo para testar a API e o front-end.

Os dados abaixo são fictícios. Edite à vontade.
Uso (dentro de backend/):  python -m scripts.seed_demo
"""
from datetime import date

from sqlalchemy import select

from app.database import SessionLocal
from app.models import Endgame

DEMO = [
    Endgame(mode="Memory of Chaos", season="Temporada de exemplo A",
            starts_at=date(2026, 1, 1), ends_at=date(2026, 1, 15)),
    Endgame(mode="Pure Fiction", season="Temporada de exemplo B",
            starts_at=date(2026, 1, 15), ends_at=date(2026, 1, 29)),
    Endgame(mode="Apocalyptic Shadow", season="Temporada de exemplo C",
            starts_at=date(2026, 1, 29), ends_at=date(2026, 2, 12)),
]

with SessionLocal() as db:
    if db.scalars(select(Endgame)).first():
        print("Já existem endgames. Nada foi inserido.")
    else:
        db.add_all(DEMO)
        db.commit()
        print(f"{len(DEMO)} endgames de exemplo inseridos.")
