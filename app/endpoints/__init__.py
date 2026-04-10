from fastapi import APIRouter

from app.endpoints import health, run, screenshot, shell

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(shell.router)
api_router.include_router(run.router)
api_router.include_router(screenshot.router)

__all__ = ["api_router"]
