"""Importa personagens, cones de luz e conjuntos de relíquias do projeto StarRailRes.

Fonte: https://github.com/Mar-7th/StarRailRes  (licença AGPL-3.0; dados do jogo são da HoYoverse)

Uso (dentro de backend/):  python -m scripts.seed

O script pode ser rodado várias vezes: o que já existe é atualizado (casando pelo nome)
e o que é novo é inserido. Nada é apagado.
"""
import json
import urllib.request
from collections import defaultdict

from sqlalchemy import select

from app.database import SessionLocal
from app.models import Character, LightCone, RelicSet

BASE_URL = "https://raw.githubusercontent.com/Mar-7th/StarRailRes/master/index_new/en"


def fetch(filename: str) -> dict:
    url = f"{BASE_URL}/{filename}"
    request = urllib.request.Request(url, headers={"User-Agent": "ProjectTavern-seed"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except Exception as error:
        raise SystemExit(f"Falha ao baixar {url}: {error}")


def build_characters(raw: dict, paths: dict, elements: dict) -> list[dict]:
    """Converte o JSON bruto em linhas para a tabela characters."""
    entries = []
    for item in raw.values():
        # Os Trailblazers vêm com um nome-modelo no lugar do nome real
        name = item["name"].replace("{NICKNAME}", "Trailblazer")
        entries.append(
            {
                "name": name,
                "path": paths[item["path"]]["name"],
                "element": elements[item["element"]]["name"],
                "rarity": item["rarity"],
                "icon": item.get("icon"),
            }
        )

    # Nomes repetidos em caminhos diferentes (March 7th, Trailblazer) ganham o caminho no nome
    paths_by_name = defaultdict(set)
    for entry in entries:
        paths_by_name[entry["name"]].add(entry["path"])
    for entry in entries:
        if len(paths_by_name[entry["name"]]) > 1:
            entry["name"] = f"{entry['name']} ({entry['path']})"

    # As versões masculina e feminina do Trailblazer viram o mesmo registro: fica a primeira
    unique = {}
    for entry in entries:
        unique.setdefault(entry["name"], entry)
    return list(unique.values())


def build_light_cones(raw: dict, paths: dict) -> list[dict]:
    return [
        {"name": i["name"], "path": paths[i["path"]]["name"], "rarity": i["rarity"], "icon": i.get("icon")}
        for i in raw.values()
    ]


def build_relic_sets(raw: dict) -> list[dict]:
    # Relíquias têm bônus de 2 e 4 peças; ornamentos planares só têm o de 2 peças
    return [
        {"name": i["name"], "kind": "ornament" if len(i["desc"]) == 1 else "relic", "icon": i.get("icon")}
        for i in raw.values()
    ]


def upsert(db, model, rows: list[dict]) -> tuple[int, int]:
    """Insere ou atualiza `rows` na tabela de `model`, casando pelo nome."""
    existing = {obj.name: obj for obj in db.scalars(select(model))}
    created = updated = 0
    for row in rows:
        obj = existing.get(row["name"])
        if obj is None:
            db.add(model(**row))
            created += 1
        else:
            for field, value in row.items():
                setattr(obj, field, value)
            updated += 1
    return created, updated


def main():
    print("Baixando dados do StarRailRes...")
    paths = fetch("paths.json")
    elements = fetch("elements.json")
    characters = build_characters(fetch("characters.json"), paths, elements)
    light_cones = build_light_cones(fetch("light_cones.json"), paths)
    relic_sets = build_relic_sets(fetch("relic_sets.json"))

    with SessionLocal() as db:
        for label, model, rows in [
            ("Personagens", Character, characters),
            ("Cones de luz", LightCone, light_cones),
            ("Conjuntos de relíquias/ornamentos", RelicSet, relic_sets),
        ]:
            created, updated = upsert(db, model, rows)
            print(f"{label}: {created} novos, {updated} atualizados")
        db.commit()
    print("Pronto.")


if __name__ == "__main__":
    main()
