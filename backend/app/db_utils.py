"""
Shim module retained for backward compatibility.
TODO: remove once all imports use app.services.db_helpers.
"""

from app.services.db_helpers import insert_message, _resolve_ids

__all__ = ["_resolve_ids", "insert_message"]
