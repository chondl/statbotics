from fastapi import APIRouter

from src.site.match import router as match_router

# The two filtered tabs' routes, the only ones a page calls (F3.2); the site
# router serves nothing else (F3.1).
router = APIRouter()
router.include_router(match_router, tags=["match"])
