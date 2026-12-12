"""Atualiza um banco PostgreSQL já existente para a moderação e a troca de senha.

- users.is_active: contas desativadas pela moderação
- users.password_changed_at: tokens emitidos antes desta hora deixam de valer

Pode ser rodado mais de uma vez. Uso (dentro de backend/):
    python -m scripts.migrate_005_accounts
"""
from sqlalchemy import text

from app.database import engine

if engine.dialect.name != "postgresql":
    raise SystemExit("Este script é para PostgreSQL. Em bancos novos, use scripts.create_tables.")

with engine.begin() as conn:
    conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT true"))
    conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS password_changed_at TIMESTAMP WITH TIME ZONE"))

print("Banco atualizado: contas desativadas e troca de senha.")
