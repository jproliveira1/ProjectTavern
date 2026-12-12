from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Character
from app.validation import PathId

router = APIRouter(prefix="/characters", tags=["Personagens"])


class CharacterOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    element: str
    path: str
    rarity: int
    icon: str | None


@router.get("", response_model=list[CharacterOut])
def list_characters(
    element: str | None = Query(None, description="Ex.: Fire, Ice, Lightning"),
    path: str | None = Query(None, description="Ex.: Destruction, The Hunt, Harmony"),
    rarity: int | None = Query(None, ge=4, le=5),
    q: str | None = Query(None, min_length=1, description="Busca por parte do nome"),
    db: Session = Depends(get_db),
):
    query = select(Character)
    if element:
        query = query.where(func.lower(Character.element) == element.lower())
    if path:
        query = query.where(func.lower(Character.path) == path.lower())
    if rarity:
        query = query.where(Character.rarity == rarity)
    if q:
        query = query.where(Character.name.icontains(q, autoescape=True))
    return db.scalars(query.order_by(Character.name)).all()


@router.get("/{character_id}", response_model=CharacterOut)
def get_character(character_id: PathId, db: Session = Depends(get_db)):
    character = db.get(Character, character_id)
    if character is None:
        raise HTTPException(status_code=404, detail="Personagem não encontrado.")
    return character
