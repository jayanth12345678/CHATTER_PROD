"""Serve the built SPA without letting unknown API paths turn into index.html."""

from __future__ import annotations

from pathlib import Path

from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.staticfiles import StaticFiles
from starlette.types import Scope


class SPAStaticFiles(StaticFiles):
    def __init__(self, directory: Path) -> None:
        super().__init__(directory=str(directory), html=True)

    async def get_response(self, path: str, scope: Scope):  # type: ignore[override]
        # API and socket namespaces must 404, never fall through to the SPA.
        if scope["path"].startswith(("/v1/", "/ws", "/health")):
            raise StarletteHTTPException(status_code=404)
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404:
                raise
            return await super().get_response("index.html", scope)
