from __future__ import annotations

import re


def slugify_filename(value: str, fallback: str) -> str:
    base = (value or "").strip()
    if not base:
        base = fallback
    slug = re.sub(r"[^0-9A-Za-z_-]+", "_", base)
    slug = slug.strip("_") or fallback
    if len(slug) > 80:
        slug = slug[:80]
    return slug


__all__ = ["slugify_filename"]
