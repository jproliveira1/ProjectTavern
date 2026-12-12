"""Limite de tentativas por IP (login, cadastro, envio de clears).

Guarda os horários das últimas requisições na memória do processo. Simples e sem
dependências, mas com duas consequências:
- reiniciar a API zera as contagens;
- se a API rodar com vários processos (--workers N), cada um conta separado.
Para um site maior, troque por um armazenamento compartilhado (Redis) ou limite no proxy.

Atrás de um proxy (nginx, Cloudflare), rode o uvicorn com --proxy-headers e
--forwarded-allow-ips, senão todo mundo aparece com o IP do proxy e divide o mesmo limite.
"""
import math
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

_hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)
_lock = threading.Lock()  # rotas `def` rodam em várias threads ao mesmo tempo
_last_cleanup = 0.0
_CLEANUP_EVERY = 600  # segundos
_MAX_WINDOW = 0  # maior janela já registrada, para a limpeza saber o que ainda importa


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "desconhecido"


def _cleanup(now: float):
    """Apaga IPs sem requisições recentes, para a memória não crescer para sempre."""
    global _last_cleanup
    if now - _last_cleanup < _CLEANUP_EVERY:
        return
    _last_cleanup = now
    for key in [k for k, times in _hits.items() if not times or now - times[-1] > _MAX_WINDOW]:
        del _hits[key]


def _wait_time(seconds: int) -> str:
    if seconds <= 60:
        return "1 minuto"
    if seconds < 3600:
        return f"{math.ceil(seconds / 60)} minutos"
    hours = math.ceil(seconds / 3600)
    return "1 hora" if hours == 1 else f"{hours} horas"


def rate_limit(name: str, *rules: tuple[int, int]):
    """Dependência que aceita no máximo `vezes` requisições a cada `segundos`, por IP.

    Uso: dependencies=[Depends(rate_limit("login", (10, 60), (50, 3600)))]
    (10 por minuto e, além disso, 50 por hora).
    """
    global _MAX_WINDOW
    _MAX_WINDOW = max(_MAX_WINDOW, *(seconds for _, seconds in rules))
    longest = max(seconds for _, seconds in rules)

    def check(request: Request):
        now = time.monotonic()
        key = (name, _client_ip(request))
        with _lock:
            _cleanup(now)
            times = _hits[key]
            while times and now - times[0] > longest:
                times.popleft()
            for limit, seconds in rules:
                recent = [t for t in times if now - t <= seconds]
                if len(recent) >= limit:
                    retry = int(seconds - (now - recent[0])) + 1
                    raise HTTPException(
                        status.HTTP_429_TOO_MANY_REQUESTS,
                        f"Muitas tentativas seguidas. Espere {_wait_time(retry)} e tente de novo.",
                        headers={"Retry-After": str(retry)},
                    )
            times.append(now)

    return check
