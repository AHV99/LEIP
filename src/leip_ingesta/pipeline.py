"""Punto de entrada de la ingesta automática PDF/HTML."""

import contextvars
import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from tempfile import TemporaryDirectory
from uuid import uuid4

from leip_tools import ReadError, TechnicalError, ToolError
from pdfminer.pdfparser import PDFSyntaxError

from .agentes import CONTRATO, VERSION, ErrorModelo, traceable
from .extraccion import extraer
from .validacion import Rechazo, comparar, esperado, validar


# Solo el ID de la fuente: los agentes llevan API keys y el almacén el DSN.
@traceable(run_type="chain", name="ingesta",
           process_inputs=lambda e: {"fuente": e["registro"]["fuente"]})
def ejecutar(registro, agente_a, agente_b, almacen):
    """Fija la versión activa, ejecuta la fuente y registra el resultado."""
    registro = deepcopy(registro)
    fuente = registro["fuente"]["id"]
    version = registro["fuente"]["version_activa"]
    config = registro["versiones"][str(version)]
    if config["interpretacion"] != "agentes":
        raise ValueError("La fuente debe usar la interpretación con agentes")
    ejecucion = {
        "run_id": uuid4().hex, "fuente": fuente, "version_fuente": version,
        "version_contrato": VERSION, "version_agentes": VERSION, "procedencia": "automatica",
        "modelos": {"A": agente_a.modelo, "B": agente_b.modelo},
    }
    intentos = []
    with TemporaryDirectory(prefix="leip-") as directorio:
        for numero in (1, 2):
            intento = {"intento": numero, "originales": [], "interpretaciones": []}
            intentos.append(intento)

            def guardar(archivo, respuesta, _numero):
                original = almacen.original(ejecucion, numero, archivo, respuesta)
                intento["originales"].append(original)
                return original

            try:
                publicaciones = extraer(config, registro["politica_sitio"], directorio, guardar, numero)
                lotes = _interpretar(publicaciones, config, ejecucion, agente_a, agente_b, intento)
            except Rechazo as exc:
                intento.update(etapa=exc.etapa, detalle=exc.detalle)
            except TechnicalError as exc:
                status = exc.details.get("status")
                intento.update(etapa="extraccion", detalle=str(exc),
                               status=status, tecnico=status not in (401, 403, 404, 410))
            except (ToolError, ReadError, PDFSyntaxError, UnicodeError) as exc:
                intento.update(etapa="extraccion", detalle=str(exc))
            else:
                return almacen.validado(ejecucion, lotes, intentos)
    return almacen.incidente({
        **ejecucion, "estado": "pendiente", "destino": (
            "ingenieria" if intentos[-1].get("tecnico") else "investigador"
        ), "etapa": intentos[-1]["etapa"], "intentos": intentos,
    })


def _interpretar(publicaciones, config, ejecucion, a, b, intento):
    piezas = set(config.get("piezas") or ["principal"])
    recibidas = {}
    for publicacion in publicaciones:
        edicion, pieza = publicacion["edicion"], publicacion["pieza"]
        por_edicion = recibidas.setdefault(edicion, set())
        if pieza in por_edicion:
            raise Rechazo("nivel_2", {"edicion": edicion, "pieza_duplicada": pieza})
        por_edicion.add(pieza)
    lotes = {}
    for publicacion in publicaciones:
        edicion, pieza = publicacion["edicion"], publicacion["pieza"]
        atributos = {**config.get("atributos_dominio", {}), **publicacion["atributos"]}
        requeridos = esperado(config["esperado"], edicion, pieza, atributos)
        contenido = publicacion["fragmentos"]
        contexto = {k: v for k, v in publicacion.items() if k not in ("fragmentos", "original")}
        definicion = [{"edicion": k[0], "variable": k[1], "horizonte": k[2],
                       "estadistico": k[3], "unidad": unidad} for k, unidad in requeridos.items()]
        paquete = json.dumps({
            "contexto": {**ejecucion, **contexto},
            "contenido": contenido,
            "definicion": definicion,
            "contrato_salida": CONTRATO,
        }, ensure_ascii=False)
        evidencia = {"edicion": edicion, "pieza": pieza, "original": publicacion["original"],
                     "esperado": definicion, "salidas": {}}
        intento["interpretaciones"].append(evidencia)
        errores = {}
        with ThreadPoolExecutor(max_workers=2) as pool:
            # Copiar el contexto deja A y B dentro de la traza de la ingesta.
            tareas = {nombre: pool.submit(contextvars.copy_context().run, agente.interpretar, paquete)
                      for nombre, agente in (("A", a), ("B", b))}
            for nombre, tarea in tareas.items():
                try:
                    evidencia["salidas"][nombre] = tarea.result()
                except ErrorModelo as exc:
                    errores[nombre] = str(exc)
        if errores:
            raise Rechazo("interpretacion", errores)
        datos = comparar(evidencia["salidas"]["A"], evidencia["salidas"]["B"], contenido)
        if recibidas[edicion] != piezas:
            raise Rechazo("nivel_2", {"edicion": edicion, "piezas_faltantes": sorted(piezas - recibidas[edicion])})
        validar(datos, requeridos, config.get("validacion", {}).get("controles", []))
        lote = lotes.setdefault(edicion, {})
        for k in requeridos:
            if k in lote:
                raise Rechazo("nivel_2", {"clave_repetida_entre_piezas": k})
            dato = datos[k]
            lote[k] = {**dato, "pieza": pieza, "original": publicacion["original"],
                       "referencia": contenido[dato["referencia"]]["origen"]}
    return {edicion: [lote[k] for k in sorted(lote)] for edicion, lote in sorted(lotes.items())}
