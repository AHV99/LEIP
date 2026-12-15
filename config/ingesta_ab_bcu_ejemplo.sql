-- Prueba sobre la edición histórica de setiembre 2026 del monitor del BCU.
BEGIN;

INSERT INTO leip_politica_sitio (id, config)
VALUES ('BCU', '{"dominios":["www.bcu.gub.uy"],"pausa_segundos":1,"timeout_segundos":30}')
ON CONFLICT (id) DO NOTHING;

INSERT INTO leip_fuente (id, sitio)
VALUES ('URY_BCU_MONITOR_AB_EJEMPLO', 'BCU')
ON CONFLICT (id) DO NOTHING;

INSERT INTO leip_fuente_version (fuente, version, config)
VALUES ('URY_BCU_MONITOR_AB_EJEMPLO', 1, $json$
{
  "entrada": "https://www.bcu.gub.uy/_layouts/15/BCU.Portal2016/BCUDocumentosHandler.ashx",
  "interpretacion": "agentes",
  "atributos_dominio": {"encuesta": "expectativas de analistas", "pais": "URY"},
  "flujo": [
    {"herramienta": "http_request", "config": {"method": "POST", "data": {
      "siteUrl": "https://www.bcu.gub.uy/Politica-Economica-y-Mercados/",
      "libraryName": "Expectativas para la inflación y la economía",
      "viewName": "HTML",
      "draw": 1,
      "start": 0,
      "length": 100
    }}},
    {"herramienta": "extract_links", "config": {
      "format": "json",
      "items_path": "data",
      "url_field": "DT_RowAttr.data-href",
      "metadata": {"edicion": {"field": "0", "type": "date", "pattern": "(?i)(?P<month>setiembre) +(?P<year>[0-9]{4})$"}},
      "filters": [{"on": "filename", "equals": "Monitor_trimestral_set26.html"}]
    }},
    {"herramienta": "http_request"},
    {"herramienta": "read_table", "config": {"encoding": "utf-8", "sections": ["Expectativas de inflación"]}}
  ],
  "publicacion": {"edicion": {"campo": "$atributos.edicion"}},
  "esperado": {
    "inflacion": {
      "horizontes": ["proximos_12_meses"],
      "estadisticos": ["mediana"],
      "unidad": "porcentaje"
    }
  }
}
$json$::jsonb)
ON CONFLICT (fuente, version) DO NOTHING;

UPDATE leip_fuente SET version_activa = 1
WHERE id = 'URY_BCU_MONITOR_AB_EJEMPLO' AND version_activa IS NULL;

COMMIT;
