import json
from threading import Barrier

import pytest

from leip_ingesta import Claude, OpenAI, ejecutar
from leip_ingesta.agentes import CONTRATO, ErrorModelo


class AgentePrueba:
    def __init__(self, modelo, barrera, valor="4.70", estado="dato",
                 edicion="2026-09", literal="4,7"):
        self.modelo = modelo
        self.barrera = barrera
        self.valor = valor
        self.estado = estado
        self.edicion = edicion
        self.literal = literal
        self.paquetes = []

    def interpretar(self, paquete):
        self.paquetes.append(paquete)
        self.barrera.wait(timeout=5)
        contenido = json.loads(paquete)["contenido"]
        referencia = next(k for k, v in contenido.items() if self.literal in v["texto"])
        return {"datos": [{
            "clave": {"variable": "inflacion", "horizonte": "12m", "estadistico": "mediana"},
            "edicion": self.edicion, "unidad": "pct", "valor": self.valor,
            "valor_original": self.literal, "referencia": referencia, "estado": self.estado,
        }]}


class AlmacenPrueba:
    def __init__(self):
        self.originales = []
        self.lotes = None
        self.pendientes = []

    def original(self, ejecucion, intento, archivo, respuesta):
        self.originales.append(archivo.read_bytes())
        return {"sha256": respuesta.file.sha256, "url": respuesta.final_url}

    def validado(self, ejecucion, lotes, intentos):
        self.lotes = lotes
        return {**ejecucion, "estado": "validada"}

    def incidente(self, incidente):
        self.pendientes.append(incidente)
        return incidente


@pytest.fixture
def registro(server):
    return {
        "fuente": {"id": "BCU_PRUEBA", "version_activa": 2},
        "politica_sitio": {"dominios": ["127.0.0.1"]},
        "versiones": {"2": {
            "entrada": f"{server}/bcu/listado",
            "interpretacion": "agentes",
            "publicacion": {"edicion": {"campo": "$enlace.metadata.edicion"}},
            "flujo": [
                {"herramienta": "http_request", "config": {"method": "POST", "data": {"libraryName": "Docs"}}},
                {"herramienta": "extract_links", "config": {
                    "filters": [{"on": "text", "contains": "monitor"}],
                    "metadata": {"edicion": {"from": "text", "type": "date",
                                             "pattern": r"(?P<month>Setiembre)\s+(?P<year>2026)"}},
                }},
                {"herramienta": "http_request"},
                {"herramienta": "read_table", "config": {"sections": ["Inflación"]}},
            ],
            "esperado": {"inflacion": {"unidad": "pct", "horizontes": ["12m"], "estadisticos": ["mediana"]}},
            "validacion": {"controles": [{"variable": "inflacion", "minimo": "0", "maximo": "10"}]},
        }},
    }


@pytest.mark.parametrize(("valor_b", "estado", "etapa"), [
    ("4.7", "dato", None),
    ("4.71", "dato", "nivel_1"),
    (None, "ambiguo", "nivel_2"),
])
def test_pipeline_ab(registro, valor_b, estado, etapa):
    barrera = Barrier(2)
    a = AgentePrueba("A", barrera, None if estado == "ambiguo" else "4.70", estado)
    b = AgentePrueba("B", barrera, valor_b, estado)
    almacen = AlmacenPrueba()
    resultado = ejecutar(registro, a, b, almacen)
    assert a.paquetes == b.paquetes
    assert resultado["version_fuente"] == 2
    if etapa is None:
        assert resultado["estado"] == "validada"
        assert len(a.paquetes) == 1
        dato = almacen.lotes["2026-09"][0]
        assert dato["valor"] == "4.70"
        assert dato["referencia"]["table"] == 1
    else:
        assert len(a.paquetes) == 2
        assert resultado["destino"] == "investigador"
        assert [i["etapa"] for i in resultado["intentos"]] == [etapa, etapa]
        assert len(almacen.pendientes) == 1
        assert almacen.lotes is None


def test_edicion_ilegible_nunca_es_sin_novedad(registro):
    registro["versiones"]["2"]["publicacion"]["edicion"] = {"patron": "(2099-12)"}
    barrera = Barrier(2)
    a, b = AgentePrueba("A", barrera), AgentePrueba("B", barrera)
    almacen = AlmacenPrueba()
    resultado = ejecutar(registro, a, b, almacen)
    assert resultado["etapa"] == "extraccion"
    assert len(almacen.originales) == 4
    assert not a.paquetes and not b.paquetes


def test_pdf_con_dos_listados_y_procedencia(server, registro):
    config = registro["versiones"]["2"]
    config.update(entrada=f"{server}/py/historico", flujo=[
        {"herramienta": "http_request"},
        {"herramienta": "extract_links", "config": {
            "item_selector": "article.edicion", "link_selector": "a:-soup-contains('Ver más')",
            "metadata": {"edicion": {"selector": "h3", "type": "date",
                                     "pattern": r"(?P<month>Octubre)\s+(?P<year>2026)"}},
        }},
        {"herramienta": "http_request"},
        {"herramienta": "extract_links", "config": {
            "filters": [{"on": "text", "equals": "Informe"}, {"on": "url", "extension": ".pdf"}],
        }},
        {"herramienta": "http_request"},
        {"herramienta": "read_pdf"},
    ])
    config["publicacion"]["edicion"] = {"campo": "$atributos.edicion"}
    barrera = Barrier(2)
    a, b = (AgentePrueba(nombre, barrera, edicion="2026-10", literal="4.70") for nombre in ("A", "B"))
    almacen = AlmacenPrueba()
    assert ejecutar(registro, a, b, almacen)["estado"] == "validada"
    dato = almacen.lotes["2026-10"][0]
    assert dato["referencia"]["page"] == 1
    assert len(almacen.originales) == 3
    assert almacen.originales[-1].startswith(b"%PDF")


def test_acuerdo_fuera_del_rango_del_registro(registro):
    barrera = Barrier(2)
    a, b = (AgentePrueba(nombre, barrera, valor="14.7") for nombre in ("A", "B"))
    almacen = AlmacenPrueba()
    resultado = ejecutar(registro, a, b, almacen)
    assert resultado["etapa"] == "nivel_2"
    assert resultado["intentos"][-1]["detalle"][0]["regla"]["maximo"] == "10"
    assert almacen.lotes is None


def test_claude_y_openai_usan_el_mismo_paquete_y_contrato(monkeypatch):
    from leip_ingesta import agentes

    llamadas = {}
    paquete = '{"contenido": "4,7"}'
    datos = '{"datos": []}'

    def solicitar(proveedor, url, cabeceras, contenido, timeout):
        llamadas[proveedor] = (url, cabeceras, contenido)
        if proveedor == "Claude":
            return {"stop_reason": "end_turn", "content": [{"type": "text", "text": datos}]}
        return {"status": "completed", "output": [
            {"type": "reasoning"},
            {"type": "message", "content": [{"type": "output_text", "text": datos}]},
        ]}

    monkeypatch.setattr(agentes, "_solicitar", solicitar)
    assert Claude("haiku", "clave-a").interpretar(paquete) == {"datos": []}
    assert OpenAI("mini", "clave-b").interpretar(paquete) == {"datos": []}
    url_a, cabeceras_a, a = llamadas["Claude"]
    url_b, cabeceras_b, b = llamadas["OpenAI"]
    assert url_a == "https://api.anthropic.com/v1/messages"
    assert url_b == "https://api.openai.com/v1/responses"
    assert cabeceras_a["x-api-key"] == "clave-a"
    assert cabeceras_b == {"Authorization": "Bearer clave-b"}
    assert a["messages"] == b["input"] == [{"role": "user", "content": paquete}]
    assert a["output_config"]["format"]["schema"] == b["text"]["format"]["schema"] == CONTRATO
    assert b["text"]["format"]["strict"] is True
    assert b["store"] is False
    assert "tools" not in a and "tools" not in b


@pytest.mark.parametrize("respuesta", [
    {"status": "incomplete", "output": []},
    {"status": "completed", "output": [
        {"type": "message", "content": [{"type": "refusal", "refusal": "rechazado"}]},
    ]},
])
def test_openai_reporta_falla_de_modelo(monkeypatch, respuesta):
    from leip_ingesta import agentes

    monkeypatch.setattr(agentes, "_solicitar", lambda *args: respuesta)
    with pytest.raises(ErrorModelo, match="OpenAI"):
        OpenAI("mini", "clave-b").interpretar("{}")
