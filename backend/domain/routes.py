from fastapi import APIRouter

from domain import issue_routes, revision_routes, survey_routes

router=APIRouter()
router.include_router(survey_routes.router)
router.include_router(issue_routes.router)
router.include_router(revision_routes.router)
