"""Configurações que mudam entre o seu computador e o servidor, lidas do .env (ou das
variáveis de ambiente do Render). Os valores padrão são os do desenvolvimento local."""
import os

from dotenv import load_dotenv

load_dotenv()


def _flag(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "sim"}


# true no servidor: liga o HSTS (o navegador passa a usar sempre HTTPS) e desliga o /api/docs por padrão
PRODUCTION = _flag("PRODUCTION", False)

# Documentação interativa em /api/docs. Útil para testar, mas mostra a qualquer um como usar a API.
DOCS_ENABLED = _flag("DOCS_ENABLED", not PRODUCTION)

# Outras origens que podem chamar a API pelo navegador, separadas por vírgula.
# Só é preciso para o front servido à parte (python -m http.server 5500). Quando a própria API
# serve o site, tudo vem do mesmo endereço e o CORS nem entra em jogo.
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "http://localhost:5500,http://127.0.0.1:5500").split(",")
    if origin.strip()
]
