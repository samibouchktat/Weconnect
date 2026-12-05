from fastapi import FastAPI

from app.core.health import create_service


def create_app() -> FastAPI:
    return create_service("core-api")
