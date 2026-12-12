"""Hash de senhas e tokens JWT."""
import os
from datetime import datetime, timedelta, timezone

import jwt
from dotenv import load_dotenv
from pwdlib import PasswordHash

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY or len(SECRET_KEY) < 32:
    raise RuntimeError(
        "SECRET_KEY ausente ou curta demais no backend/.env. Gere uma com: "
        'python -c "import secrets; print(secrets.token_hex(32))"'
    )

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))

# Argon2id: algoritmo lento de propósito, feito para guardar senhas
_password_hash = PasswordHash.recommended()

# Hash falso usado no login quando o usuário não existe (veja routes/auth.py)
DUMMY_HASH = _password_hash.hash("senha-falsa-para-igualar-o-tempo")


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return _password_hash.verify(password, hashed)


def create_access_token(user_id: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),  # "subject": a quem o token pertence
        "iat": now,
        "exp": now + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> tuple[int, datetime] | None:
    """Devolve (id do usuário, hora em que o token foi emitido), ou None se o token for
    inválido, adulterado ou expirado."""
    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM],  # lista fixa: nunca aceite o algoritmo que o token pedir
            options={"require": ["exp", "sub", "iat"]},
        )
        return int(payload["sub"]), datetime.fromtimestamp(int(payload["iat"]), timezone.utc)
    except (jwt.PyJWTError, ValueError, TypeError):
        return None


def now_whole_seconds() -> datetime:
    """Agora, sem frações de segundo. O "iat" do token só guarda segundos inteiros: com esta
    hora em password_changed_at, o token novo emitido no mesmo instante continua valendo."""
    return datetime.now(timezone.utc).replace(microsecond=0)
