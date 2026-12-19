"""Paquete de servicios de lógica de negocio del SGE (RF-001 a RF-028)."""

from app.service import academic_service
from app.service.config_service import ConfigService, config_service
from app.service.finance_service import FinanceService, finance_service

__all__ = [
    "ConfigService",
    "config_service",
    "academic_service",
    "FinanceService",
    "finance_service",
]
