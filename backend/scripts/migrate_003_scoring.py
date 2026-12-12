"""Atualiza um banco PostgreSQL já existente para a pontuação por node e as rotações.

- adiciona users.is_admin (quem pode cadastrar endgames)
- adiciona clears.stars (estrelas obtidas, 0 a 3)
- cria a tabela clear_nodes (ciclos ou pontos de cada equipe)
- impede cadastrar a mesma rotação duas vezes (mesmo modo e mesma data de início)

O clears.score que já existia passa a ser o total do clear; valores antigos são mantidos.
Pode ser rodado mais de uma vez. Uso (dentro de backend/):
    python -m scripts.migrate_003_scoring

Bancos novos (criados com scripts.create_tables) já nascem atualizados.
"""
from sqlalchemy import text

from app.database import Base, engine
from app.models import ClearNode

if engine.dialect.name != "postgresql":
    raise SystemExit("Este script é para PostgreSQL. Em bancos novos, use scripts.create_tables.")

with engine.begin() as conn:  # tudo ou nada
    conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS is_admin BOOLEAN NOT NULL DEFAULT FALSE"))

    conn.execute(text("ALTER TABLE clears ADD COLUMN IF NOT EXISTS stars SMALLINT"))
    conn.execute(text("ALTER TABLE clears DROP CONSTRAINT IF EXISTS ck_clears_stars"))
    conn.execute(text("ALTER TABLE clears ADD CONSTRAINT ck_clears_stars CHECK (stars BETWEEN 0 AND 3)"))

    duplicates = conn.execute(
        text("SELECT mode, starts_at FROM endgames GROUP BY mode, starts_at HAVING COUNT(*) > 1")
    ).all()
    if duplicates:
        listed = ", ".join(f"{mode} em {starts}" for mode, starts in duplicates)
        raise SystemExit(f"Há endgames repetidos ({listed}). Apague as cópias e rode de novo. Nada foi alterado.")
    conn.execute(
        text("CREATE UNIQUE INDEX IF NOT EXISTS uq_endgames_mode_starts_at ON endgames (mode, starts_at)")
    )

    Base.metadata.create_all(conn, tables=[ClearNode.__table__])  # só cria se não existir

print("Banco atualizado: pontuação por node, estrelas, admins e rotações.")
