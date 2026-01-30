"""Authentication module."""

from app.auth.dependencies import get_current_user
from app.auth.service import AuthService

__all__ = ["AuthService", "get_current_user"]
