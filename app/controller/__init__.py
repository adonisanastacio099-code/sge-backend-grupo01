"""Paquete de controladores REST FastAPI del SGE."""

from app.controller import academic_controller, config_controller, finance_controller

config_router = config_controller.router
academic_router = academic_controller.router
finance_router = finance_controller.router

__all__ = [
    "config_controller",
    "academic_controller",
    "finance_controller",
    "config_router",
    "academic_router",
    "finance_router",
]
