"""Tipos com limites para números vindos de fora (URL e corpo das requisições).

Sem limite, um id como 99999999999999999999 chega ao PostgreSQL, que não cabe num
INTEGER, e a API responde erro 500. Com estes tipos, a resposta é um 422 explicando o problema.
"""
from typing import Annotated

from fastapi import Path, Query
from pydantic import Field

INT32_MAX = 2_147_483_647  # maior valor de uma coluna INTEGER do PostgreSQL

# id dentro do corpo (JSON)
DbId = Annotated[int, Field(ge=1, le=INT32_MAX)]
# id no caminho da URL, ex.: /endgames/{endgame_id}
PathId = Annotated[int, Path(ge=1, le=INT32_MAX)]
# id opcional na query string, ex.: /clears?endgame_id=3
QueryId = Annotated[int | None, Query(ge=1, le=INT32_MAX)]
