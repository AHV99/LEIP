"""Ejecución de los pasos HTTP, enlaces y lectura configurados en la fuente."""

import re
import time
from dataclasses import asdict
from email.message import Message
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from leip_tools import extract_links, http_request, new_session, read_html, read_pdf

from .validacion import Rechazo, edicion_iso


def fragmentos(lectura):
    """Conserva referencias del lector y da a los modelos identificadores cortos."""
    elementos = []
    for pagina in lectura.get("pages", []):
        for numero, linea in enumerate(pagina["text"].splitlines(), 1):
            if linea.strip():
                elementos.append({"texto": linea, "origen": {
                    "source": lectura["source"], "page": pagina["number"], "line": numero}})
    tablas = lectura.get("tables", []) + [
        tabla for pagina in lectura.get("pages", []) for tabla in pagina["tables"]
    ]
    celdas = set()
    for tabla in tablas:
        for fila in tabla["rows"]:
            for celda in fila:
                if celda is None or celda["value"] is None:
                    continue
                ref = celda["ref"]
                identidad = tuple(ref.get(k) for k in ("page", "table", "row", "column"))
                if identidad not in celdas:
                    celdas.add(identidad)
                    elementos.append({"texto": str(celda["value"]), "origen": ref,
                                      "seccion": tabla.get("section")})
    return {str(i): item for i, item in enumerate(elementos, 1)}


def extraer(config, politica, directorio, guardar, intento):
    def verificar_url(url):
        partes = urlsplit(url)
        if (partes.scheme not in ("http", "https") or partes.hostname not in politica["dominios"]
                or partes.username is not None or partes.password is not None):
            raise Rechazo("extraccion", "URL fuera de la política del sitio")

    def verificar_redirect(respuesta, *args, **kwargs):
        if respuesta.is_redirect:
            verificar_url(urljoin(respuesta.url, respuesta.headers["Location"]))

    def campo(valor, anterior):
        if isinstance(valor, str) and valor.startswith("$"):
            for llave in valor[1:].split("."):
                anterior = anterior[llave]
            return anterior
        if isinstance(valor, dict):
            return {k: campo(v, anterior) for k, v in valor.items()}
        if isinstance(valor, list):
            return [campo(v, anterior) for v in valor]
        return valor

    piezas = config.get("piezas") or {"principal": {}}
    contextos = [{"pieza": pieza, "parametros": parametros, "url": config["entrada"], "atributos": {}}
                 for pieza, parametros in piezas.items()]
    publicaciones = []
    ultima_consulta = None
    with new_session() as sesion:
        sesion.hooks["response"].append(verificar_redirect)
        for paso in config["flujo"]:
            siguientes = []
            for ctx in contextos:
                herramienta = paso["herramienta"]
                opciones = campo(paso.get("config", {}), ctx)
                if herramienta == "http_request":
                    url = opciones.pop("url", ctx["url"])
                    verificar_url(url)
                    if ultima_consulta is not None:
                        time.sleep(max(0, politica.get("pausa_segundos", 0)
                                       - (time.monotonic() - ultima_consulta)))
                    try:
                        respuesta = http_request(
                            url, session=sesion, save="always", temp_dir=directorio, retries=0,
                            timeout=politica.get("timeout_segundos", 30), **opciones,
                        )
                    finally:
                        ultima_consulta = time.monotonic()
                    archivo = Path(respuesta.file.path)
                    evidencia = guardar(archivo, respuesta, intento)
                    siguientes.append({**ctx, "url": respuesta.final_url,
                                       "respuesta": respuesta, "archivo": archivo,
                                       "evidencia": evidencia})
                elif herramienta == "extract_links":
                    respuesta = ctx["respuesta"]
                    contenido = ctx["archivo"].read_bytes()
                    encoding = opciones.pop("encoding", None) or _encoding(respuesta)
                    if encoding:
                        contenido = contenido.decode(encoding)
                    for enlace in extract_links(contenido, ctx["url"], opciones,
                                                content_type=respuesta.content_type):
                        siguientes.append({**ctx, "url": enlace.url, "enlace": asdict(enlace),
                                           "atributos": {**ctx["atributos"], **enlace.metadata}})
                elif herramienta in ("read_pdf", "read_table"):
                    respuesta = ctx["respuesta"]
                    if herramienta == "read_pdf":
                        if "regions" in opciones:
                            opciones["regions"] = {int(k): v for k, v in opciones["regions"].items()}
                        lectura = read_pdf(ctx["archivo"], source=respuesta.final_url, **opciones)
                    else:
                        opciones.setdefault("encoding", _encoding(respuesta) or "utf-8")
                        lectura = read_html(ctx["archivo"], source=respuesta.final_url, **opciones)
                    contenido = fragmentos(lectura)
                    texto = "\n".join(item["texto"] for item in contenido.values())
                    validacion = config.get("validacion", {})
                    marcador = validacion.get("marcador_respuesta")
                    if (not texto or marcador and not re.search(marcador, texto)
                            or any(re.search(p, texto) for p in validacion.get("errores_conocidos", []))):
                        raise Rechazo("extraccion", {"regla": "respuesta inválida", "url": ctx["url"]})
                    regla_edicion = config["publicacion"]["edicion"]
                    if "campo" in regla_edicion:
                        try:
                            edicion = campo(regla_edicion["campo"], ctx)
                        except KeyError:
                            edicion = None
                    else:
                        coincidencia = re.search(regla_edicion["patron"], texto)
                        edicion = coincidencia.group(1) if coincidencia else None
                    publicaciones.append({
                        "edicion": edicion_iso(edicion), "pieza": ctx["pieza"],
                        "url_final": respuesta.final_url, "fecha_consulta": respuesta.fetched_at,
                        "original": ctx["evidencia"], "fragmentos": contenido,
                        "atributos": ctx["atributos"],
                    })
                else:
                    raise ValueError(f"Herramienta no soportada en la ruta A/B: {herramienta}")
            contextos = siguientes
    if not publicaciones:
        raise Rechazo("extraccion", "El flujo no produjo publicaciones legibles")
    return publicaciones


def _encoding(respuesta):
    cabeceras = Message()
    for k, v in respuesta.headers.items():
        if k.lower() == "content-type":
            cabeceras[k] = v
    return respuesta.encoding or cabeceras.get_content_charset()
