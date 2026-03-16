"""
Protobuf Messaging Infrastructure

Provides protobuf message definitions and mapping utilities.
"""

from .mapper import ProtobufMapper, mapper

__all__ = [
    "ProtobufMapper",
    "mapper",
]
