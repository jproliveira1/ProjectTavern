"""Importa inimigos e efeitos de uma iteração de endgame do jogo para um endgame do site.

Funciona para Memory of Chaos, Pure Fiction e Apocalyptic Shadow.

Fontes:
- Dados: tabelas do jogo publicadas por Dimbreath (TurnBasedGameData, GitLab). São as mesmas
  tabelas que sites como o Hakush usam por baixo. Ficam em cache em backend/.cache/gamedata/
  (o arquivo de textos tem ~60 MB: só é baixado na primeira vez ou com --atualizar).
- Imagens: retratos dos inimigos de static.nanoka.cc (site de fãs, sem API documentada).
  Ficam em frontend/assets/icon/monster/, como os ícones de personagens.

Uso (dentro de backend/):
    python -m scripts.import_enemies
        para cada modo, importa a iteração mais recente do jogo no próximo endgame do site
        daquele modo (que ainda não começou e ainda não tem inimigos)
    python -m scripts.import_enemies --modo pf
        só um modo: moc, pf ou as
    python -m scripts.import_enemies --grupo 2028 --endgame 6
        escolhe a iteração do jogo (GroupID) e o endgame do site (id)
    python -m scripts.import_enemies --listar
        mostra as iterações do jogo disponíveis
    python -m scripts.import_enemies --atualizar
        baixa as tabelas do jogo de novo (use depois de uma atualização do jogo)

Rodar de novo para o mesmo endgame substitui os nodes, inimigos e efeitos dele.
"""
import argparse
import io
import json
import re
import urllib.request
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from PIL import Image
from sqlalchemy import select

from app.database import SessionLocal
from app.models import Endgame, EndgameNode, EndgameNodeEnemy, Enemy

DATA_URL = "https://gitlab.com/Dimbreath/turnbasedgamedata/-/raw/main"
IMAGE_URL = "https://static.nanoka.cc/assets/hsr/monstermiddleicon/Monster_{id}.webp"
CACHE = Path(__file__).resolve().parents[1] / ".cache" / "gamedata"
ASSETS = Path(__file__).resolve().parents[2] / "frontend" / "assets" / "icon" / "monster"
IMAGE_SIZE = (192, 256)  # retrato em pé; o site mostra em ~96 px de largura (192 = telas de alta densidade)
MAX_BYTES = 100_000_000


@dataclass(frozen=True)
class ModeTables:
    """Nomes das tabelas do jogo de cada modo. O jogo chama Pure Fiction de "Story" e Apocalyptic Shadow de "Boss"."""

    mode: str  # nome no site
    short: str  # nome curto do --modo
    group: str
    maze: str
    tierce: str
    schedule: str
    extra: str | None  # tabela com as opções de buff (não existe no Memory of Chaos)


MODES = [
    ModeTables("Memory of Chaos", "moc", "ChallengeGroupConfig", "ChallengeMazeConfig",
               "ChallengeMazeTierce", "ScheduleDataChallengeMaze", None),
    ModeTables("Pure Fiction", "pf", "ChallengeStoryGroupConfig", "ChallengeStoryMazeConfig",
               "ChallengeStoryMazeTierce", "ScheduleDataChallengeStory", "ChallengeStoryGroupExtra"),
    ModeTables("Apocalyptic Shadow", "as", "ChallengeBossGroupConfig", "ChallengeBossMazeConfig",
               "ChallengeBossMazeTierce", "ScheduleDataChallengeBoss", "ChallengeBossGroupExtra"),
]

COMMON_TABLES = ["StageConfig", "MonsterConfig", "MonsterTemplateConfig", "MazeBuff", "HardLevelGroup", "EliteGroup"]

# O jogo chama Lightning de "Thunder"; o site usa os nomes mostrados ao jogador
ELEMENTS = {"Physical": "Physical", "Fire": "Fire", "Ice": "Ice", "Thunder": "Lightning",
            "Wind": "Wind", "Quantum": "Quantum", "Imaginary": "Imaginary"}


# ---------- download e cache ----------


def fetch(url: str, max_bytes: int = MAX_BYTES) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "ProjectTavern-import"})
    with urllib.request.urlopen(request, timeout=300) as response:
        data = response.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError(f"arquivo grande demais: {url}")
    return data


def load_tables(refresh: bool) -> dict[str, object]:
    paths = [f"TextMap/TextMapEN.json"] + [f"ExcelOutput/{name}.json" for name in COMMON_TABLES]
    for m in MODES:
        paths += [f"ExcelOutput/{name}.json" for name in (m.group, m.maze, m.tierce, m.schedule, m.extra) if name]

    CACHE.mkdir(parents=True, exist_ok=True)
    tables = {}
    for path in paths:
        local = CACHE / Path(path).name
        if refresh or not local.exists():
            print(f"Baixando {path}…")
            local.write_bytes(fetch(f"{DATA_URL}/{path}"))
        tables[Path(path).stem] = json.loads(local.read_text(encoding="utf-8"))
    return tables


# ---------- leitura das tabelas ----------


def element(name: str) -> str:
    return ELEMENTS.get(name, name)


def clean_text(text: str, params: list) -> str:
    """Troca #1[i]% pelos valores do jogo e tira as marcações de cor."""

    def value(match):
        index, percent = int(match.group(1)) - 1, match.group(3) == "%"
        number = params[index]["Value"] if index < len(params) else 0
        number = number * 100 if percent else number
        shown = f"{number:.0f}" if match.group(2) == "i" else f"{number:g}"
        return shown + ("%" if percent else "")

    text = re.sub(r"#(\d+)\[(i|f\d)\](%?)", value, text)
    text = re.sub(r"</?(color|unbreak|u)[^>]*>", "", text)
    return text.replace("\\n", "\n").strip()


class GameData:
    def __init__(self, t: dict):
        self.t = t
        self.text = t["TextMapEN"]
        self.stages = {s["StageID"]: s for s in t["StageConfig"]}
        self.monsters = {m["MonsterID"]: m for m in t["MonsterConfig"]}
        self.templates = {m["MonsterTemplateID"]: m for m in t["MonsterTemplateConfig"]}
        self.buffs = {b["ID"]: b for b in t["MazeBuff"]}
        self.hard_levels = {(h["HardLevelGroup"], h["Level"]): h for h in t["HardLevelGroup"]}
        self.elite_groups = {e["EliteGroup"]: e for e in t["EliteGroup"]}

    def tr(self, value) -> str | None:
        """Texto em inglês a partir do hash do jogo."""
        if isinstance(value, dict):
            value = value.get("Hash")
        return self.text.get(str(value)) if value is not None else None

    # ----- grupos (iterações) -----

    def groups(self, m: ModeTables) -> dict[int, dict]:
        return {g["GroupID"]: g for g in self.t[m.group]}

    def mode_of_group(self, group_id: int) -> ModeTables:
        for m in MODES:
            if group_id in self.groups(m):
                return m
        raise SystemExit(f"Iteração {group_id} não encontrada em nenhum modo. Use --listar.")

    def period(self, m: ModeTables, group: dict) -> str:
        s = next((x for x in self.t[m.schedule] if x["ID"] == group.get("ScheduleDataID")), None)
        return f"{s['BeginTime'][:10]} a {s['EndTime'][:10]}" if s else "sem data"

    # ----- efeitos -----

    def buff(self, buff_id: int | None, kind: str, side: int | None = None) -> dict | None:
        b = self.buffs.get(buff_id) if buff_id else None
        name = self.tr(b.get("BuffName")) if b else None
        if not name:  # o jogo tem buffs técnicos sem nome nem texto: não interessam ao jogador
            return None
        desc = clean_text(self.tr(b.get("BuffDesc")) or "", b.get("ParamList", []))
        return {"kind": kind, "side": side, "name": name, "desc": desc}

    def effects(self, m: ModeTables, group: dict, last_floor: dict) -> list[dict]:
        """Efeitos fixos do estágio e opções de buff que o jogador escolhe."""
        found = [self.buff(last_floor.get("MazeBuffID"), "fixed"), self.buff(group.get("MazeBuffID"), "fixed")]
        extra = next((x for x in self.t[m.extra] if x.get("GroupID") == group["GroupID"]), {}) if m.extra else {}
        found += [self.buff(i, "fixed") for i in extra.get("SubMazeBuffList", [])]  # mecânicas do Pure Fiction
        found += [self.buff(i, "choice") for i in extra.get("BuffList", [])]  # Pure Fiction: 1 entre 3
        for side in (1, 2, 3):  # Apocalyptic Shadow: opções de cada node
            found += [self.buff(i, "choice", side) for i in extra.get(f"BuffList{side}", [])]

        effects, seen = [], set()
        for e in found:
            if e and (e["kind"], e["side"], e["name"]) not in seen:
                seen.add((e["kind"], e["side"], e["name"]))
                effects.append(e)
        return effects

    # ----- nodes e ondas -----

    def stage_waves(self, stage_id: int) -> tuple[int | None, list[list[int]]]:
        stage = self.stages.get(stage_id)
        if stage is None:
            raise SystemExit(f"Estágio {stage_id} não encontrado nas tabelas do jogo.")
        waves = [[mid for key, mid in sorted(w.items()) if key.startswith("Monster") and mid] for w in stage["MonsterList"]]
        return stage.get("Level"), [w for w in waves if w]

    def stats(self, stage_id: int, monster_id: int) -> dict:
        """HP, velocidade e toughness do inimigo neste estágio.

        HP = HPBase do modelo x modificador do inimigo x multiplicador do nível do estágio (HardLevelGroup)
             x multiplicador de elite do estágio (EliteGroup). Velocidade e toughness seguem a mesma ideia;
        a toughness mostrada no jogo é o valor interno dividido por 3. Conferido contra valores publicados
        do Memory of Chaos 3.6 (Category Mistake): HP, velocidade e toughness batem exatamente.
        """
        stage = self.stages[stage_id]
        monster = self.monsters[monster_id]
        template = self.templates.get(monster["MonsterTemplateID"], {})
        level = self.hard_levels.get((stage.get("HardLevelGroup"), stage.get("Level")), {})
        elite = self.elite_groups.get(stage.get("EliteGroup"), {})

        def value(base_key, modify_key, ratio_key):
            base = template.get(base_key, {}).get("Value")
            if base is None:
                return None
            result = base * monster.get(modify_key, {}).get("Value", 1)
            result *= level.get(ratio_key, {}).get("Value", 1) * elite.get(ratio_key, {}).get("Value", 1)
            return result

        hp = value("HPBase", "HPModifyRatio", "HPRatio")
        speed = value("SpeedBase", "SpeedModifyRatio", "SpeedRatio")
        stance = value("StanceBase", "StanceModifyRatio", "StanceRatio")
        return {
            "hp": round(hp) if hp is not None else None,
            "speed": round(speed) if speed is not None else None,
            "toughness": round(stance / 3) if stance is not None else None,
        }

    def tierce_node(self, m: ModeTables, tierce_id: int) -> dict | None:
        """Node do Starward Mode. Os nomes das colunas dessa tabela vêm embaralhados no jogo, então os
        valores são achados pelo conteúdo: a linha com o TierceID, a lista de estágios de desafio e a de elementos."""
        def is_challenge(v):
            return all(isinstance(x, int) and self.stages.get(x, {}).get("StageType") == "Challenge" for x in v)

        for row in self.t[m.tierce]:
            if tierce_id not in row.values():
                continue
            lists = [v for v in row.values() if isinstance(v, list) and v]
            stages = next((v for v in lists if is_challenge(v)), None)
            elements = next((v for v in lists if all(x in ELEMENTS for x in v)), [])
            if stages:
                return {"stage": stages[0], "elements": elements}
        return None

    def build(self, m: ModeTables, group_id: int) -> tuple[dict, list[dict], list[dict]]:
        group = self.groups(m)[group_id]
        floors = [x for x in self.t[m.maze] if x["GroupID"] == group_id]
        if not floors:
            raise SystemExit(f"A iteração {group_id} não tem estágios nas tabelas do jogo.")
        last = max(floors, key=lambda x: x["Floor"])  # estágio mais difícil

        nodes = []
        for side in (1, 2):
            stage_id = last[f"EventIDList{side}"][0]
            level, waves = self.stage_waves(stage_id)
            nodes.append({"side": side, "stage": stage_id, "level": level,
                          "elements": [element(e) for e in last.get(f"DamageType{side}", [])], "waves": waves})

        tierce = self.tierce_node(m, group["TierceID"]) if group.get("TierceID") else None
        if tierce:
            level, waves = self.stage_waves(tierce["stage"])
            nodes.append({"side": 3, "stage": tierce["stage"], "level": level, "elements": [element(e) for e in tierce["elements"]], "waves": waves})
        else:
            print(f"Aviso: node do Starward Mode de {m.mode} não encontrado; importando só os nodes 1 e 2.")
        return group, nodes, self.effects(m, group, last)

    # ----- inimigos -----

    def enemy(self, monster_id: int) -> tuple[Enemy, int | None]:
        """Devolve o inimigo e o número da imagem (template) dele."""
        monster = self.monsters.get(monster_id)
        if monster is None:
            raise SystemExit(f"Inimigo {monster_id} não encontrado nas tabelas do jogo.")
        template = self.templates.get(monster["MonsterTemplateID"], {})
        match = re.search(r"Monster_(\d+)\.png$", template.get("ManikinImagePath", ""))
        image_id = int(match.group(1)) if match else None
        enemy = Enemy(
            id=monster_id,
            name=self.tr(monster.get("MonsterName")) or self.tr(template.get("MonsterName")) or f"Inimigo {monster_id}",
            rank=template.get("Rank", "Minion"),
            weaknesses=[element(e) for e in monster.get("StanceWeakList", [])],
            resistances={element(r["DamageType"]): r["Value"]["Value"] for r in monster.get("DamageTypeResistance", [])},
            icon=f"icon/monster/{image_id}.png" if image_id else None,
        )
        return enemy, image_id


def download_image(image_id: int, refresh: bool) -> str:
    destination = ASSETS / f"{image_id}.webp"
    if destination.exists() and not refresh:
        return "já existia"
    try:
        image = Image.open(io.BytesIO(fetch(IMAGE_URL.format(id=image_id), 5_000_000)))
        image = image.convert("RGBA")
        image.thumbnail(IMAGE_SIZE, Image.LANCZOS)
        ASSETS.mkdir(parents=True, exist_ok=True)
        image.save(destination, "WEBP", quality=82, method=6)
        return "baixada"
    except Exception as error:
        return f"falhou ({error})"


# ---------- importação ----------


def next_endgame(db, mode: str) -> Endgame | None:
    """Próximo endgame do site deste modo que ainda não começou e ainda não tem inimigos."""
    return db.scalars(
        select(Endgame)
        .where(Endgame.mode == mode, ~Endgame.nodes.any(), Endgame.starts_at >= date.today())
        .order_by(Endgame.starts_at.asc())
        .limit(1)
    ).first()


def import_group(data: GameData, db, m: ModeTables, group_id: int, endgame: Endgame) -> dict[int, int]:
    """Grava a iteração no endgame. Devolve {id do inimigo: id da imagem} para baixar as imagens."""
    if endgame.mode != m.mode:
        raise SystemExit(f"O endgame {endgame.id} é {endgame.mode}, mas a iteração {group_id} é de {m.mode}.")
    group, nodes, effects = data.build(m, group_id)
    theme = data.tr(group["GroupName"]) or f"{m.mode} {group_id}"

    images: dict[int, int] = {}
    for monster_id in {mid for node in nodes for wave in node["waves"] for mid in wave}:
        enemy, image_id = data.enemy(monster_id)
        db.merge(enemy)  # cria ou atualiza pelo id do jogo
        if image_id:
            images[monster_id] = image_id

    endgame.theme = theme
    endgame.effects = effects
    endgame.source_group = group_id
    # resumo em texto dos efeitos fixos (usado onde não há espaço para a lista completa)
    endgame.rules = "\n\n".join(f"{e['name']}: {e['desc']}" for e in effects if e["kind"] == "fixed") or None

    endgame.nodes.clear()  # substitui o que havia
    db.flush()
    for node in nodes:
        endgame.nodes.append(
            EndgameNode(
                side=node["side"],
                level=node["level"],
                recommended_elements=node["elements"],
                enemies=[
                    EndgameNodeEnemy(wave=w, position=p, enemy_id=mid, **data.stats(node["stage"], mid))
                    for w, wave in enumerate(node["waves"], start=1)
                    for p, mid in enumerate(wave, start=1)
                ],
            )
        )
    db.commit()

    print(f'\n{m.mode}: "{theme}" (iteração {group_id}, no jogo de {data.period(m, group)})')
    print(f"  importado em: {endgame.season} (id {endgame.id}); {len(effects)} efeitos")
    for node in nodes:
        names = [
            " + ".join(f"{db.get(Enemy, mid).name} ({format(data.stats(node['stage'], mid)['hp'] or 0, ',').replace(',', '.')} HP)" for mid in wave)
            for wave in node["waves"]
        ]
        print(f"  node {node['side']} (nível {node['level']}): " + " | ".join(names))
    return images


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--modo", choices=[m.short for m in MODES], help="só um modo (padrão: os três)")
    parser.add_argument("--grupo", type=int, help="GroupID da iteração no jogo (padrão: a mais recente)")
    parser.add_argument("--endgame", type=int, help="id do endgame no site (padrão: o próximo sem inimigos)")
    parser.add_argument("--listar", action="store_true", help="lista as iterações do jogo e sai")
    parser.add_argument("--atualizar", action="store_true", help="baixa as tabelas do jogo de novo")
    args = parser.parse_args()

    data = GameData(load_tables(args.atualizar))
    modes = [m for m in MODES if not args.modo or m.short == args.modo]

    if args.listar:
        for m in modes:
            print(f"\n{m.mode}:")
            groups = data.groups(m)
            for gid in sorted(groups)[-8:]:
                print(f"  {gid}: {data.tr(groups[gid]['GroupName'])} ({data.period(m, groups[gid])})")
        return

    images: dict[int, int] = {}
    with SessionLocal() as db:
        if args.grupo or args.endgame:
            # uma importação só: o modo sai do grupo, do endgame ou do --modo
            endgame = db.get(Endgame, args.endgame) if args.endgame else None
            if args.endgame and endgame is None:
                raise SystemExit(f"Endgame {args.endgame} não encontrado no site.")
            if args.grupo:
                m = data.mode_of_group(args.grupo)
            else:
                m = next((x for x in MODES if x.mode == endgame.mode), None)
                if m is None:
                    raise SystemExit(f"Modo desconhecido: {endgame.mode}.")
            endgame = endgame or next_endgame(db, m.mode)
            if endgame is None:
                raise SystemExit(f"Nenhum {m.mode} futuro sem inimigos no site. Use --endgame.")
            images |= import_group(data, db, m, args.grupo or max(data.groups(m)), endgame)
        else:
            for m in modes:
                latest = max(data.groups(m))
                used = db.scalars(select(Endgame).where(Endgame.source_group == latest)).first()
                if used:  # sem patch novo: não repete a mesma iteração na rotação seguinte
                    print(f"\n{m.mode}: a iteração {latest} já está em {used.season} (id {used.id}); pulando.")
                    continue
                endgame = next_endgame(db, m.mode)
                if endgame is None:
                    print(f"\n{m.mode}: nenhum endgame futuro sem inimigos no site; pulando.")
                    continue
                images |= import_group(data, db, m, max(data.groups(m)), endgame)

    if images:
        print("\nImagens:")
    for image_id in sorted(set(images.values())):
        print(f"  {image_id}: {download_image(image_id, args.atualizar)}")


if __name__ == "__main__":
    main()
