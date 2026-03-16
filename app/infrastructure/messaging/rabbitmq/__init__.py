"""
RabbitMQ Messaging Infrastructure

Provides unified RabbitMQ service for task consumption and result publishing.
"""

from .service import RabbitMQService, mq_service, get_mq_service

__all__ = [
    "RabbitMQService",
    "mq_service", 
    "get_mq_service",
]
