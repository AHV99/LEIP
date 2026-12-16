# LEIP — LatAm Economic Intelligence Platform

Extracción, validación e investigación de datos de fuentes económicas oficiales de América Latina. Proyecto de grado de Ingeniería en Informática, UCU.

## Estructura

| Carpeta | Contenido |
|---|---|
| `src/leip_tools` | Herramientas de extracción: `http_request`, `extract_links` y lectores de PDF, HTML, CSV y Excel. |
| `src/leip_ingesta` | Ingesta PDF/HTML: extracción según el registro, agentes A y B, validación y almacenamiento. |
| `src/leip_agentes` | Incidentes: investigador y reparador con LangChain, flujo con LangGraph y revisión humana. |
| `config` | Esquema SQL, fuente de ejemplo del BCU y bancos de prueba. |
| `tests` | Pruebas. Las que descargan de bancos reales requieren `--live`, `--bcu` o `--docling`. |
| `docs` | Documentos de la carrera (`.tex`) y documentación técnica (`.md`). |

## Documentación técnica

- [Arquitectura general de agentes](docs/arquitectura_general.md)
- [Módulo de extracción, validación y recuperación](docs/modulo_extraccion_validacion.md)
- [Lectores](docs/lectores.md) · [Ingesta A/B](docs/ingesta_ab.md) · [Agentes de incidentes](docs/agentes.md)

## Puesta en marcha

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[test,ingesta,agentes]"
cp .env.example .env   # completá las claves
set -a; source .env; set +a
pytest
```
