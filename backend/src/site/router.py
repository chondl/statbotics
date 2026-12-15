from fastapi import APIRouter

from src.site.match import router as match_router

# The two filtered tabs' routes, the only ones a page calls (F3.2); the page
# routes and the router's root went with the way back (F3.1).
router = APIRouter()
router.include_router(match_router, tags=["match"])
