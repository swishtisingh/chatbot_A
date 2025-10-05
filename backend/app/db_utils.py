# app/db_utils.py
from typing import Optional

def _resolve_ids(x_user_id: Optional[str], x_session_id: Optional[str]):
    """
    Resolve or generate user_id and session_id.
    NOTE: This is lightweight; DB identity/creation is handled elsewhere.
    """
    user_id = x_user_id or "anon_user"
    session_id = x_session_id or "anon_session"
    return user_id, session_id


# ---- Forwarder to canonical insert_message in db.py ----
try:
    # When you run from the backend folder as CWD
    from db import insert_message as _insert_message_impl
except ImportError:
    try:
        # When you run from repo root as CWD (package import)
        from backend.db import insert_message as _insert_message_impl
    except ImportError as _e:
        _insert_message_impl = None   # type: ignore
        _forward_error = _e           # type: ignore


def insert_message(session_id: str, user_id: str, role: str, text_msg: str, **kwargs):
    """
    Thin wrapper that forwards to backend.db.insert_message
    so there's only ONE implementation in the codebase.
    """
    if _insert_message_impl is None:
        raise ImportError(
            "db_utils.insert_message forwarder: couldn't import backend.db.insert_message. "
            "Run from the 'backend' folder or ensure package import path 'backend.db' works."
        ) from _forward_error  # type: ignore
    # If db.insert_message expects extra args, they can be passed via **kwargs
    return _insert_message_impl(session_id=session_id, user_id=user_id, role=role, text_msg=text_msg, **kwargs)


__all__ = ["_resolve_ids", "insert_message"]
