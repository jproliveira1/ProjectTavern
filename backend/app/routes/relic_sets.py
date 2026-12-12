from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import RelicSet
from app.validation import PathId

router = APIRouter(prefix="/relic-sets", tags=["Relíquias"])


class RelicSetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    kind: Literal["relic", "ornament"]
    icon: str | None


@router.get("", response_model=list[RelicSetOut])
def list_relic_sets(
    kind: Literal["relic", "ornament"] | None = Query(
        None, description="relic = relíquia (2/4 peças); ornament = ornamento planar"
    ),
    q: str | None = Query(None, min_length=1, description="Busca por parte do nome"),
    db: Session = Depends(get_db),
):
    query = select(RelicSet)
    if kind:
        query = query.where(RelicSet.kind == kind)
    if q:
        query = query.where(RelicSet.name.icontains(q, autoescape=True))
    return db.scalars(query.order_by(RelicSet.name)).all()


@router.get("/{relic_set_id}", response_model=RelicSetOut)
def get_relic_set(relic_set_id: PathId, db: Session = Depends(get_db)):
    relic_set = db.get(RelicSet, relic_set_id)
    if relic_set is None:
        raise HTTPException(status_code=404, detail="Conjunto não encontrado.")
    return relic_set
