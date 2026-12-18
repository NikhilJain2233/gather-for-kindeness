"""API v1 router aggregation."""

from fastapi import APIRouter

from app.api.v1.routes import (
    auth,
    dispatch,
    health,
    organizations,
    parcels,
    sprint2,
    sprint3,
    users,
)

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(users.router)
api_v1_router.include_router(organizations.router)
api_v1_router.include_router(dispatch.router)
api_v1_router.include_router(sprint2.router)
api_v1_router.include_router(sprint3.router)
api_v1_router.include_router(parcels.router)

