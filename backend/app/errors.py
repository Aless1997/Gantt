"""Errori di dominio tradotti in risposte HTTP con messaggi comprensibili in italiano."""
from __future__ import annotations


class DomainError(Exception):
    status_code = 400

    def __init__(self, message: str, *, status_code: int | None = None, extra: dict | None = None) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        self.extra = extra or {}


class NotFoundError(DomainError):
    status_code = 404


class ConflictError(DomainError):
    status_code = 409
