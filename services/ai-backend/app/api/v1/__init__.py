"""FastAPI v1 router aggregation under /api/v1."""

from fastapi import APIRouter

from app.api.v1 import (
    analysis,
    auth,
    budgets,
    categories,
    dashboard,
    demo,
    goals,
    health,
    imports,
    privacy,
    reports,
    transactions,
)

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(categories.router)
api_v1_router.include_router(transactions.router)
api_v1_router.include_router(dashboard.router)
api_v1_router.include_router(budgets.router)
api_v1_router.include_router(goals.router)
api_v1_router.include_router(analysis.router)
api_v1_router.include_router(imports.router)
api_v1_router.include_router(reports.router)
api_v1_router.include_router(privacy.router)
api_v1_router.include_router(demo.router)

__all__ = ["api_v1_router"]
