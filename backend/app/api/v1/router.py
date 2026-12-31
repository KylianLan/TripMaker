from fastapi import APIRouter

from app.api.v1.endpoints import (
    auth,
    avoid_zones,
    friends,
    geo,
    health,
    invitations,
    live,
    stops,
    trips,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(geo.router)
api_router.include_router(live.router)
api_router.include_router(trips.router)
api_router.include_router(stops.router)
api_router.include_router(friends.router)
api_router.include_router(invitations.router)
api_router.include_router(avoid_zones.router)
