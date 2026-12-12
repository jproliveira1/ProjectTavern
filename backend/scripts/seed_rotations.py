"""Cadastra as rotações de endgame de 2027: cada modo volta a cada 6 semanas.

Pode ser rodado mais de uma vez: rotações já cadastradas são puladas.
Uso (dentro de backend/):  python -m scripts.seed_rotations

Para outras datas, edite FIRST_STARTS e UNTIL abaixo ou use a página admin.html.
"""
from datetime import date

from app.database import SessionLocal
from app.rotations import create_rotations

# Primeira rotação de cada modo em 2027
FIRST_STARTS = {
    "Memory of Chaos": date(2027, 1, 11),
    "Apocalyptic Shadow": date(2027, 1, 25),
    "Pure Fiction": date(2027, 2, 8),
}
UNTIL = date(2027, 12, 31)  # última data em que uma rotação pode começar

with SessionLocal() as db:
    total = 0
    for mode, first_start in FIRST_STARTS.items():
        result = create_rotations(db, mode, first_start, UNTIL)
        total += len(result.created)
        print(f"{mode}: {len(result.created)} criadas, {len(result.skipped)} já existiam.")
    db.commit()
    print(f"Pronto: {total} rotações novas.")
