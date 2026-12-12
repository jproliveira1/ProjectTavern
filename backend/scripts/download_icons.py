"""Baixa os ícones do StarRailRes, reduz para 96 px, converte para WebP e salva em frontend/assets/.

Rode DEPOIS de scripts.seed (ele grava no banco quais ícones existem).
Uso (dentro de backend/):  python -m scripts.download_icons
      python -m scripts.download_icons --force      (baixa de novo o que já existe)

Os ícones ficam no próprio site em vez de serem carregados do GitHub a cada visita:
o GitHub não é feito para servir imagens a visitantes, e imagens de 256-512 px
deixariam a lista de personagens pesada (em WebP a coleção inteira fica com cerca de 2 MB). Os arquivos são dos jogos da HoYoverse
(veja o crédito no rodapé do site) e não entram no zip nem no Git.
"""
import io
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import importlib

try:
    Image = importlib.import_module("PIL.Image")
except ModuleNotFoundError as error:
    raise SystemExit("Dependência ausente: instale Pillow com `python -m pip install Pillow`.") from error
from sqlalchemy import select

from app.database import SessionLocal
from app.models import Character, LightCone, RelicSet

BASE_URL = "https://raw.githubusercontent.com/Mar-7th/StarRailRes/master"
ASSETS = Path(__file__).resolve().parents[2] / "frontend" / "assets"
SIZE = 96
QUALITY = 82  # WebP: ~70% menor que PNG, sem diferença visível em 96 px
MAX_BYTES = 3_000_000
WORKERS = 8

# Só estes formatos de caminho são aceitos. O caminho vem de dados externos e define onde
# um arquivo é gravado: sem esta checagem, um valor como "../../x" escreveria fora de assets/.
DB_ICON = re.compile(r"^icon/(character|light_cone|relic)/[A-Za-z0-9_-]+\.png$")
STATIC_ICON = re.compile(r"^icon/(path|element)/[A-Za-z0-9_-]+\.png$")


def slug(name: str) -> str:
    """Mesma regra de slug() em frontend/js/common.js: 'The Hunt' -> 'the-hunt'."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def fetch_bytes(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "ProjectTavern-icons"})
    with urllib.request.urlopen(request, timeout=30) as response:
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("arquivo grande demais")
    return data


def fetch_json(filename: str) -> dict:
    import json

    try:
        return json.loads(fetch_bytes(f"{BASE_URL}/index_new/en/{filename}"))
    except Exception as error:
        raise SystemExit(f"Falha ao baixar {filename}: {error}")


def safe_destination(relative: str) -> Path:
    destination = (ASSETS / relative).resolve()
    if ASSETS.resolve() not in destination.parents:
        raise ValueError(f"caminho fora de assets/: {relative}")
    return destination


def download_one(job: tuple[str, str], force: bool) -> tuple[str, str]:
    """job = (caminho no repositório, caminho de destino dentro de assets/). Devolve (status, caminho)."""
    source, relative_destination = job
    try:
        destination = safe_destination(relative_destination)
        if destination.exists() and not force:
            return "skipped", relative_destination

        last_error = None
        for _ in range(3):  # tenta de novo em falhas passageiras de rede
            try:
                image = Image.open(io.BytesIO(fetch_bytes(f"{BASE_URL}/{source}")))
                image.load()
                break
            except Exception as error:
                last_error = error
        else:
            return f"falhou ({last_error})", relative_destination

        image = image.convert("RGBA")
        image.thumbnail((SIZE, SIZE), Image.LANCZOS)  # mantém a proporção
        destination.parent.mkdir(parents=True, exist_ok=True)
        image.save(destination, "WEBP", quality=QUALITY, method=6)
        return "baixado", relative_destination
    except Exception as error:
        return f"falhou ({error})", relative_destination


def main():
    force = "--force" in sys.argv
    jobs: dict[str, str] = {}  # destino -> origem (sem duplicatas)
    rejected = []

    with SessionLocal() as db:
        for model in (Character, LightCone, RelicSet):
            for icon in db.scalars(select(model.icon).where(model.icon.is_not(None))):
                if DB_ICON.fullmatch(icon):
                    jobs[icon.removesuffix(".png") + ".webp"] = icon  # destino .webp <- origem .png
                else:
                    rejected.append(icon)

    if not jobs:
        raise SystemExit("Nenhum ícone no banco. Rode antes: python -m scripts.seed")

    # Caminhos e elementos: o arquivo é salvo pelo nome mostrado no site (the-hunt.webp, lightning.webp)
    for filename, folder in (("paths.json", "path"), ("elements.json", "element")):
        for item in fetch_json(filename).values():
            if STATIC_ICON.fullmatch(item.get("icon", "")):
                jobs[f"icon/{folder}/{slug(item['name'])}.webp"] = item["icon"]
            else:
                rejected.append(item.get("icon"))

    print(f"{len(jobs)} ícones para conferir. Destino: {ASSETS}")
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        results = list(pool.map(lambda item: download_one((item[1], item[0]), force), jobs.items()))

    counts = {"baixado": 0, "skipped": 0}
    failures = []
    for status, path in results:
        if status in counts:
            counts[status] += 1
        else:
            failures.append((path, status))

    print(f"Baixados: {counts['baixado']} | já existiam: {counts['skipped']} | falhas: {len(failures)}")
    for path, status in failures[:20]:
        print(f"  {path}: {status}")
    for icon in rejected:
        print(f"  ignorado (caminho fora do padrão): {icon}")
    if failures:
        print("Rode o comando de novo para tentar as falhas: o que já foi baixado é pulado.")


if __name__ == "__main__":
    main()
