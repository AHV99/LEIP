"""Persistencia de la ingesta en PostgreSQL y Azure Blob Storage."""

from decimal import Decimal

from .validacion import clave


class Almacen:
    def __init__(self, dsn, contenedor):
        self.dsn = dsn
        self.contenedor = contenedor

    def original(self, ejecucion, intento, archivo, respuesta):
        from azure.core.exceptions import ResourceExistsError

        sha = respuesta.file.sha256
        nombre = f"ingesta/{ejecucion['run_id']}/{intento}/{sha}"
        try:
            with archivo.open("rb") as original:
                self.contenedor.upload_blob(nombre, original, overwrite=False)
        except ResourceExistsError:
            pass  # la ruta de esta ejecución ya contiene estos mismos bytes
        return {"blob": nombre, "sha256": sha, "url": respuesta.final_url,
                "formato": respuesta.content_type, "fecha_consulta": respuesta.fetched_at,
                "nombre": respuesta.file.filename}

    def validado(self, ejecucion, lotes, intentos):
        import psycopg
        from psycopg.types.json import Jsonb

        fuente = ejecucion["fuente"]
        resultados = {}
        with psycopg.connect(self.dsn) as conexion:
            # Serializa revisiones de una fuente, incluso cuando aún no tiene filas.
            conexion.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (fuente,))
            for edicion, datos in lotes.items():
                anterior = conexion.execute(
                    "SELECT revision, datos FROM leip_edicion WHERE fuente = %s AND edicion = %s "
                    "ORDER BY revision DESC LIMIT 1", (fuente, edicion),
                ).fetchone()
                if anterior and _valores(anterior[1]) == _valores(datos):
                    resultados[edicion] = "sin_novedad"
                    continue
                revision = anterior[0] + 1 if anterior else 1
                conexion.execute(
                    "INSERT INTO leip_edicion (fuente, edicion, revision, run_id, datos) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (fuente, edicion, revision, ejecucion["run_id"], Jsonb(datos)),
                )
                resultados[edicion] = "revision" if anterior else "nueva"
            estado = "sin_novedad" if set(resultados.values()) == {"sin_novedad"} else "validada"
            resultado = {**ejecucion, "estado": estado, "ediciones": resultados, "intentos": intentos}
            conexion.execute("INSERT INTO leip_ejecucion VALUES (%s, %s)",
                             (ejecucion["run_id"], Jsonb(resultado)))
        return resultado

    def incidente(self, incidente):
        import psycopg
        from psycopg.types.json import Jsonb

        with psycopg.connect(self.dsn) as conexion:
            conexion.execute("INSERT INTO leip_ejecucion (run_id, detalle) VALUES (%s, %s)",
                             (incidente["run_id"], Jsonb(incidente)))
            conexion.execute("INSERT INTO leip_incidente (run_id, destino, detalle) VALUES (%s, %s, %s)",
                             (incidente["run_id"], incidente["destino"], Jsonb(incidente)))
        return incidente


def _valores(datos):
    return {clave(d): (d["unidad"], Decimal(d["valor"])) for d in datos}


def cargar_registro(dsn, fuente):
    import psycopg

    with psycopg.connect(dsn) as conexion:
        fila = conexion.execute(
            "SELECT f.version_activa, v.config, p.config "
            "FROM leip_fuente f JOIN leip_fuente_version v "
            "ON (v.fuente, v.version) = (f.id, f.version_activa) "
            "JOIN leip_politica_sitio p ON p.id = f.sitio WHERE f.id = %s", (fuente,),
        ).fetchone()
    if fila is None:
        raise ValueError(f"No hay una versión activa para {fuente}")
    version, config, politica = fila
    return {"fuente": {"id": fuente, "version_activa": version},
            "versiones": {str(version): config}, "politica_sitio": politica}
