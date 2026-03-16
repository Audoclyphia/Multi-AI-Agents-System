"""
Messaging Infrastructure

Provides RabbitMQ messaging and protobuf serialization.
"""

from .rabbitmq import RabbitMQService, mq_service, get_mq_service
from .protobuf import ProtobufMapper, mapper

__all__ = [
    # RabbitMQ
    "RabbitMQService",
    "mq_service",
    "get_mq_service",
    # Protobuf
    "ProtobufMapper", 
    "mapper",
]
