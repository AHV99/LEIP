"""Estado del flujo de incidentes y contratos de salida de los agentes."""

from typing import Literal, TypedDict

from pydantic import BaseModel, Field


class Diagnostico(BaseModel):
    """Informe del investigador."""

    causa_probable: str
    evidencia: list[str] = Field(description="Referencias concretas: blob, página, celda, URL o regla")
    incertidumbres: list[str]
    impacto: str = Field(description="Fuentes, piezas o períodos afectados")
    recomendacion: Literal["reparar", "reejecutar", "asistencia"]


class Propuesta(BaseModel):
    """Informe del reparador. La configuración queda en el borrador, nunca activa."""

    borrador: str = Field(description="ID del borrador de versión escrito con escribir_borrador")
    cambios: str = Field(description="Qué cambió y por qué")
    evidencia: list[str]
    impacto: str
    pruebas: list[str] = Field(description="Resultados de probar_borrador, incluidas ediciones que ya pasaban")
    verificacion: list[str] = Field(description="Pasos para verificarlo en la fuente")
    limitaciones: list[str]


class Decision(TypedDict, total=False):
    """Lo que devuelve el panel administrativo al retomar el flujo."""

    accion: Literal["aprobar", "rechazar", "pedir_cambios"]
    usuario: str
    comentario: str


class EstadoIncidente(TypedDict, total=False):
    incidente: dict  # fila de leip_incidente: run_id, destino, detalle
    diagnostico: dict
    propuesta: dict
    decision: Decision
    rondas: int  # propuestas del reparador en este incidente
    resultado: str
