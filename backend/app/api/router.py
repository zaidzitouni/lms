"""Top-level API router: every feature router is mounted here under ``/api``.

Serving the API under ``/api`` (rather than at the root) lets one origin
serve both the React application (``/``) and the API (``/api/...``). This
avoids any CORS configuration and keeps the session cookie same-origin.

CSRF verification is attached here, once, so no mutating route can be
added without it.
"""

from fastapi import APIRouter, Depends

from app.api.csrf import verify_csrf
from app.api.routes import (
    admin_users,
    analytics,
    auth,
    courses,
    health,
    lessons,
    me,
    recommendations,
    studio,
)

api_router = APIRouter(prefix="/api", dependencies=[Depends(verify_csrf)])
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(me.router)
api_router.include_router(courses.router)
api_router.include_router(lessons.router)
api_router.include_router(studio.router)
api_router.include_router(analytics.router)
api_router.include_router(admin_users.router)
api_router.include_router(recommendations.router)
api_router.include_router(recommendations.lab)
