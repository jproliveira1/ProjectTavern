from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.deps import get_current_admin
from app.endgame_modes import MODES, ROTATION_DAYS, rules_for
from app.models import Clear, Endgame, EndgameNode, EndgameNodeEnemy, User
from app.rotations import create_rotations
from app.validation import PathId

router = APIRouter(prefix="/endgames", tags=["Endgames"])

ModeName = Literal["Memory of Chaos", "Pure Fiction", "Apocalyptic Shadow"]


# ---------- saída ----------


class ScoringOut(BaseModel):
    unit: str
    label: str
    better: str
    node_min: int
    node_max: int


class ModeOut(BaseModel):
    mode: str
    scoring: ScoringOut


class EffectOut(BaseModel):
    kind: str  # "fixed" = vale sempre; "choice" = opção de buff que o jogador escolhe
    side: int | None  # node a que a opção vale; null = todos
    name: str
    desc: str


class EndgameOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    mode: str
    season: str
    starts_at: date | None
    ends_at: date | None
    rules: str | None
    theme: str | None
    effects: list["EffectOut"] | None = None

    @computed_field
    @property
    def scoring(self) -> ScoringOut | None:
        rules = rules_for(self.mode)
        return ScoringOut(**rules.as_dict()) if rules else None


class EnemyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int  # MonsterID do jogo
    name: str
    rank: str  # Minion, Elite, LittleBoss ou BigBoss
    weaknesses: list[str]
    resistances: dict[str, float]
    icon: str | None


class NodeEnemyOut(EnemyOut):
    # atributos neste estágio
    hp: int | None
    speed: int | None
    toughness: int | None


class NodeOut(BaseModel):
    side: int  # 3 = Starward Mode
    level: int | None
    recommended_elements: list[str]
    waves: list[list[NodeEnemyOut]]  # waves[0] = primeira onda


class EndgameDetailOut(EndgameOut):
    nodes: list[NodeOut]


class RotationsOut(BaseModel):
    created: list[EndgameOut]
    skipped: list[date]


# ---------- entrada (admin) ----------


def _check_dates(starts_at: date | None, ends_at: date | None):
    if starts_at and ends_at and ends_at < starts_at:
        raise ValueError("A data de fim precisa ser igual ou posterior à de início.")


class EndgameIn(BaseModel):
    mode: ModeName
    season: str = Field(min_length=1, max_length=100)
    starts_at: date
    ends_at: date
    rules: str | None = Field(None, max_length=5000)

    @model_validator(mode="after")
    def check(self):
        _check_dates(self.starts_at, self.ends_at)
        return self


class EndgameUpdate(BaseModel):
    season: str | None = Field(None, min_length=1, max_length=100)
    starts_at: date | None = None
    ends_at: date | None = None
    rules: str | None = Field(None, max_length=5000)


class RotationsIn(BaseModel):
    mode: ModeName
    first_start: date
    until: date
    period_days: int = Field(ROTATION_DAYS, ge=7, le=120)

    @model_validator(mode="after")
    def check(self):
        if self.until < self.first_start:
            raise ValueError("A data final precisa ser igual ou posterior à primeira data.")
        return self


# ---------- rotas públicas ----------


@router.get("", response_model=list[EndgameOut])
def list_endgames(db: Session = Depends(get_db)):
    query = select(Endgame).order_by(Endgame.starts_at.desc().nulls_last(), Endgame.id.desc())
    return db.scalars(query).all()


@router.get("/modes", response_model=list[ModeOut])
def list_modes():
    """Modos conhecidos e como cada um pontua."""
    return [ModeOut(mode=name, scoring=ScoringOut(**rules.as_dict())) for name, rules in MODES.items()]


@router.get("/{endgame_id}", response_model=EndgameDetailOut)
def get_endgame(endgame_id: PathId, db: Session = Depends(get_db)):
    """Um endgame com os nodes e as ondas de inimigos (vazio se ainda não foram importados)."""
    endgame = db.scalars(
        select(Endgame)
        .where(Endgame.id == endgame_id)
        .options(selectinload(Endgame.nodes).selectinload(EndgameNode.enemies).selectinload(EndgameNodeEnemy.enemy))
    ).first()
    if endgame is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Endgame não encontrado.")
    nodes = []
    for node in endgame.nodes:
        waves: dict[int, list] = {}
        for slot in node.enemies:  # já vêm em ordem de onda e posição
            waves.setdefault(slot.wave, []).append(
                NodeEnemyOut(**EnemyOut.model_validate(slot.enemy).model_dump(),
                             hp=slot.hp, speed=slot.speed, toughness=slot.toughness)
            )
        nodes.append(NodeOut(side=node.side, level=node.level, recommended_elements=node.recommended_elements,
                             waves=[waves[w] for w in sorted(waves)]))
    return EndgameDetailOut(**EndgameOut.model_validate(endgame).model_dump(exclude={"scoring"}), nodes=nodes)


# ---------- rotas de admin ----------


def _duplicate():
    return HTTPException(status.HTTP_409_CONFLICT, "Já existe um endgame deste modo começando nesta data.")


@router.post("", response_model=EndgameOut, status_code=status.HTTP_201_CREATED)
def create_endgame(data: EndgameIn, db: Session = Depends(get_db), _: User = Depends(get_current_admin)):
    endgame = Endgame(**data.model_dump())
    db.add(endgame)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _duplicate()
    db.refresh(endgame)
    return endgame


@router.post("/rotations", response_model=RotationsOut, status_code=status.HTTP_201_CREATED)
def create_endgame_rotations(
    data: RotationsIn, db: Session = Depends(get_db), _: User = Depends(get_current_admin)
):
    """Cadastra, de uma vez, todas as rotações de um modo entre duas datas (padrão: a cada 6 semanas)."""
    try:
        result = create_rotations(db, data.mode, data.first_start, data.until, data.period_days)
    except ValueError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _duplicate()
    for endgame in result.created:
        db.refresh(endgame)
    return RotationsOut(created=result.created, skipped=result.skipped)


def _get_or_404(db: Session, endgame_id: int) -> Endgame:
    endgame = db.get(Endgame, endgame_id)
    if endgame is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Endgame não encontrado.")
    return endgame


@router.patch("/{endgame_id}", response_model=EndgameOut)
def update_endgame(
    endgame_id: PathId, data: EndgameUpdate, db: Session = Depends(get_db), _: User = Depends(get_current_admin)
):
    # O modo não pode mudar: ele define como os clears já enviados foram pontuados.
    endgame = _get_or_404(db, endgame_id)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("season", "") is None or ("starts_at" in changes and changes["starts_at"] is None):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Nome e data de início não podem ficar vazios.")
    for field, value in changes.items():
        setattr(endgame, field, value)
    try:
        _check_dates(endgame.starts_at, endgame.ends_at)
    except ValueError as error:
        db.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _duplicate()
    db.refresh(endgame)
    return endgame


@router.delete("/{endgame_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_endgame(endgame_id: PathId, db: Session = Depends(get_db), _: User = Depends(get_current_admin)):
    endgame = _get_or_404(db, endgame_id)
    if db.scalar(select(Clear.id).where(Clear.endgame_id == endgame_id).limit(1)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Este endgame já tem clears enviados e não pode ser apagado.")
    db.delete(endgame)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
