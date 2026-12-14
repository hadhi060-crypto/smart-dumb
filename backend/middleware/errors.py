"""One error shape for every failure: {"error": {"code", "message", "details"}}."""
import logging

from flask import Flask, jsonify
from werkzeug.exceptions import HTTPException

log = logging.getLogger("smartdump.errors")


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, details=None):
        super().__init__(message)
        self.status, self.code, self.message, self.details = status, code, message, details


def _body(code: str, message: str, details=None):
    return jsonify({"error": {"code": code, "message": message, "details": details}})


def register_error_handlers(app: Flask) -> None:
    # Must be registered AFTER flask-smorest's Api(app) so these take precedence.
    @app.errorhandler(ApiError)
    def _api_error(e: ApiError):
        return _body(e.code, e.message, e.details), e.status

    @app.errorhandler(HTTPException)
    def _http_error(e: HTTPException):
        data = getattr(e, "data", None) or {}
        details = data.get("messages") or data.get("errors")
        code = (e.name or "error").lower().replace(" ", "_")
        if e.code == 422:
            code = "validation_error"
        return _body(code, e.description or e.name, details), e.code or 500

    @app.errorhandler(Exception)
    def _unexpected(e: Exception):
        log.exception("unhandled error")
        return _body("internal_error", "Internal server error"), 500
