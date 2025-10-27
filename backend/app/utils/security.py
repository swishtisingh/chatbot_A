def mask_secret(value: str, keep: int = 4) -> str:
    """Return a masked representation of secrets while preserving the ends."""
    if not value:
        return ""
    if len(value) <= keep * 2:
        return "*" * len(value)
    return f"{value[:keep]}...{value[-keep:]}"


__all__ = ["mask_secret"]
