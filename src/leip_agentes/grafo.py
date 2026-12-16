"""Flujo de un incidente de contenido con LangGraph.

investigar → (reejecutar | reparar | revisión humana)
reparar → revisión humana → (activar | reparar de nuevo | cerrar)

La revisión humana es un interrupt: el grafo queda guardado en el checkpointer
con thread_id = run_id del incidente y el panel lo retoma con
Command(resume=Decision).
"""

import json
from contextlib import contextmanager
from typing import Protocol

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from .estado import EstadoIncidente

MAX_RONDAS = 3


class Operaciones(Protocol):
    """Acciones sobre producción. Las ejecuta código, nunca un agente."""

    def activar_version(self, fuente: str, borrador: str, decision: dict) -> int: ...

    def encolar_reejecucion(self, fuente: str, origen: str) -> str: ...


class OperacionesPendientes:
    def activar_version(self, fuente, borrador, decision):
        raise NotImplementedError("activar_version")

    def encolar_reejecucion(self, fuente, origen):
        raise NotImplementedError("encolar_reejecucion")


def _fuente(estado):
    return estado["incidente"]["detalle"]["fuente"]


def construir(investigador, reparador, operaciones: Operaciones = OperacionesPendientes(),
              checkpointer=None):
    """investigador y reparador: agentes de agentes.py o cualquier objeto con invoke()."""

    def investigar(estado):
        respuesta = investigador.invoke({"messages": [{"role": "user", "content": json.dumps(
            {"incidente": estado["incidente"]}, ensure_ascii=False, default=str)}]})
        return {"diagnostico": respuesta["structured_response"].model_dump(), "rondas": 0}

    def reparar(estado):
        pedido = {"incidente": estado["incidente"], "diagnostico": estado["diagnostico"]}
        if estado.get("decision", {}).get("accion") == "pedir_cambios":
            pedido["propuesta_anterior"] = estado.get("propuesta")
            pedido["comentario_revisor"] = estado["decision"].get("comentario", "")
        respuesta = reparador.invoke({"messages": [{"role": "user", "content": json.dumps(
            pedido, ensure_ascii=False, default=str)}]})
        return {"propuesta": respuesta["structured_response"].model_dump(),
                "rondas": estado.get("rondas", 0) + 1}

    def revision_humana(estado):
        decision = interrupt({
            "run_id": estado["incidente"]["run_id"],
            "diagnostico": estado["diagnostico"],
            "propuesta": estado.get("propuesta"),
            "rondas": estado.get("rondas", 0),
        })
        if decision.get("accion") == "aprobar" and not estado.get("propuesta"):
            raise ValueError("No hay propuesta para aprobar")
        return {"decision": decision}

    def reejecutar(estado):
        operaciones.encolar_reejecucion(_fuente(estado), estado["incidente"]["run_id"])
        return {"resultado": "reejecucion_solicitada"}

    def activar(estado):
        # La aprobación autoriza el cambio, no los datos: la reejecución vuelve a validar.
        fuente = _fuente(estado)
        operaciones.activar_version(fuente, estado["propuesta"]["borrador"], estado["decision"])
        operaciones.encolar_reejecucion(fuente, estado["incidente"]["run_id"])
        return {"resultado": "version_activada"}

    def cerrar(estado):
        return {"resultado": "rechazado"}

    def tras_investigar(estado):
        return {"reparar": "reparar", "reejecutar": "reejecutar",
                "asistencia": "revision_humana"}[estado["diagnostico"]["recomendacion"]]

    def tras_revision(estado):
        accion = estado["decision"].get("accion")
        if accion == "aprobar":
            return "activar"
        if accion == "pedir_cambios" and estado.get("rondas", 0) < MAX_RONDAS:
            return "reparar"
        return "cerrar"

    grafo = StateGraph(EstadoIncidente)
    for nodo in (investigar, reparar, revision_humana, reejecutar, activar, cerrar):
        grafo.add_node(nodo.__name__, nodo)
    grafo.add_edge(START, "investigar")
    grafo.add_conditional_edges("investigar", tras_investigar,
                                ["reparar", "reejecutar", "revision_humana"])
    grafo.add_edge("reparar", "revision_humana")
    grafo.add_conditional_edges("revision_humana", tras_revision, ["activar", "reparar", "cerrar"])
    for nodo in ("reejecutar", "activar", "cerrar"):
        grafo.add_edge(nodo, END)
    return grafo.compile(checkpointer=checkpointer, name="incidente")


def configuracion(run_id):
    return {"configurable": {"thread_id": run_id}, "run_name": f"incidente {run_id}",
            "metadata": {"run_id": run_id}}


def abrir_incidente(grafo, incidente):
    """Arranca el flujo; devuelve el estado, con __interrupt__ si espera al panel."""
    return grafo.invoke({"incidente": incidente}, configuracion(incidente["run_id"]))


def responder(grafo, run_id, decision):
    """Retoma el flujo con la decisión del panel administrativo."""
    return grafo.invoke(Command(resume=decision), configuracion(run_id))


@contextmanager
def checkpointer_postgres(dsn):
    """Guarda el estado de los incidentes en el mismo PostgreSQL de LEIP."""
    from langgraph.checkpoint.postgres import PostgresSaver

    with PostgresSaver.from_conn_string(dsn) as checkpointer:
        checkpointer.setup()
        yield checkpointer
