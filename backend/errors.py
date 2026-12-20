"""统一的业务异常类型。"""

from __future__ import annotations

from typing import Any


class ApiError(Exception):
    """可被 HTTP 层安全转换为 JSON 响应的业务错误。"""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        details: Any = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.details = details

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.details is not None:
            payload["details"] = self.details
        return {"error": payload}


def bad_request(code: str, message: str, details: Any = None) -> ApiError:
    return ApiError(400, code, message, details)


def validation_error(message: str, details: Any = None) -> ApiError:
    return ApiError(422, "VALIDATION_ERROR", message, details)


def not_found(message: str = "请求的资源不存在") -> ApiError:
    return ApiError(404, "NOT_FOUND", message)


def conflict(code: str, message: str, details: Any = None) -> ApiError:
    return ApiError(409, code, message, details)


def forbidden(message: str = "您没有执行此操作的权限") -> ApiError:
    return ApiError(403, "FORBIDDEN", message)
