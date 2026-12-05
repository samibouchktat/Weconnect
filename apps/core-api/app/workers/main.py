from fastapi import FastAPI

from app.core.health import create_service


def create_app() -> FastAPI:
    # The private HTTP listener is limited to process and dependency probes.
    return create_service("core-worker")
