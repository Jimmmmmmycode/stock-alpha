from __future__ import annotations

from typing import Any

from fastapi.encoders import jsonable_encoder


def success_response(data: Any = None, message: str = "ok") -> dict[str, Any]:
    return {
        "success": True,
        "message": message,
        "data": jsonable_encoder(data),
    }


def error_response(message: str, data: Any = None) -> dict[str, Any]:
    return {
        "success": False,
        "message": message,
        "data": jsonable_encoder(data),
    }
