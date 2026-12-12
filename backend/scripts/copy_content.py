"""Copia o conteúdo do site (personagens, cones, relíquias, endgames e inimigos) do seu banco
local para outro banco, como o do Neon. Contas e clears NÃO são copiados: o site publicado
começa sem usuários.

Uso (dentro de backend/, com o venv ativo):
    python -m scripts.copy_content "postgresql://usuario:senha@host/banco?sslmode=require"

- Cria as tabelas no destino se ainda não existirem.
- Recusa copiar se o destino já tiver conteúdo, para não duplicar nada.
- Tudo numa transação: se der erro no meio, o destino fica como estava.
"""
import sys

from sqlalchemy import create_engine, func, select, text

from app import models  # noqa: F401  (registra as tabelas no Base)
from app.database import Base, engine as source_engine, normalize_url

CONTENT_TABLES = [
    "characters", "light_cones", "relic_sets",
    "endgames", "enemies", "endgame_nodes", "endgame_node_enemies",
]

if len(sys.argv) != 2:
    raise SystemExit(__doc__)
target_url = normalize_url(sys.argv[1])
target_engine = create_engine(target_url)
if target_engine.url.render_as_string(hide_password=False) == source_engine.url.render_as_string(hide_password=False):
    raise SystemExit("O destino é o mesmo banco do .env. Passe o endereço do banco do Neon.")

print(f"Origem:  {source_engine.url.host}/{source_engine.url.database}")
print(f"Destino: {target_engine.url.host}/{target_engine.url.database}")

Base.metadata.create_all(target_engine)  # todas as tabelas, inclusive users e clears (vazias)
# na ordem certa das chaves estrangeiras: endgames antes dos nodes, e assim por diante
tables = [t for t in Base.metadata.sorted_tables if t.name in CONTENT_TABLES]

with source_engine.connect() as source, target_engine.begin() as target:
    filled = [t.name for t in tables if target.scalar(select(func.count()).select_from(t))]
    if filled:
        raise SystemExit(f"O destino já tem dados em: {', '.join(filled)}. Nada foi copiado.")

    for table in tables:
        rows = [dict(row._mapping) for row in source.execute(select(table))]
        if rows:
            target.execute(table.insert(), rows)
        print(f"  {table.name}: {len(rows)}")

        # Os ids foram copiados como estão; o contador do PostgreSQL precisa continuar do maior
        # deles, senão o próximo endgame criado pelo Admin tentaria reusar o id 1.
        if "id" in table.c:
            sequence = target.scalar(text("SELECT pg_get_serial_sequence(:t, 'id')"), {"t": table.name})
            if sequence and rows:
                target.execute(text("SELECT setval(:s, (SELECT max(id) FROM " + table.name + "))"), {"s": sequence})

print("Conteúdo copiado.")
