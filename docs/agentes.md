# Agentes de incidentes: investigador y reparador

Cuando la ingesta deja un incidente de contenido en `leip_incidente`, este módulo lo investiga, propone una reparación y espera la aprobación humana. Los agentes A y B no cambian: siguen siendo llamadas acotadas sin herramientas, controladas por código.

El diseño completo está en [arquitectura_general.md](arquitectura_general.md) y [modulo_extraccion_validacion.md](modulo_extraccion_validacion.md).

- **LangChain** (`create_agent`): cada agente es un loop de modelo y herramientas con salida estructurada (`Diagnostico` o `Propuesta`).
- **LangGraph**: el flujo del incidente es un grafo con un `interrupt` para la revisión humana. El estado se guarda en PostgreSQL con `thread_id = run_id`, así que la aprobación puede llegar días después.
- **LangSmith**: con `LANGSMITH_TRACING=true` se trazan el grafo, cada agente y cada llamada a herramientas, sin código extra.
  Las trazas van a la dirección `leip-agents` en el entorno `local` (`LANGSMITH_AGENT_ID` y `LANGSMITH_AGENT_ENVIRONMENT`). No uses `LANGSMITH_PROJECT` al mismo tiempo: el SDK deja de trazar.
  La ingesta también se traza: cada `ejecutar` es una corrida `ingesta` con A y B anidados (`@traceable` en `leip_ingesta`). Las entradas se filtran para que no salgan API keys ni el DSN.

```mermaid
flowchart TD
    I["investigar"] -->|"reejecutar"| X["encolar reejecución"]
    I -->|"reparar"| R["reparar"]
    I -->|"asistencia"| H{{"revisión humana (interrupt)"}}
    R --> H
    H -->|"aprobar"| A["activar versión y reejecutar"]
    H -->|"pedir_cambios"| R
    H -->|"rechazar"| C["cerrar"]
```

## Límites

- Los agentes solo tienen las herramientas de [herramientas.py](../src/leip_agentes/herramientas.py). Ninguna activa versiones ni aprueba datos.
- El reparador escribe borradores y los prueba aislados. Activar y reejecutar lo hacen `Operaciones`, en código, solo después de `aprobar`.
- La aprobación autoriza el cambio, no los datos: la reejecución vuelve a pasar por la validación.
- `pedir_cambios` vuelve al reparador hasta `MAX_RONDAS` (3). Después se cierra.

## Uso

Instalá `pip install -e ".[agentes]"` y copiá `.env.example` como `.env`.

```python
from leip_agentes import (abrir_incidente, checkpointer_postgres, construir,
                          crear_investigador, crear_reparador, responder)

with checkpointer_postgres(dsn) as cp:
    grafo = construir(crear_investigador(), crear_reparador(), operaciones, checkpointer=cp)
    estado = abrir_incidente(grafo, incidente)  # queda en __interrupt__ esperando al panel
    responder(grafo, incidente["run_id"], {"accion": "aprobar", "usuario": "economista"})
```

## Pendiente

Este es el esqueleto. Las herramientas y `OperacionesPendientes` lanzan `NotImplementedError`. Falta implementarlas sobre `leip_tools`, `Almacen` y el registro, sumar Playwright para `revisar_sitio` y conectar el panel administrativo a `responder`.
