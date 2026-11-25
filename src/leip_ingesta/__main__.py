"""Ejecuta una fuente versionada en PostgreSQL."""

import argparse
import json
import os

from .agentes import Claude, MODELO_CLAUDE, MODELO_OPENAI, OpenAI
from .almacen import Almacen, cargar_registro
from .pipeline import ejecutar


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fuente", help="ID de la fuente activa")
    args = parser.parse_args()

    from azure.identity import DefaultAzureCredential
    from azure.storage.blob import ContainerClient

    dsn = os.environ["LEIP_POSTGRES_DSN"]
    agente_a = Claude(os.environ.get("LEIP_MODELO_A", MODELO_CLAUDE), os.environ["ANTHROPIC_API_KEY"])
    agente_b = OpenAI(os.environ.get("LEIP_MODELO_B", MODELO_OPENAI), os.environ["OPENAI_API_KEY"])
    registro = cargar_registro(dsn, args.fuente)
    with DefaultAzureCredential() as credencial, ContainerClient.from_container_url(
        os.environ["LEIP_CONTENEDOR_BLOB"], credential=credencial,
    ) as contenedor:
        resultado = ejecutar(registro, agente_a, agente_b, Almacen(dsn, contenedor))
    resumen = {k: resultado[k] for k in ("run_id", "fuente", "estado", "ediciones", "destino")
               if k in resultado}
    print(json.dumps(resumen, ensure_ascii=False))
    return 1 if resultado["estado"] == "pendiente" else 0


if __name__ == "__main__":
    raise SystemExit(main())
