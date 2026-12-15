CREATE TABLE IF NOT EXISTS leip_politica_sitio (
    id text PRIMARY KEY,
    config jsonb NOT NULL
);

CREATE TABLE IF NOT EXISTS leip_fuente (
    id text PRIMARY KEY,
    sitio text NOT NULL REFERENCES leip_politica_sitio(id),
    version_activa integer
);

CREATE TABLE IF NOT EXISTS leip_fuente_version (
    fuente text NOT NULL REFERENCES leip_fuente(id),
    version integer NOT NULL CHECK (version > 0),
    config jsonb NOT NULL,
    PRIMARY KEY (fuente, version)
);

DO $$
BEGIN
    ALTER TABLE leip_fuente ADD CONSTRAINT leip_version_activa_fk
        FOREIGN KEY (id, version_activa) REFERENCES leip_fuente_version(fuente, version);
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

CREATE TABLE IF NOT EXISTS leip_ejecucion (
    run_id text PRIMARY KEY,
    detalle jsonb NOT NULL
);

CREATE TABLE IF NOT EXISTS leip_edicion (
    fuente text NOT NULL REFERENCES leip_fuente(id),
    edicion text NOT NULL,
    revision integer NOT NULL,
    run_id text NOT NULL REFERENCES leip_ejecucion(run_id) DEFERRABLE INITIALLY DEFERRED,
    datos jsonb NOT NULL,
    PRIMARY KEY (fuente, edicion, revision)
);

CREATE TABLE IF NOT EXISTS leip_incidente (
    run_id text PRIMARY KEY REFERENCES leip_ejecucion(run_id),
    destino text NOT NULL CHECK (destino IN ('investigador', 'ingenieria')),
    estado text NOT NULL DEFAULT 'pendiente',
    creado timestamptz NOT NULL DEFAULT now(),
    detalle jsonb NOT NULL
);
