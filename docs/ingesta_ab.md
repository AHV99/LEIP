# Ingesta de PDF y HTML con agentes A y B

El ejecutor Python carga y fija la versión activa de una fuente en PostgreSQL. Ejecuta el flujo del registro y guarda en Azure Blob Storage los bytes de las respuestas capturadas. A y B reciben el mismo paquete en llamadas independientes a Anthropic y OpenAI, respectivamente. Ambos usan el mismo contrato JSON. [Salida estructurada de Claude](https://platform.claude.com/docs/en/build-with-claude/structured-outputs) · [Salida estructurada de OpenAI](https://developers.openai.com/api/docs/guides/structured-outputs)

El nivel 1 exige coincidencia de edición, clave, estado, unidad y valor decimal. Cada salida debe citar evidencia del PDF o HTML. El nivel 2 exige las piezas y los datos esperados para la edición, teniendo en cuenta la vigencia, excepciones, períodos sin dato y controles del registro. Si ambos niveles pasan, PostgreSQL registra la edición nueva, una revisión o un resultado sin novedad. Una falla persistente deja un pendiente en `leip_incidente` con la versión, originales, etapa y salidas disponibles. El destino es `investigador` para fallas de contenido o interpretación, e `ingenieria` para fallas técnicas de transporte.

## Puesta en marcha

Instalá `pip install -e ".[ingesta]"` y aplicá `config/ingesta_ab.sql` al PostgreSQL de LEIP. Cargá la política en `leip_politica_sitio`, el producto en `leip_fuente` y su configuración en `leip_fuente_version`. Finalmente, actualizá `leip_fuente.version_activa` al número de la versión cargada. Conservá las versiones anteriores.

Definí `LEIP_POSTGRES_DSN` con la conexión a tu PostgreSQL local o remoto, `LEIP_CONTENEDOR_BLOB` con la URL del contenedor, `ANTHROPIC_API_KEY` y `OPENAI_API_KEY`. La identidad de Azure del ejecutor necesita permiso de escritura en el contenedor. Podés usar `LEIP_MODELO_A` y `LEIP_MODELO_B` para cambiar los modelos iniciales, Claude Haiku 5.5 (`claude-haiku-5-5`) y GPT-5.4 mini (`gpt-5.4-mini-2026-03-17`).

```powershell
python -m leip_ingesta ID_DE_FUENTE
```

El comando procesa una fuente. Devuelve el ID de ejecución y sale con código 1 si deja un incidente pendiente.

Para probar con el monitor del BCU, aplicá también `config/ingesta_ab_bcu_ejemplo.sql` y ejecutá `python -m leip_ingesta URY_BCU_MONITOR_AB_EJEMPLO`. El ejemplo apunta a setiembre de 2026 y valida la mediana de inflación a 12 meses. Usa un ID de fuente propio para la prueba.

## Configuración del registro

- La política admite `dominios`, `pausa_segundos` y `timeout_segundos`. La pausa se aplica entre solicitudes de una misma ejecución.
- La versión define `entrada`, `interpretacion: "agentes"` y `flujo`. Cada paso tiene `herramienta` y un objeto opcional `config` con argumentos de la herramienta. La secuencia termina en `read_pdf` o en `read_table` para HTML. `extract_links` continúa el flujo una vez por cada enlace hallado.
- `publicacion.edicion` acepta `campo: "$atributos.edicion"` para metadatos acumulados de los enlaces. También acepta `patron` con un grupo de captura aplicado al texto leído. La edición debe quedar en formato `AAAA-MM` o `AAAA-MM-DD`.
- Si el producto tiene varias piezas, `piezas` contiene sus IDs y parámetros. El flujo corre por pieza y puede usar referencias como `"$parametros.url"`. Una edición solo pasa si incluye cada pieza.
- `esperado` se escribe por variable con `horizontes`, `estadisticos` y `unidad`. `vigencia`, `excepciones` y `periodos_sin_dato` admiten condiciones `desde`, `hasta`, `meses`, `piezas` y `atributos`. Una excepción condiciona cuándo se exige el dato. Un período sin dato indica cuándo se omite. Ambos pueden limitarse a un horizonte o estadístico.
- `validacion` admite `marcador_respuesta` y `errores_conocidos` como expresiones regulares. Los `controles` pueden aplicar `minimo`, `maximo`, `entero` y `menor_o_igual_a` (otro estadístico de la misma edición, variable y horizonte). Se pueden filtrar por variable, horizonte y estadístico.

La prueba de integración local en `tests/test_ingesta_ab.py` incluye un registro HTML completo para el servidor de prueba. La configuración productiva requiere los registros aprobados de las fuentes. El módulo cubre la ruta automática PDF/HTML. El programador, la retención de Blob, la carga manual y la lectura determinística de CSV/API pertenecen a sus respectivos componentes.
