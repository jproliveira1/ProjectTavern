from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import LightCone
from app.validation import PathId

router = APIRouter(prefix="/light-cones", tags=["Cones de Luz"])


class LightConeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    path: str
    rarity: int
    icon: str | None


@router.get("", response_model=list[LightConeOut])
def list_light_cones(
    path: str | None = Query(None, description="Ex.: Destruction, The Hunt, Harmony"),
    rarity: int | None = Query(None, ge=3, le=5),
    q: str | None = Query(None, min_length=1, description="Busca por parte do nome"),
    db: Session = Depends(get_db),
):
    query = select(LightCone)
    if path:
        query = query.where(func.lower(LightCone.path) == path.lower())
    if rarity:
        query = query.where(LightCone.rarity == rarity)
    if q:
        query = query.where(LightCone.name.icontains(q, autoescape=True))
    return db.scalars(query.order_by(LightCone.name)).all()


@router.get("/{light_cone_id}", response_model=LightConeOut)
def get_light_cone(light_cone_id: PathId, db: Session = Depends(get_db)):
    light_cone = db.get(LightCone, light_cone_id)
    if light_cone is None:
        raise HTTPException(status_code=404, detail="Cone de luz não encontrado.")
    return light_cone
