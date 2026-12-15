"""Ingesta de publicaciones PDF y HTML con validación A/B."""

from .agentes import Claude, OpenAI
from .pipeline import ejecutar

__all__ = ["Claude", "OpenAI", "ejecutar"]
