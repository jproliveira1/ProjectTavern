"""Adiciona a coluna icon a characters, light_cones e relic_sets em um banco PostgreSQL já existente.

Depois, rode  python -m scripts.seed  para preencher os caminhos dos ícones.

Pode ser rodado mais de uma vez. Uso (dentro de backend/):
    python -m scripts.migrate_002_icons

Bancos novos (criados com scripts.create_tables) já nascem com a coluna.
"""
from sqlalchemy import text

from app.database import engine

if engine.dialect.name != "postgresql":
    raise SystemExit("Este script é para PostgreSQL. Em bancos novos, use scripts.create_tables.")

with engine.begin() as conn:  # tudo ou nada
    for table in ("characters", "light_cones", "relic_sets"):
        conn.execute(text(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS icon VARCHAR(200)"))

print("Colunas icon adicionadas. Agora rode: python -m scripts.seed")
