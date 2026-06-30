from typing import Any, Dict, Optional, Union
from fastapi.responses import JSONResponse

def _serialize_error(e) -> dict:
    if isinstance(e, dict):
        return e
    if hasattr(e, "model_dump"):
        return e.model_dump()
    return {"code": "UNKNOWN", "message": str(e)}

def success_response(message: str, data: Any = None, meta: Any = None, status_code: int = 200) -> dict:
    return {
        "success": True,
        "statusCode": status_code,
        "message": message,
        "data": data,
        "meta": meta.model_dump() if hasattr(meta, "model_dump") else meta,
    }

def error_response(message: str, errors: list = None, status_code: int = 400) -> dict:
    return {
        "success": False,
        "statusCode": status_code,
        "message": message,
        "data": None,
        "errors": [_serialize_error(e) for e in (errors or [])],
    }
