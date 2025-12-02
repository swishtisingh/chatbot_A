from __future__ import annotations

from fastapi import HTTPException
from app.flow_handler_en import ChatFlowHandler as ENFlowHandler
from app.flow_handler_jp import ChatFlowHandler as JPFlowHandler


_handlers = {
    "en": ENFlowHandler(),
    "ja": JPFlowHandler(),
}


def get_handler(lang: str):
    handler = _handlers.get((lang or "").lower())
    if not handler:
        raise HTTPException(status_code=400, detail=f"Unsupported language '{lang}'")
    return handler


__all__ = ["get_handler"]
