"""ASGI entry point for ``uvicorn app:app``."""

from traffic_inspector.web import create_app


app = create_app()
