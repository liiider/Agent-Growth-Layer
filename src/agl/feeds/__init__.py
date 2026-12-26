"""Read-only adapters for existing systems. Each source has one explicit scope."""

from .activity import dify, langfuse
from .base import Cursor, Item, Page, Reader
from .knowledge import mem0, ragflow

ADAPTERS = {"mem0": mem0, "ragflow": ragflow, "dify": dify, "langfuse": langfuse}

__all__ = ["ADAPTERS", "Cursor", "Item", "Page", "Reader"]
