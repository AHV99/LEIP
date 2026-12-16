"""Herramientas de los agentes de incidentes.

Placeholders: definen nombre, argumentos y descripción, que es lo que ve el
modelo. Ninguna puede tocar la versión activa ni aprobar datos.
"""

from langchain.tools import tool


@tool
def consultar_registro(fuente: str, version: int | None = None) -> dict:
    """Devuelve la política del sitio y la configuración de una versión de la fuente (la activa si no se indica)."""
    raise NotImplementedError("consultar_registro")


@tool
def consultar_ejecucion(run_id: str) -> dict:
    """Devuelve el detalle de una ejecución: intentos, originales, salidas de A y B y rechazo del validador."""
    raise NotImplementedError("consultar_ejecucion")


@tool
def historial_fuente(fuente: str, limite: int = 10) -> list[dict]:
    """Lista las últimas ejecuciones, ediciones e incidentes de la fuente."""
    raise NotImplementedError("historial_fuente")


@tool
def leer_original(blob: str) -> dict:
    """Lee un archivo original guardado en Blob con el lector que corresponde a su formato."""
    raise NotImplementedError("leer_original")


@tool
def reproducir_extraccion(fuente: str, version: int) -> dict:
    """Repite la extracción de una versión sin guardar datos. La consulta nueva puede diferir de la original."""
    raise NotImplementedError("reproducir_extraccion")


@tool
def revisar_sitio(url: str) -> dict:
    """Abre la página con un navegador (Playwright) dentro de los dominios de la política y devuelve texto y enlaces."""
    raise NotImplementedError("revisar_sitio")


@tool
def escribir_borrador(fuente: str, version_base: int, config_json: str) -> str:
    """Guarda una configuración candidata como borrador aislado y devuelve su ID. No la activa."""
    raise NotImplementedError("escribir_borrador")


@tool
def probar_borrador(borrador: str, ediciones: list[str]) -> dict:
    """Corre extracción, A/B y validación con el borrador, sin guardar en producción, para las ediciones indicadas."""
    raise NotImplementedError("probar_borrador")


INVESTIGADOR = [consultar_registro, consultar_ejecucion, historial_fuente,
                leer_original, reproducir_extraccion, revisar_sitio]
REPARADOR = [consultar_registro, consultar_ejecucion, leer_original,
             escribir_borrador, probar_borrador]
