"""Dá (ou tira) a permissão de admin a um usuário. Admins cadastram e editam endgames.

Uso (dentro de backend/):
    python -m scripts.make_admin NOME_DE_USUARIO
    python -m scripts.make_admin NOME_DE_USUARIO --remover
"""
import sys

from sqlalchemy import func, select

from app.database import SessionLocal
from app.models import User

args = [a for a in sys.argv[1:] if not a.startswith("--")]
remove = "--remover" in sys.argv
if len(args) != 1:
    raise SystemExit(__doc__)

with SessionLocal() as db:
    user = db.scalar(select(User).where(func.lower(User.username) == args[0].lower()))
    if user is None:
        raise SystemExit(f"Usuário {args[0]!r} não encontrado.")
    user.is_admin = not remove
    db.commit()
    print(f"{user.username} {'não é mais' if remove else 'agora é'} admin.")
