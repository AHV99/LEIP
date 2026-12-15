"""Flujo de incidentes con agentes simulados: sin modelos ni base."""

import pytest

pytest.importorskip("langgraph")

from langgraph.checkpoint.memory import InMemorySaver

from leip_agentes import Diagnostico, Propuesta, abrir_incidente, construir, responder
from leip_agentes import herramientas
from leip_agentes.agentes import crear_investigador, crear_reparador

INCIDENTE = {"run_id": "r1", "destino": "investigador",
             "detalle": {"fuente": "URY_BCU_MONITOR", "etapa": "nivel_1"}}


class Fijo:
    """Devuelve respuestas predefinidas y guarda lo que recibió."""

    def __init__(self, *respuestas):
        self.respuestas = list(respuestas)
        self.pedidos = []

    def invoke(self, entrada):
        self.pedidos.append(entrada["messages"][0]["content"])
        return {"structured_response": self.respuestas.pop(0)}


class Registro:
    def __init__(self):
        self.llamadas = []

    def activar_version(self, fuente, borrador, decision):
        self.llamadas.append(("activar", fuente, borrador, decision["usuario"]))
        return 2

    def encolar_reejecucion(self, fuente, origen):
        self.llamadas.append(("reejecutar", fuente, origen))
        return "r2"


def diagnostico(recomendacion):
    return Diagnostico(causa_probable="cambió el cuadro", evidencia=["p1"], incertidumbres=[],
                       impacto="setiembre 2026", recomendacion=recomendacion)


def propuesta(borrador):
    return Propuesta(borrador=borrador, cambios="nuevo selector", evidencia=["p1"], impacto="solo BCU",
                     pruebas=["2026-08 ok", "2026-09 ok"], verificacion=["abrir el cuadro 2"],
                     limitaciones=[])


def grafo(investigador, reparador, operaciones):
    return construir(investigador, reparador, operaciones, checkpointer=InMemorySaver())


def test_reparacion_aprobada_activa_y_reejecuta():
    ops = Registro()
    g = grafo(Fijo(diagnostico("reparar")), Fijo(propuesta("b1")), ops)

    pausa = abrir_incidente(g, INCIDENTE)
    assert pausa["__interrupt__"][0].value["propuesta"]["borrador"] == "b1"
    assert ops.llamadas == []  # nada se toca sin aprobación

    final = responder(g, "r1", {"accion": "aprobar", "usuario": "economista"})
    assert final["resultado"] == "version_activada"
    assert ops.llamadas == [("activar", "URY_BCU_MONITOR", "b1", "economista"),
                            ("reejecutar", "URY_BCU_MONITOR", "r1")]


def test_pedir_cambios_vuelve_al_reparador_con_el_comentario():
    reparador = Fijo(propuesta("b1"), propuesta("b2"))
    ops = Registro()
    g = grafo(Fijo(diagnostico("reparar")), reparador, ops)

    abrir_incidente(g, INCIDENTE)
    pausa = responder(g, "r1", {"accion": "pedir_cambios", "usuario": "e", "comentario": "probá agosto"})
    assert pausa["__interrupt__"][0].value["propuesta"]["borrador"] == "b2"
    assert "probá agosto" in reparador.pedidos[1]

    final = responder(g, "r1", {"accion": "rechazar", "usuario": "e"})
    assert final["resultado"] == "rechazado"
    assert ops.llamadas == []


def test_causa_transitoria_solo_reejecuta():
    ops = Registro()
    final = abrir_incidente(grafo(Fijo(diagnostico("reejecutar")), Fijo(), ops), INCIDENTE)
    assert final["resultado"] == "reejecucion_solicitada"
    assert ops.llamadas == [("reejecutar", "URY_BCU_MONITOR", "r1")]


def test_asistencia_sin_propuesta_no_se_puede_aprobar():
    g = grafo(Fijo(diagnostico("asistencia")), Fijo(), Registro())
    assert abrir_incidente(g, INCIDENTE)["__interrupt__"][0].value["propuesta"] is None
    with pytest.raises(ValueError):
        responder(g, "r1", {"accion": "aprobar", "usuario": "e"})


def test_los_agentes_reales_se_construyen_con_sus_herramientas():
    from langchain_core.language_models.fake_chat_models import GenericFakeChatModel

    modelo = GenericFakeChatModel(messages=iter([]))
    for crear, tools in ((crear_investigador, herramientas.INVESTIGADOR),
                         (crear_reparador, herramientas.REPARADOR)):
        agente = crear(modelo)
        assert set(agente.get_graph().nodes) >= {"model", "tools"}
        assert {t.name for t in tools} <= set(agente.nodes["tools"].bound.tools_by_name)
    assert "escribir_borrador" not in {t.name for t in herramientas.INVESTIGADOR}
