# LEIP — Módulo de extracción, validación y recuperación

**Versión:** 2.0 · **Fecha:** 15 de noviembre de 2026  
**Alcance:** arquitectura funcional y responsabilidades del módulo. Es independiente del proveedor de modelos y del framework; la nube propuesta es Azure.

Este documento es la referencia del módulo. Las decisiones que lo sostienen están en el registro de decisiones de LEIP. El detalle de cada fuente está en su inventario y en su registro de fuente.

## 1. Objetivo y límites

El módulo obtiene datos de fuentes públicas registradas, los convierte al formato de LEIP y comprueba que conserven su significado antes de guardarlos. El principal riesgo es el **error silencioso**: extraer un valor válido, pero atribuirlo a otra variable, unidad, período o población.

El recorrido normal lo controla código. Las herramientas obtienen el contenido; una lectura determinística o dos agentes lo interpretan; un validador decide si se acepta. Los agentes que exploran y proponen cambios solo intervienen cuando hay incidentes.

Los agentes A y B no eliminan los errores del modelo: los **detectan** para que no lleguen a la base. Si A y B se equivocan igual, la comparación no lo ve. Por eso se combinan con controles contra el registro de la fuente y con revisión humana por muestreo de casos aceptados.

Se guardan los archivos originales de cada extracción. Así se puede reprocesar una edición y el investigador puede reproducir exactamente lo que falló.

## 2. Diagrama del sistema

Un único punto de entrada recibe las llamadas diarias, las manuales y las reejecuciones. La cola y el ejecutor son responsabilidades lógicas: no requieren servicios desplegados por separado.

```mermaid
flowchart TD
    IN(["Llamada al pipeline: diaria, manual o reejecución"])
    Q["Cola y ejecutor"]
    REG[("Registro de fuentes y versiones")]
    EXT["Herramientas de extracción"]
    ORI[("Archivos originales")]
    DET["Lectura determinística"]
    A["Agente A"]
    B["Agente B"]
    VAL["Validación"]
    ALM["Almacenamiento: novedad y revisiones"]
    DB[("Base de datos de LEIP")]
    MET["Motor de métricas de cada módulo"]
    ATR["Alerta de atraso"]
    INC["Clasificar y registrar incidente"]
    ENG["Notificación a ingeniería"]
    INV["Agente investigador"]
    REP["Agente reparador"]
    ADM["Panel administrativo y aprobación humana"]
    ACT["Activar nueva versión de la fuente"]

    IN --> Q
    REG -.->|"Versión activa"| Q
    Q --> EXT
    EXT --> ORI
    EXT -->|"CSV y API"| DET
    EXT -->|"PDF y HTML"| A
    EXT -->|"PDF y HTML"| B
    DET --> VAL
    A --> VAL
    B --> VAL
    REG -.->|"Esperado y controles"| VAL
    VAL -->|"Aceptado"| ALM
    ALM --> DB
    DB --> MET
    ALM -.->|"Sin edición nueva más allá del plazo"| ATR
    EXT -->|"Fallo de extracción"| INC
    VAL -->|"Rechazo"| INC
    INC -->|"Técnico"| ENG
    INC -->|"Contenido o estructura persistente"| INV
    INV -->|"Diagnóstico"| REP
    INV -->|"Solicitud de asistencia"| ADM
    REP -->|"Propuesta probada e informe"| ADM
    ADM -->|"Aprueba"| ACT
    ACT -->|"Actualiza versión activa"| REG
    ACT -->|"Reejecución inmediata"| IN
```

El diagrama de actividad y el diagrama de secuencia de los agentes A y B detallan este recorrido.

## 3. Registro de fuente

El registro de fuente es la ficha de configuración de cada producto: dónde está, cómo se extrae, qué debe traer y cómo se valida. Es lo único que cambia entre una fuente y otra. Sumar una fuente es escribir un registro, no código.

Tiene tres partes:

| Parte | Qué guarda |
|---|---|
| `politica_sitio` | Reglas para no saturar un sitio: pausa entre solicitudes, concurrencia, reintentos y timeout. La comparten todas las fuentes del mismo sitio. |
| `fuente` | Lo estable: identificador, dominio, país, institución, producto, estado y versión activa. |
| `fuente_version` | Cada versión de la configuración. Ninguna se modifica ni se borra. |

La configuración de cada versión se organiza en bloques:

| Bloque | Qué define |
|---|---|
| `publicacion` | Frecuencia, zona horaria, cómo se reconoce la edición y cuántos días de atraso se toleran. |
| `piezas` y `flujo` | Las partes del producto que se extraen igual y la lista de pasos, cada uno con su herramienta. |
| `interpretacion` | Si los datos los interpretan los agentes A y B o una lectura determinística. |
| `esperado` | Qué variables, horizontes, estadísticos y unidades debe traer la fuente, con su vigencia, excepciones y períodos sin dato. |
| `mapeo` | Cómo se traduce lo que trae la fuente a los códigos del dominio. Obligatorio en la lectura determinística. |
| `validacion` | Cómo se reconoce una respuesta buena o un error, y los controles de coherencia. |
| `operacion` | Qué rango se carga la primera vez y en cada corrida. |

`fuente.version_activa` indica qué versión se usa. Activar una versión, o volver a una anterior, es mover ese puntero. Cada ejecución registra con qué versión corrió, así que siempre se sabe qué configuración produjo cada dato.

Los agentes A y B no pueden modificar el registro. Solo el reparador propone versiones nuevas, y solo se activan con aprobación humana.

## 4. Ejecución y extracción

Cada fuente activa corre completa **una vez al día**. También se puede llamar al pipeline manualmente o por una reejecución. El ejecutor registra la tarea, le asigna un identificador, carga la versión activa del registro y la fija para toda la ejecución, aunque después se active otra.

El ejecutor arma la cadena de herramientas que indica el flujo del registro. Ni la elección de la fuente ni la navegación se delegan a un modelo. Hay cuatro herramientas:

| Herramienta | Qué hace |
|---|---|
| `http_request` | Consulta o descarga |
| `extract_links` | Saca enlaces de un listado |
| `read_pdf` | Lee tablas y texto de un PDF |
| `read_table` | Lee tablas de CSV, Excel, HTML o JSON |

El flujo es siempre una lista lineal. `iteracion` dice qué pasos se repiten y sobre qué: por cada edición pendiente, por cada pieza o por ambas. Si una fuente necesitara más lógica, falta una herramienta, no más configuración.

Cada solicitud respeta la política de su sitio. Cada archivo descargado se guarda como original, asociado a la ejecución.

Una extracción falla cuando:

- la respuesta está vacía;
- coincide con un error conocido del registro;
- no trae el marcador que confirma que hay datos;
- no se puede leer la edición.

Una respuesta vacía nunca se toma como «no hay nada nuevo». Ante un fallo se reintenta una vez; si persiste, se abre un incidente.

## 5. Interpretación

El registro define quién convierte el contenido en datos:

- **Lectura determinística**, cuando los datos ya vienen estructurados (CSV o API) y el mapeo alcanza para saber qué es cada dato.
- **Agentes A y B**, cuando el contenido es un PDF o una página HTML y hace falta interpretar.

Para los agentes, el ejecutor arma un único paquete:

| Parte | Contenido |
|---|---|
| Contexto | Ejecución, fuente, URL final, fecha de consulta y versiones |
| Contenido | Texto, tablas o JSON extraídos, con referencias a página, cuadro, celda o sección |
| Definición | Lo esperado de la fuente: variables, horizontes, estadísticos, unidades y excepciones |
| Contrato de salida | Esquema estructurado que deben devolver |

A y B reciben el mismo paquete, trabajan por separado, no ven la respuesta del otro y no tienen herramientas. Pueden usar distintos modelos o proveedores. Devuelven valores, atributos, referencias al contenido recibido y faltantes. Declaran las ambigüedades y no completan valores por suposición.

## 6. Validación

El validador es determinístico y lee sus reglas directamente del registro, nunca de una copia que un modelo pueda alterar.

| Nivel | Aplica a | Qué comprueba |
|---|---|---|
| 1. Similitud y estructura | Agentes A y B | Que las dos salidas cumplan el contrato y coincidan dato por dato, por claves explícitas. Una similitud textual alta no permite aceptar diferencias numéricas. |
| 2. Contenido contra el registro | Toda fuente | Que llegó lo esperado según su vigencia, excepciones y períodos sin dato; que se cumplen los controles de coherencia; y, con piezas, que todas trajeron la edición. |

Las tolerancias se justifican solo por redondeo; no se eligen para que coincidan los modelos. La decisión es sobre toda la ejecución: no se guarda parcialmente una ejecución rechazada. Ante un rechazo se reintenta una vez; si persiste, se abre un incidente.

## 7. Almacenamiento, novedad y revisiones

Los datos validados se guardan primero. Después, el motor de métricas de cada módulo calcula sobre los datos guardados, así que una métrica se puede recalcular sin volver a extraer. Si un cálculo falla, los datos quedan guardados y el fallo se registra como incidente técnico.

Al guardar, cada dato se compara por su edición con lo que ya existe:

| Caso | Qué hace el sistema |
|---|---|
| Edición nueva | La guarda |
| Edición ya guardada, mismos valores | Registra «sin novedad» |
| Edición ya guardada, valores distintos | La guarda como revisión, sin sobrescribir la anterior |

Cuánta historia se vuelve a leer en cada corrida lo define `carga_recurrente`. Una revisión fuera de ese rango no se detecta.

Si una fuente no trae una edición nueva en el plazo de su frecuencia más los días de atraso tolerados, el sistema emite una **alerta de atraso**. Es la única forma de detectar que una fuente dejó de publicar donde la consultamos y sigue mostrando la última edición.

Se conservan los datos estructurados, sus ediciones, las fechas de detección y extracción, los archivos originales, las ubicaciones de origen, las versiones del registro, los estados, las validaciones, los incidentes y las aprobaciones.

## 8. Incidentes, investigación y reparación

Cada incidente identifica la ejecución y la fuente, la categoría, la etapa o regla que falló, el campo afectado, lo esperado frente a lo recibido y la evidencia.

| Categoría | Ejemplos | Tratamiento |
|---|---|---|
| Técnico | Timeout, sitio caído, proveedor de modelos no disponible, fallo de un cálculo | Reintento acotado; notificación a ingeniería si persiste |
| Estructura | JSON inválido, contrato incumplido, respuesta truncada | Un reintento; si persiste, investigador |
| Contenido | Tabla ausente o modificada, unidad inesperada, datos incompletos, desacuerdo entre A y B | Rechazo y derivación al investigador |

**Investigador.** Consulta el registro, los resultados, la traza, los archivos originales y la respuesta del validador. Puede reproducir la extracción, revisar el sitio y pedir reejecuciones limitadas. Entrega la causa probable, la evidencia, las incertidumbres, el alcance del impacto y una recomendación: reparar o pedir asistencia humana. No cambia configuraciones activas ni aprueba datos rechazados.

**Reparador.** Parte del diagnóstico del investigador. Define una nueva versión del registro en un entorno aislado y la prueba con el recorrido completo, incluidas ediciones que antes se procesaban bien. No debilita controles para conseguir aceptación ni modifica producción. Entrega un informe con:

- qué cambió y por qué;
- la evidencia;
- el impacto y las pruebas;
- los pasos para verificarlo en la fuente.

**Panel administrativo.** Muestra el incidente, el diagnóstico, la propuesta, las diferencias entre versiones y las pruebas. Permite aprobar, rechazar o pedir cambios. La aprobación activa la versión nueva solo para esa fuente y lanza de inmediato una ejecución completa. La aprobación autoriza el cambio; **no acepta automáticamente los datos**, que vuelven a pasar por la validación. El incidente se resuelve cuando la recuperación se verifica.

## 9. Revisión humana

Una persona interviene en tres momentos:

1. **Alta de una fuente.** Una revisión legal confirma que la fuente es pública y sin restricción de uso. El economista revisa el registro, sobre todo lo esperado, que es el conocimiento económico de la fuente.
2. **Propuestas del reparador.** El economista las aprueba con el informe del reparador, sin necesidad de leer el JSON.
3. **Muestreo de casos aceptados.** Revisión periódica de datos que pasaron la validación, para detectar errores en los que A y B coincidieron.

## 10. Costo de la corrida diaria

Solo las fuentes interpretadas por agentes consumen tokens. Con 90 fuentes, todas interpretadas por agentes, una corrida diaria cada una (2.700 corridas al mes) y unos 15.000 tokens de entrada y 5.000 de salida por agente, el costo mensual estimado es:

| Modelo | Normal | Batch |
|---|---|---|
| Claude Haiku 5.5 | US$ 22 | US$ 11 |
| Claude Sonnet 5.5 | US$ 430 | US$ 215 |
| Claude Opus 5.5 | US$ 865 | US$ 430 |

Es el peor caso: de las seis fuentes actuales, tres se leen sin agentes. El modo batch cuesta la mitad, pero responde en hasta 24 horas; conviene para la carga inicial de historia. Guardar los archivos originales cuesta alrededor de US$ 0,018 por GB al mes.

## 11. Observabilidad

Para cada fuente se ve qué se esperaba, qué se obtuvo, la última corrida y la última edición nueva. Se distinguen:

- edición atrasada;
- acceso fallido;
- extracción fallida;
- datos rechazados;
- sin novedad.

El sistema no afirma que una fuente dejó de publicar solo porque no pudo consultarla.

No se promete cobertura del 100 %: el objetivo es detectar, contener y corregir errores con controles explícitos y límites conocidos.
