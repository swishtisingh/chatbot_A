from .en import ChatFlowHandler as ChatFlowHandlerEN
from .jp import ChatFlowHandler as ChatFlowHandlerJP

_handlers = {
    "en": ChatFlowHandlerEN(),
    "ja": ChatFlowHandlerJP(),
}


def get_handler(lang: str):
    handler = _handlers.get((lang or "").lower())
    if not handler:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail=f"Unsupported language '{lang}'")
    return handler


__all__ = ["get_handler", "ChatFlowHandlerEN", "ChatFlowHandlerJP"]
