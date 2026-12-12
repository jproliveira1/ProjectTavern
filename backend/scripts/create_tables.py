"""Cria todas as tabelas definidas em models.py.

Uso (dentro de backend/):  python -m scripts.create_tables
"""
from app import models  # noqa: F401  (importar registra as tabelas no Base)
from app.database import Base, engine

Base.metadata.create_all(engine)
print("Tabelas criadas:", ", ".join(Base.metadata.tables))
