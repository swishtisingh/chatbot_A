"""
Shim module retained for backward compatibility.
TODO: remove once all imports use app.services.session_store / sessions_service.
"""

from app.services.session_store import insert_message
from app.services.sessions_service import resolve_ids as _resolve_ids

__all__ = ["_resolve_ids", "insert_message"]
