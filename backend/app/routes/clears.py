from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.clear_rules import check_against_database
from app.database import get_db
from app.deps import get_current_user
from app.endgame_modes import MAX_STARS, rules_for
from app.models import Clear, ClearCharacter, ClearCharacterRelic, ClearNode, Endgame, User
from app.routes.characters import CharacterOut
from app.routes.light_cones import LightConeOut
from app.routes.relic_sets import RelicSetOut
from app.rate_limit import rate_limit
from app.validation import INT32_MAX, DbId, PathId, QueryId

router = APIRouter(prefix="/clears", tags=["Clears"])

REGULAR_TEAMS = 2
STARWARD_TEAMS = 3
MIN_TEAM_SIZE = 1
MAX_TEAM_SIZE = 4

# Sites aceitos no link do vídeo. Sem esta lista, o botão "Ver vídeo" poderia levar a
# qualquer página (golpe, conteúdo impróprio) com a aparência de uma recomendação do site.
# Subdomínios valem: www.youtube.com, m.youtube.com, clips.twitch.tv...
# Mantenha igual a VIDEO_HOSTS em frontend/js/clears.js.
VIDEO_HOSTS = ("youtube.com", "youtu.be", "bilibili.com", "b23.tv", "twitch.tv")
VIDEO_SITES_TEXT = "YouTube, Bilibili ou Twitch"


def is_video_host(host: str | None) -> bool:
    host = (host or "").lower().rstrip(".")
    return any(host == allowed or host.endswith("." + allowed) for allowed in VIDEO_HOSTS)


# ---------- entrada ----------


class RelicIn(BaseModel):
    relic_set_id: DbId
    pieces: Literal[2, 4]


class MemberIn(BaseModel):
    character_id: DbId
    light_cone_id: DbId | None = None
    eidolon: int = Field(0, ge=0, le=6)
    superimposition: int = Field(1, ge=1, le=5)
    # no máximo 3 linhas: dois conjuntos de relíquia de 2 peças + um ornamento planar
    relics: list[RelicIn] = Field(default_factory=list, max_length=3)

    @model_validator(mode="after")
    def check_member(self):
        if self.light_cone_id is None and self.superimposition != 1:
            raise ValueError("Informe o cone de luz antes de definir a sobreposição.")
        if len({r.relic_set_id for r in self.relics}) != len(self.relics):
            raise ValueError("O mesmo conjunto de relíquias foi listado duas vezes. Use um de 4 peças.")
        return self


class ClearIn(BaseModel):
    endgame_id: DbId
    starward: bool = False
    # Uma pontuação por equipe, na mesma ordem de `teams`: ciclos no Memory of Chaos,
    # pontos em Pure Fiction e Apocalyptic Shadow. Opcional: ou todas as equipes, ou nenhuma.
    node_scores: list[Annotated[int, Field(ge=0, le=INT32_MAX)]] | None = Field(None, max_length=STARWARD_TEAMS)
    stars: int | None = Field(None, ge=0, le=MAX_STARS)
    video_url: AnyHttpUrl | None = None  # só http/https: bloqueia "javascript:" e similares
    # max_length barra listas enormes antes de validar item por item; as regras exatas ficam em check_clear
    teams: list[Annotated[list[MemberIn], Field(max_length=MAX_TEAM_SIZE)]] = Field(max_length=STARWARD_TEAMS)

    @field_validator("video_url", mode="before")
    @classmethod
    def empty_url_is_none(cls, value):
        return None if isinstance(value, str) and not value.strip() else value

    @model_validator(mode="after")
    def check_clear(self):
        if self.video_url is not None:
            if len(str(self.video_url)) > 500:
                raise ValueError("O link do vídeo é longo demais (máximo de 500 caracteres).")
            if not is_video_host(self.video_url.host):
                raise ValueError(f"O link do vídeo precisa ser de um destes sites: {VIDEO_SITES_TEXT}.")

        expected = STARWARD_TEAMS if self.starward else REGULAR_TEAMS
        if len(self.teams) != expected:
            if self.starward:
                raise ValueError(f"O Starward Mode exige {STARWARD_TEAMS} equipes, uma para cada node.")
            raise ValueError(f"Um clear comum tem {REGULAR_TEAMS} equipes. Para enviar {STARWARD_TEAMS}, marque o Starward Mode.")

        if self.node_scores is not None and len(self.node_scores) != len(self.teams):
            raise ValueError("Informe a pontuação de todas as equipes, ou de nenhuma.")

        seen: set[int] = set()
        for number, team in enumerate(self.teams, start=1):
            if not MIN_TEAM_SIZE <= len(team) <= MAX_TEAM_SIZE:
                raise ValueError(f"A equipe {number} precisa ter de {MIN_TEAM_SIZE} a {MAX_TEAM_SIZE} personagens.")
            for member in team:
                if member.character_id in seen:
                    raise ValueError("Um personagem não pode aparecer duas vezes no mesmo clear: cada equipe usa personagens diferentes.")
                seen.add(member.character_id)
        return self


# ---------- saída ----------


class UserPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str


class EndgameBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    mode: str
    season: str
    score_label: str | None = None  # "Ciclos" ou "Pontos"
    score_better: str | None = None  # "lower" ou "higher"


class RelicOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    relic_set: RelicSetOut
    pieces: int


class MemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    character: CharacterOut
    light_cone: LightConeOut | None
    eidolon: int
    superimposition: int
    relics: list[RelicOut]


class ClearOut(BaseModel):
    id: int
    user: UserPublic
    endgame: EndgameBrief
    starward: bool
    stars: int | None
    score: int | None  # total: soma de node_scores
    node_scores: list[int]  # uma por equipe, na ordem das equipes; vazio se não foi informada
    video_url: str | None
    created_at: datetime
    teams: list[list[MemberOut]]  # teams[0] = equipe 1, e assim por diante; dentro, na ordem das posições


def _clear_query():
    """SELECT de clears já carregando tudo o que a resposta precisa, em poucas consultas."""
    return select(Clear).options(
        joinedload(Clear.user),
        joinedload(Clear.endgame),
        selectinload(Clear.nodes),
        selectinload(Clear.characters).options(
            joinedload(ClearCharacter.character),
            joinedload(ClearCharacter.light_cone),
            selectinload(ClearCharacter.relics).joinedload(ClearCharacterRelic.relic_set),
        ),
    )


def _to_out(clear: Clear) -> ClearOut:
    teams: dict[int, list[MemberOut]] = {}
    for member in sorted(clear.characters, key=lambda c: (c.side, c.slot)):
        teams.setdefault(member.side, []).append(MemberOut.model_validate(member))
    endgame = EndgameBrief.model_validate(clear.endgame)
    rules = rules_for(clear.endgame.mode)
    if rules:
        endgame.score_label, endgame.score_better = rules.label, rules.better
    return ClearOut(
        id=clear.id,
        user=UserPublic.model_validate(clear.user),
        endgame=endgame,
        starward=clear.starward,
        stars=clear.stars,
        score=clear.score,
        node_scores=[node.score for node in clear.nodes],
        video_url=clear.video_url,
        created_at=clear.created_at,
        teams=[teams[side] for side in sorted(teams)],
    )


# ---------- rotas ----------


# 10 por hora e 30 por dia, por IP: folgado para quem envia os próprios clears, barra robôs
@router.post(
    "",
    response_model=ClearOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("clears", (10, 3600), (30, 86400)))],
)
def create_clear(
    data: ClearIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),  # exige login; o dono do clear é sempre quem enviou
):
    errors = check_against_database(db, data)
    if errors:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail=errors)

    clear = Clear(
        user_id=current_user.id,
        endgame_id=data.endgame_id,
        starward=data.starward,
        stars=data.stars,
        score=sum(data.node_scores) if data.node_scores else None,
        video_url=str(data.video_url) if data.video_url else None,
        nodes=[ClearNode(side=side, score=value) for side, value in enumerate(data.node_scores or [], start=1)],
    )
    for side, team in enumerate(data.teams, start=1):
        for slot, member in enumerate(team, start=1):
            clear.characters.append(
                ClearCharacter(
                    character_id=member.character_id,
                    light_cone_id=member.light_cone_id,
                    eidolon=member.eidolon,
                    superimposition=member.superimposition,
                    side=side,
                    slot=slot,
                    relics=[
                        ClearCharacterRelic(relic_set_id=r.relic_set_id, pieces=r.pieces)
                        for r in member.relics
                    ],
                )
            )
    db.add(clear)
    db.commit()  # um único commit: ou o clear inteiro é salvo, ou nada

    return _to_out(db.scalars(_clear_query().where(Clear.id == clear.id)).one())


@router.get("", response_model=list[ClearOut])
def list_clears(
    endgame_id: QueryId = None,
    starward: bool | None = Query(None, description="true = só Starward; false = só clears comuns"),
    username: str | None = Query(None, min_length=1, max_length=50),
    sort: Literal["recent", "best"] = Query(
        "recent",
        description="recent = mais novos primeiro; best = ranking do endgame (exige endgame_id). "
        "No ranking, entra só o melhor clear de cada usuário; clears Starward vêm antes dos comuns, "
        "e quem não informou a pontuação vem por último.",
    ),
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0, le=100_000),
    db: Session = Depends(get_db),
):
    # clears de contas desativadas pela moderação somem das listas (voltam se a conta for reativada)
    filters = [Clear.user.has(User.is_active.is_(True))]
    if endgame_id is not None:
        filters.append(Clear.endgame_id == endgame_id)
    if starward is not None:
        filters.append(Clear.starward == starward)
    if username:
        filters.append(Clear.user.has(func.lower(User.username) == username.lower()))
    query = _clear_query().where(*filters)

    if sort == "best":
        if endgame_id is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "O ranking precisa de um endgame (endgame_id).")
        endgame = db.get(Endgame, endgame_id)
        rules = rules_for(endgame.mode) if endgame else None
        total = Clear.score.asc() if rules and rules.better == "lower" else Clear.score.desc()
        better_first = (
            total.nulls_last(),
            Clear.stars.desc().nulls_last(),
            Clear.created_at.asc(),  # empate: quem enviou primeiro fica na frente
            Clear.id.asc(),
        )
        # Um lugar por pessoa: só o melhor clear de cada usuário entra no ranking
        # (um no Starward e um no comum, porque são rankings separados).
        ranked = (
            select(
                Clear.id,
                func.row_number()
                .over(partition_by=(Clear.user_id, Clear.starward), order_by=better_first)
                .label("position"),
            )
            .where(*filters)
            .subquery()
        )
        query = query.where(Clear.id.in_(select(ranked.c.id).where(ranked.c.position == 1)))
        # 3 equipes x 2 equipes: totais diferentes, então o Starward vem num bloco à parte, antes
        query = query.order_by(Clear.starward.desc(), *better_first)
    else:
        query = query.order_by(Clear.created_at.desc(), Clear.id.desc())
    query = query.limit(limit).offset(offset)
    return [_to_out(c) for c in db.scalars(query).all()]


@router.get("/{clear_id}", response_model=ClearOut)
def get_clear(clear_id: PathId, db: Session = Depends(get_db)):
    clear = db.scalars(_clear_query().where(Clear.id == clear_id)).first()
    if clear is None or not clear.user.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Clear não encontrado.")
    return _to_out(clear)


@router.delete("/{clear_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_clear(
    clear_id: PathId,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    clear = db.get(Clear, clear_id)
    if clear is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Clear não encontrado.")
    # estar logado não basta: só o dono apaga, ou um admin (moderação)
    if clear.user_id != current_user.id and not current_user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Você só pode apagar os seus próprios clears.")
    db.delete(clear)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
