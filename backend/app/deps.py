"""Dependências reutilizáveis das rotas."""
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.security import decode_access_token

ACCOUNT_DISABLED = "Esta conta foi desativada pela moderação."

# Diz ao FastAPI (e ao botão "Authorize" do /docs) onde fazer login
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Use em qualquer rota que exija login: current_user: User = Depends(get_current_user)."""
    decoded = decode_access_token(token)
    user = db.get(User, decoded[0]) if decoded is not None else None
    if user is None or (user.password_changed_at and decoded[1] < user.password_changed_at):
        # o segundo caso: token emitido antes da última troca de senha
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sessão inválida ou expirada. Entre novamente.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        # 401 (e não 403) para o site descartar o token e voltar a mostrar "Entrar"
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=ACCOUNT_DISABLED,
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def get_current_admin(current_user: User = Depends(get_current_user)) -> User:
    """Para rotas que só admins usam (cadastro de endgames)."""
    if not current_user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Só administradores podem fazer isso.")
    return current_user
