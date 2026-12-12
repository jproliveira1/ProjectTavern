"""Atualiza um banco PostgreSQL já existente para suportar o Starward Mode.

- adiciona a coluna clears.starward
- permite side = 3 em clear_characters (terceira equipe)

Pode ser rodado mais de uma vez. Uso (dentro de backend/):
    python -m scripts.migrate_001_starward

Bancos novos (criados com scripts.create_tables) já nascem atualizados.
"""
from sqlalchemy import text

from app.database import engine

if engine.dialect.name != "postgresql":
    raise SystemExit("Este script é para PostgreSQL. Em bancos novos, use scripts.create_tables.")

with engine.begin() as conn:  # begin(): tudo ou nada; se algo falhar, nada é alterado
    conn.execute(text("ALTER TABLE clears ADD COLUMN IF NOT EXISTS starward BOOLEAN NOT NULL DEFAULT FALSE"))

    # O nome da restrição antiga depende de como a tabela foi criada, então ela é procurada pelo conteúdo
    old = conn.execute(
        text(
            """
            SELECT conname FROM pg_constraint
            WHERE conrelid = 'clear_characters'::regclass
              AND contype = 'c'
              AND pg_get_constraintdef(oid) LIKE :pattern
            """
        ),
        {"pattern": "%side%"},
    ).scalars().all()
    for name in old:
        conn.execute(text(f'ALTER TABLE clear_characters DROP CONSTRAINT "{name}"'))

    conn.execute(
        text(
            "ALTER TABLE clear_characters "
            "ADD CONSTRAINT ck_clear_characters_side CHECK (side IN (1, 2, 3))"
        )
    )

print("Banco atualizado para o Starward Mode.")
