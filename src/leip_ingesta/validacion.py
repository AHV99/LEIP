"""Validación determinística de los dos intérpretes y del registro fijado."""

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from itertools import product


DIMENSIONES = ("variable", "horizonte", "estadistico")
CAMPOS = {"clave", "edicion", "unidad", "valor", "valor_original", "referencia", "estado"}


class Rechazo(ValueError):
    def __init__(self, etapa, detalle):
        self.etapa = etapa
        self.detalle = detalle
        super().__init__(str(detalle))


def clave(dato):
    return tuple(dato["clave"][campo] for campo in DIMENSIONES)


def decimal(texto):
    if not isinstance(texto, str) or not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", texto):
        raise ValueError("Se esperaba un decimal en formato canónico")
    return Decimal(texto)


def salida(respuesta, fragmentos):
    if (not isinstance(respuesta, dict) or set(respuesta) != {"datos"}
            or not isinstance(respuesta["datos"], list) or not respuesta["datos"]):
        raise ValueError("Se esperaba una lista no vacía en datos")
    datos = {}
    for dato in respuesta["datos"]:
        if not isinstance(dato, dict) or set(dato) != CAMPOS:
            raise ValueError("Campos del dato inválidos")
        dimensiones = dato["clave"]
        if not isinstance(dimensiones, dict) or set(dimensiones) != set(DIMENSIONES):
            raise ValueError("Dimensiones inválidas")
        if not all(isinstance(v, str) and v.strip() for v in
                   (*dimensiones.values(), dato["edicion"], dato["unidad"])):
            raise ValueError("Identidad del dato incompleta")
        estado, valor = dato["estado"], dato["valor"]
        ref, original = dato["referencia"], dato["valor_original"]
        if estado == "faltante":
            if any(v is not None for v in (valor, ref, original)):
                raise ValueError("Un faltante debe tener valor y evidencia nulos")
        elif estado in ("dato", "ambiguo"):
            if (not isinstance(ref, str) or ref not in fragmentos
                    or not isinstance(original, str) or not original.strip()
                    or original not in fragmentos[ref]["texto"]):
                raise ValueError(f"Evidencia inválida para {clave(dato)}")
            if estado == "dato":
                valor = format(decimal(valor), "f")
            elif valor is not None:
                raise ValueError("Un ambiguo debe tener valor nulo")
        else:
            raise ValueError("Estado inválido")
        identidad = (dato["edicion"], *clave(dato))
        if identidad in datos:
            raise ValueError(f"Dato duplicado: {identidad}")
        datos[identidad] = {**dato, "valor": valor}
    return datos


def comparar(a, b, fragmentos):
    respuestas = []
    errores = {}
    for agente, respuesta in (("A", a), ("B", b)):
        try:
            respuestas.append(salida(respuesta, fragmentos))
        except (ValueError, InvalidOperation) as exc:
            errores[agente] = str(exc)
    if errores:
        raise Rechazo("nivel_1", errores)
    a, b = respuestas
    diferencias = []
    for k in sorted(a.keys() | b.keys()):
        x, y = a.get(k), b.get(k)
        if (x is None or y is None or x["estado"] != y["estado"] or x["unidad"] != y["unidad"]
                or (x["estado"] == "dato" and Decimal(x["valor"]) != Decimal(y["valor"]))):
            diferencias.append({"clave": k, "A": x, "B": y})
    if diferencias:
        raise Rechazo("nivel_1", diferencias)
    return a


def aplica(regla, edicion, pieza, atributos):
    return (
        regla.get("desde", "") <= edicion <= regla.get("hasta", "9999")
        and ("meses" not in regla or int(edicion[5:7]) in regla["meses"])
        and ("piezas" not in regla or pieza in regla["piezas"])
        and all(atributos.get(k) == v for k, v in regla.get("atributos", {}).items())
    )


def esperado(registro, edicion, pieza, atributos):
    resultado = {}
    for variable, regla in registro.items():
        if not aplica(regla.get("vigencia", {}), edicion, pieza, atributos):
            continue
        for horizonte, estadistico in product(regla["horizontes"], regla["estadisticos"]):
            filtros = [
                r for r in regla.get("excepciones", [])
                if r.get("horizonte", horizonte) == horizonte
                and r.get("estadistico", estadistico) == estadistico
            ]
            if any(not aplica(r, edicion, pieza, atributos) for r in filtros):
                continue
            if any(r.get("horizonte", horizonte) == horizonte
                   and r.get("estadistico", estadistico) == estadistico
                   and aplica(r, edicion, pieza, atributos)
                   for r in regla.get("periodos_sin_dato", [])):
                continue
            resultado[(edicion, variable, horizonte, estadistico)] = regla["unidad"]
    return resultado


def edicion_iso(texto):
    if not isinstance(texto, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}(?:-[0-9]{2})?", texto):
        raise Rechazo("extraccion", "No se pudo leer una edición ISO")
    try:
        date.fromisoformat(texto + "-01" if len(texto) == 7 else texto)
    except ValueError as exc:
        raise Rechazo("extraccion", f"Edición inválida: {texto}") from exc
    return texto


def validar(datos, requeridos, controles):
    problemas = []
    for k, unidad in sorted(requeridos.items()):
        dato = datos.get(k)
        if dato is None or dato["estado"] != "dato" or dato["unidad"] != unidad:
            problemas.append({"clave": k, "esperado": unidad, "recibido": dato})
    for k in sorted(datos.keys() - requeridos.keys()):
        if datos[k]["estado"] != "faltante":
            problemas.append({"clave": k, "regla": "dato no esperado", "recibido": datos[k]})
    for control in controles:
        for k, dato in datos.items():
            edicion, variable, horizonte, estadistico = k
            if dato["estado"] != "dato" or any(
                control[campo] != valor for campo, valor in zip(DIMENSIONES, k[1:])
                if campo in control
            ):
                continue
            valor = Decimal(dato["valor"])
            if ("minimo" in control and valor < decimal(control["minimo"])
                    or "maximo" in control and valor > decimal(control["maximo"])
                    or control.get("entero") and valor != valor.to_integral_value()):
                problemas.append({"clave": k, "regla": control, "recibido": dato})
            if "menor_o_igual_a" in control:
                otro = datos.get((edicion, variable, horizonte, control["menor_o_igual_a"]))
                if otro is None or otro["estado"] != "dato" or valor > Decimal(otro["valor"]):
                    problemas.append({"clave": k, "regla": control, "recibido": dato})
    if not requeridos or problemas:
        raise Rechazo("nivel_2", problemas or "La edición no tiene datos esperados en el registro")
