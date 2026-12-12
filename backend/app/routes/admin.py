"""Moderação: listar usuários e desativar ou reativar contas. Só para admins.

Apagar clears de qualquer pessoa fica em DELETE /clears/{id} (admins podem apagar todos).
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_admin
from app.models import Clear, User
from app.validation import PathId

router = APIRouter(prefix="/admin", tags=["Moderação"], dependencies=[Depends(get_current_admin)])


class UserModOut(BaseModel):
    # sem e-mail de propósito: moderar não exige ver dados pessoais
    id: int
    username: str
    is_admin: bool
    is_active: bool
    created_at: datetime
    clear_count: int


class UserModUpdate(BaseModel):
    is_active: bool


def _with_counts(query):
    clear_count = select(func.count(Clear.id)).where(Clear.user_id == User.id).scalar_subquery()
    return query.add_columns(clear_count.label("clear_count"))


def _out(user: User, clear_count: int) -> UserModOut:
    return UserModOut(
        id=user.id,
        username=user.username,
        is_admin=user.is_admin,
        is_active=user.is_active,
        created_at=user.created_at,
        clear_count=clear_count,
    )


@router.get("/users", response_model=list[UserModOut])
def list_users(
    q: str | None = Query(None, min_length=1, max_length=50, description="Parte do nome de usuário"),
    inactive_only: bool = Query(False, description="true = só contas desativadas"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=100_000),
    db: Session = Depends(get_db),
):
    query = _with_counts(select(User))
    if q:
        query = query.where(User.username.icontains(q, autoescape=True))
    if inactive_only:
        query = query.where(User.is_active.is_(False))
    query = query.order_by(User.created_at.desc(), User.id.desc()).limit(limit).offset(offset)
    return [_out(user, count) for user, count in db.execute(query).all()]


@router.patch("/users/{user_id}", response_model=UserModOut)
def update_user(
    user_id: PathId,
    data: UserModUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin),
):
    """Desativa (is_active=false) ou reativa uma conta. A conta desativada sai na hora de
    todas as sessões, não consegue entrar, e os clears dela somem das listas até ser reativada."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Usuário não encontrado.")
    if not data.is_active:
        if user.id == admin.id:
            raise HTTPException(status.HTTP_409_CONFLICT, "Você não pode desativar a sua própria conta.")
        if user.is_admin:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Contas de admin não podem ser desativadas aqui. Tire o admin antes, no backend: "
                f"python -m scripts.make_admin {user.username} --remover",
            )
    user.is_active = data.is_active
    db.commit()
    row = db.execute(_with_counts(select(User)).where(User.id == user.id)).one()
    return _out(*row)
