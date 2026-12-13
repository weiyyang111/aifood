"""Aggregate all /api/v1 routers."""

from fastapi import APIRouter

from app.api.v1 import auth, feedback, ingredients, meals, recipes, science, tools

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(ingredients.router)
api_router.include_router(meals.router)
api_router.include_router(recipes.router)
api_router.include_router(science.router)
api_router.include_router(tools.router)
api_router.include_router(feedback.router)
