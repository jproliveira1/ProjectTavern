"""Aplicação: a API fica em /api e o site (pasta frontend/) é servido no resto dos endereços.

Assim, site e API ficam no mesmo domínio: no Render basta um serviço, e não é preciso CORS.
"""
from pathlib import Path

from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import settings
from app.routes import admin, auth, characters, clears, endgames, light_cones, relic_sets

FRONTEND = Path(__file__).resolve().parents[2] / "frontend"
DOCS_PATH = "/api/docs"

app = FastAPI(
    title="ProjectTavern",
    docs_url=DOCS_PATH if settings.DOCS_ENABLED else None,
    redoc_url=None,
    openapi_url="/api/openapi.json" if settings.DOCS_ENABLED else None,
)

if settings.CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# Content-Security-Policy: o navegador só aceita scripts, estilos, imagens, fontes e chamadas
# vindos do próprio site. Se algum dia escapar HTML de um usuário para a página, um <script>
# injetado ou uma imagem de outro domínio não roda. ('unsafe-inline' em estilos: a linha do
# tempo posiciona as rotações com style="--start:...".)
CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data:",
    "font-src 'self'",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",  # ninguém carrega o site dentro de um quadro (clickjacking)
])


@app.middleware("http")
async def security_and_cache_headers(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    headers = response.headers
    # o /api/docs carrega o Swagger de um CDN, então fica fora da CSP
    if not path.startswith(DOCS_PATH):
        headers.setdefault("Content-Security-Policy", CSP)
    headers.setdefault("X-Content-Type-Options", "nosniff")
    headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if settings.PRODUCTION:
        headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    # Cache: HTML, CSS e JS são conferidos a cada visita (resposta curta, 304, se nada mudou),
    # então uma versão nova aparece sem Ctrl+F5. Imagens e fontes quase nunca mudam: guardam por 1 dia.
    if not path.startswith("/api/"):
        if path.endswith((".webp", ".png", ".woff2")):
            headers.setdefault("Cache-Control", "public, max-age=86400")
        else:
            headers.setdefault("Cache-Control", "no-cache")
    return response


api = APIRouter(prefix="/api")
for module in (auth, endgames, characters, clears, light_cones, relic_sets, admin):
    api.include_router(module.router)


@api.get("", include_in_schema=False)
def api_root():
    return {"project": "ProjectTavern", "docs": DOCS_PATH if settings.DOCS_ENABLED else None}


app.include_router(api)

# Por último: qualquer endereço que não seja da API é um arquivo do site (/ = index.html)
app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="site")
