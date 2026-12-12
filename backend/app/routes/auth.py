from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import ACCOUNT_DISABLED, get_current_user
from app.models import Clear, User
from app.rate_limit import rate_limit
from app.security import DUMMY_HASH, create_access_token, hash_password, now_whole_seconds, verify_password

router = APIRouter(prefix="/auth", tags=["Autenticação"])

ACCOUNT_NOT_CREATED = "Não foi possível criar a conta com estes dados. Se você já tem uma conta, entre por ela."


class UserCreate(BaseModel):
    username: str = Field(pattern=r"^[A-Za-z0-9_]{3,30}$")
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    is_admin: bool
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


# Estas rotas são `def` (e não `async def`) de propósito: o hash de senha usa bastante CPU
# e o FastAPI roda funções `def` em threads, sem travar o servidor para os outros usuários.


# 5 contas por hora por IP: barra a criação de contas em massa
@router.post(
    "/register",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("register", (5, 3600)))],
)
def register(data: UserCreate, db: Session = Depends(get_db)):
    email = data.email.lower()

    # O nome de usuário é público (aparece nos clears), então dizer que já existe não revela nada.
    if db.scalar(select(User.id).where(func.lower(User.username) == data.username.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "Este nome de usuário já está em uso.")
    # Já o e-mail é privado, então a mensagem não confirma "este e-mail tem conta".
    # Atenção: quem testar com um nome de usuário novo ainda consegue deduzir que o problema
    # é o e-mail. O que torna essa sondagem inviável é o limite de 5 cadastros por hora por IP.
    # A solução completa é confirmar o e-mail: responder sempre "enviamos um e-mail para você".
    if db.scalar(select(User.id).where(func.lower(User.email) == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, ACCOUNT_NOT_CREATED)

    user = User(username=data.username, email=email, password_hash=hash_password(data.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        # duas pessoas registrando o mesmo nome no mesmo instante: o banco barra a segunda
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, ACCOUNT_NOT_CREATED)
    db.refresh(user)
    return user


# 10 tentativas por minuto e 50 por hora, por IP: barra quem tenta adivinhar senhas e
# protege a CPU, já que cada tentativa calcula um hash Argon2 (lento de propósito)
@router.post("/login", response_model=Token, dependencies=[Depends(rate_limit("login", (10, 60), (50, 3600)))])
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    # o campo "username" do formulário padrão OAuth2 aceita nome de usuário ou e-mail
    identifier = form.username.lower()
    user = db.scalar(
        select(User).where(
            or_(func.lower(User.username) == identifier, func.lower(User.email) == identifier)
        )
    )

    # Mesmo sem usuário, calculamos um hash: o tempo de resposta fica igual e
    # ninguém descobre quais nomes existem medindo a demora do login.
    password_ok = verify_password(form.password, user.password_hash if user else DUMMY_HASH)

    if user is None or not password_ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuário ou senha incorretos.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    # Só avisa da desativação depois da senha certa: assim o aviso não revela nada a estranhos
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, ACCOUNT_DISABLED)
    return Token(access_token=create_access_token(user.id))


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return current_user


# ---------- a própria conta ----------

# Estas rotas conferem a senha: o limite impede que alguém com um token roubado
# tente adivinhá-la para trocar a senha ou apagar a conta.
_account_limit = rate_limit("account", (5, 900))


def _check_password(user: User, password: str):
    if not verify_password(password, user.password_hash):
        # 403, e não 401: a sessão continua válida, só a senha digitada está errada
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Senha atual incorreta.")


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


@router.post("/password", response_model=Token, dependencies=[Depends(_account_limit)])
def change_password(
    data: PasswordChange, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    """Troca a senha e encerra as sessões em outros aparelhos. Devolve um token novo para este."""
    _check_password(current_user, data.current_password)
    if data.new_password == data.current_password:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "A nova senha precisa ser diferente da atual.")
    current_user.password_hash = hash_password(data.new_password)
    current_user.password_changed_at = now_whole_seconds()  # tokens anteriores deixam de valer
    db.commit()
    return Token(access_token=create_access_token(current_user.id))


class AccountDelete(BaseModel):
    password: str = Field(max_length=128)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(_account_limit)])
def delete_account(
    data: AccountDelete, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    """Apaga a conta e todos os clears dela, para sempre (direito de exclusão da LGPD)."""
    _check_password(current_user, data.password)
    for clear in db.scalars(select(Clear).where(Clear.user_id == current_user.id)):
        db.delete(clear)  # pelo ORM, para apagar junto equipes, relíquias e pontuações
    db.delete(current_user)
    db.commit()  # um único commit: ou some tudo, ou nada
    return Response(status_code=status.HTTP_204_NO_CONTENT)
