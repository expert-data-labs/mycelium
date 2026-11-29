"""Map domain and service errors to HTTP responses with a stable `{code, message}` body."""

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from mycelium.api.schemas import ErrorOut
from mycelium.domain.tree import TreeRuleViolation
from mycelium.services.errors import NotFoundError

ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    status.HTTP_404_NOT_FOUND: {"model": ErrorOut, "description": "Not found"},
}
TREE_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    **ERROR_RESPONSES,
    status.HTTP_409_CONFLICT: {"model": ErrorOut, "description": "Breaks a tree rule"},
}


async def _not_found(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, NotFoundError)
    body = ErrorOut(code="not_found", message=f"That {exc.kind} doesn't exist.")
    return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content=body.model_dump())


async def _tree_rule(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, TreeRuleViolation)
    body = ErrorOut(code=exc.code, message=exc.message)
    return JSONResponse(status_code=status.HTTP_409_CONFLICT, content=body.model_dump())


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(NotFoundError, _not_found)
    app.add_exception_handler(TreeRuleViolation, _tree_rule)
