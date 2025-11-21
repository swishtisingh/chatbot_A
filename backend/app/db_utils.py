# app/db_utils.py
from typing import Optional

def _resolve_ids(x_user_id: Optional[str], x_session_id: Optional[str]):
    user_id = x_user_id or "anon_user"
    session_id = x_session_id or "anon_session"
    return user_id, session_id

# ---- Forwarder to canonical insert_message in db.py ----
# Prefer relative import when this file is loaded as `backend.app.db_utils`
try:
    # works when running as a package: `uvicorn backend.main:app`
    from ..db import insert_message as _insert_message_impl  # type: ignore
    _forward_error = None
except Exception:
    try:
        # fallback when running from backend/ as CWD: `uvicorn main:app`
        from app.core.database import insert_message as _insert_message_impl  # type: ignore
        _forward_error = None
    except Exception as _e:  # keep the error to re-raise on call
        _insert_message_impl = None  # type: ignore
        _forward_error = _e          # type: ignore

def insert_message(session_id: str, user_id: str, role: str, text_msg: str, **kwargs):
    """Thin wrapper that forwards to backend.db.insert_message (single source of truth)."""
    if _insert_message_impl is None:
        raise ImportError(
            "db_utils.insert_message forwarder: couldn't import backend.db.insert_message. "
            "Either run from repo root with 'uvicorn backend.main:app' (preferred), "
            "or run from 'backend' folder with 'uvicorn main:app'."
        ) from _forward_error  # type: ignore
    return _insert_message_impl(session_id=session_id, user_id=user_id, role=role, text_msg=text_msg, **kwargs)

__all__ = ["_resolve_ids", "insert_message"]
