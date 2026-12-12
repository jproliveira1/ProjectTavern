import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL não definida. Crie o arquivo backend/.env (veja .env.example).")


def normalize_url(url: str) -> str:
    """O Neon e o Render entregam o endereço como "postgresql://..." (ou "postgres://..."); o
    SQLAlchemy precisa saber qual driver usar, no nosso caso o psycopg 3."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


DATABASE_URL = normalize_url(DATABASE_URL)

# pool_pre_ping: o Neon desliga o banco depois de alguns minutos parado. Sem isto, a primeira
# requisição depois da pausa usaria uma conexão já fechada e daria erro 500.
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False)


class Base(DeclarativeBase):
    pass


def get_db():
    """Abre uma sessão por requisição e garante que ela seja fechada."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
