"""
API v1 router aggregation.

Combines all v1 API endpoints into a single router.
"""

from fastapi import APIRouter

from app.api.v1 import (
    api_keys,
    chat,
    conversations,
    documents,
    health,
    projects,
    # rag,  # Commented out - has legacy dependencies
    webhooks,
)

# Create main v1 router
api_router = APIRouter()

# Include sub-routers
api_router.include_router(
    health.router,
    tags=["health"],
)

# Temporarily comment out other routers to isolate OpenAPI issues
api_router.include_router(
    projects.router,
)

api_router.include_router(
    api_keys.router,
)

api_router.include_router(
    documents.router,
)

# api_router.include_router(
#     rag.router,
# )

api_router.include_router(
    conversations.router,
)

api_router.include_router(
    chat.router,
)

api_router.include_router(
    webhooks.router,
)

__all__ = ["api_router"]
