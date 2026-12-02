"""Shared slowapi rate limiter (per client IP; in-memory, so limits are per serverless instance — documented)."""

from __future__ import annotations

from slowapi import Limiter
from slowapi.util import get_remote_address

from app.config import get_settings

limiter = Limiter(key_func=get_remote_address, default_limits=[get_settings().rate_limit_default])
