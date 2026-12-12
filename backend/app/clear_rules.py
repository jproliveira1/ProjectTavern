"""Regras de um clear que dependem do banco de dados.

As regras que só olham para o corpo da requisição (número de equipes, personagem repetido,
formato da URL...) ficam nos schemas, em routes/clears.py. Aqui ficam as que precisam
consultar personagens, cones, relíquias e o endgame.
"""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.endgame_modes import STARWARD_MODES, rules_for
from app.models import Character, Endgame, LightCone, RelicSet


def _unit(character: Character):
    # Todas as versões do Trailblazer (um por caminho) são a mesma unidade no jogo
    return "trailblazer" if character.name.lower().startswith("trailblazer") else character.id


def check_against_database(db: Session, data) -> list[dict]:
    """Devolve a lista de problemas (vazia se o clear é válido), no formato de erro do FastAPI."""
    errors: list[dict] = []

    def err(loc: list, msg: str):
        errors.append({"loc": ["body", *loc], "msg": msg})

    endgame = db.get(Endgame, data.endgame_id)
    if endgame is None:
        err(["endgame_id"], "Endgame não encontrado.")
    else:
        if endgame.starts_at and endgame.starts_at > date.today():
            err(["endgame_id"], f"Este endgame só começa em {endgame.starts_at:%d/%m/%Y}.")
        if data.starward and endgame.mode.lower() not in STARWARD_MODES:
            err(["starward"], f"O Starward Mode só existe em Memory of Chaos, Pure Fiction e Apocalyptic Shadow. Este endgame é {endgame.mode}.")

        rules = rules_for(endgame.mode)
        if rules and data.node_scores:
            unit = rules.label.lower()
            for n, value in enumerate(data.node_scores):
                if not rules.node_min <= value <= rules.node_max:
                    top = f"{rules.node_max:,}".replace(",", ".")  # 100000 -> 100.000
                    err(["node_scores", n], f"Em {endgame.mode}, cada equipe soma de {rules.node_min} a {top} {unit}.")

    members = [(t, m, member) for t, team in enumerate(data.teams) for m, member in enumerate(team)]

    # Uma consulta por tabela (e não uma por personagem)
    char_ids = {member.character_id for _, _, member in members}
    cone_ids = {member.light_cone_id for _, _, member in members if member.light_cone_id is not None}
    set_ids = {r.relic_set_id for _, _, member in members for r in member.relics}
    characters = {c.id: c for c in db.scalars(select(Character).where(Character.id.in_(char_ids)))}
    cones = {c.id: c for c in db.scalars(select(LightCone).where(LightCone.id.in_(cone_ids)))}
    relic_sets = {s.id: s for s in db.scalars(select(RelicSet).where(RelicSet.id.in_(set_ids)))}

    seen_units: dict = {}
    for t, m, member in members:
        where = ["teams", t, m]
        character = characters.get(member.character_id)

        if character is None:
            err(where + ["character_id"], "Personagem não encontrado.")
        else:
            unit = _unit(character)
            if unit in seen_units:
                err(where + ["character_id"], "O Trailblazer só pode ser usado uma vez por clear, mesmo com caminhos diferentes.")
            seen_units[unit] = True

        if member.light_cone_id is not None:
            cone = cones.get(member.light_cone_id)
            if cone is None:
                err(where + ["light_cone_id"], "Cone de luz não encontrado.")
            elif character is not None and cone.path != character.path:
                err(where + ["light_cone_id"], f"{cone.name} é um cone do caminho {cone.path}, mas {character.name} segue o caminho {character.path}.")

        relic_pieces = 0
        ornaments = 0
        for r, relic in enumerate(member.relics):
            relic_set = relic_sets.get(relic.relic_set_id)
            if relic_set is None:
                err(where + ["relics", r, "relic_set_id"], "Conjunto de relíquias não encontrado.")
            elif relic_set.kind == "ornament":
                ornaments += 1
                if relic.pieces != 2:
                    err(where + ["relics", r, "pieces"], f"{relic_set.name} é um ornamento planar e só tem bônus de 2 peças.")
            else:
                relic_pieces += relic.pieces
        if ornaments > 1:
            err(where + ["relics"], "Cada personagem usa um único conjunto de ornamento planar.")
        if relic_pieces > 4:
            err(where + ["relics"], "Cada personagem tem 4 relíquias: use um conjunto de 4 peças ou dois de 2 peças.")

    return errors
