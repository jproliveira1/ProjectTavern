"""Atualiza um banco PostgreSQL já existente para guardar os inimigos de cada endgame.

- adiciona endgames.theme (nome da iteração no jogo) e endgames.effects (efeitos e opções de buff)
- cria as tabelas enemies, endgame_nodes e endgame_node_enemies (com HP, velocidade e toughness por estágio)

Pode ser rodado mais de uma vez. Uso (dentro de backend/):
    python -m scripts.migrate_004_enemies
"""
from sqlalchemy import text

from app.database import Base, engine
from app.models import EndgameNode, EndgameNodeEnemy, Enemy

if engine.dialect.name != "postgresql":
    raise SystemExit("Este script é para PostgreSQL. Em bancos novos, use scripts.create_tables.")

with engine.begin() as conn:
    conn.execute(text("ALTER TABLE endgames ADD COLUMN IF NOT EXISTS theme VARCHAR(100)"))
    conn.execute(text("ALTER TABLE endgames ADD COLUMN IF NOT EXISTS effects JSON"))
    conn.execute(text("ALTER TABLE endgames ADD COLUMN IF NOT EXISTS source_group INTEGER"))
    Base.metadata.create_all(
        conn, tables=[Enemy.__table__, EndgameNode.__table__, EndgameNodeEnemy.__table__]
    )
    # tabela criada antes da versão com atributos por estágio
    for column in ("hp", "speed", "toughness"):
        conn.execute(text(f"ALTER TABLE endgame_node_enemies ADD COLUMN IF NOT EXISTS {column} INTEGER"))

print("Banco atualizado: inimigos dos endgames.")
