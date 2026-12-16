# LEIP — Arquitectura general del sistema de agentes

## 1. Objetivo y alcance

El sistema obtiene información de fuentes registradas, la convierte al formato de LEIP y verifica su contenido antes de incorporarla al producto. Cuando encuentra un problema, genera un incidente que puede investigarse y repararse con asistencia de agentes y aprobación humana.

La arquitectura combina **motores determinísticos, LLM con tareas acotadas y agentes con herramientas para resolver incidentes**. El recorrido normal lo controla código: no hace falta un LLM supervisor que decida qué paso ejecutar.

La configuración inicial contempla dos procesadores LLM, A y B, un agente investigador y un agente reparador. Se podrá incorporar un tercer procesador sin cambiar la responsabilidad de los demás componentes.

## 2. Componentes y relaciones

Este diagrama representa componentes y sus conexiones principales. Las flechas continuas muestran solicitudes o entregas de información; las discontinuas muestran configuración y control. Los cilindros representan almacenamiento, los bloques azules componentes determinísticos y los violetas componentes basados en LLM. El panel administrativo representa la intervención humana.

```mermaid
flowchart TD
    SOL["Entrada única de solicitudes: cron o manual"]
    COL[["Cola de tareas"]]
    EJE["Ejecutor del pipeline"]
    REG[("Registro de fuentes y versiones")]

    subgraph NORMAL["Extracción y validación"]
        EXT["Motor de extracción"]
        LLM("Procesadores LLM A y B")
        VAL["Motor de validación"]
        EXT -->|"Contenido y contexto comunes"| LLM
        LLM -->|"Respuestas estructuradas separadas"| VAL
    end

    subgraph INCIDENTES["Investigación y reparación"]
        INV("Agente investigador")
        REP("Agente reparador")
        ADM["Panel administrativo y aprobación humana"]
        INV -->|"Diagnóstico y solicitud de reparación"| REP
        INV -->|"Informe y solicitud de asistencia"| ADM
        REP -->|"Propuesta temporal y pruebas"| ADM
    end

    MET["Motor de métricas por variable, cálculos y proyecciones"]
    DB[("Base de datos de LEIP")]
    ING["Notificaciones a ingeniería"]

    SOL --> COL
    COL --> EJE
    REG -.->|"Configuración y reglas versionadas"| EJE
    EJE -->|"Inicia extracción"| EXT
    EJE -.->|"Reglas de validación"| VAL
    VAL -->|"Datos aceptados"| MET
    MET -->|"Datos aceptados y resultados calculados"| DB
    VAL -->|"Incidente de contenido"| INV
    EJE -->|"Fallo técnico de una etapa"| ING
    INV -.->|"Solicita reejecución controlada"| EJE
    ADM -.->|"Aprueba activación y reejecución"| EJE

    classDef deterministic fill:#eaf3ff,stroke:#3574ad,color:#17324d;
    classDef llm fill:#f1ebff,stroke:#8055b5,color:#35244e;
    classDef storage fill:#eef5f0,stroke:#568166,color:#233c2a;
    classDef human fill:#fff3df,stroke:#b57d27,color:#553b16;
    class SOL,COL,EJE,EXT,VAL,MET,ING deterministic;
    class LLM,INV,REP llm;
    class REG,DB storage;
    class ADM human;
```

El ejecutor coordina todas las etapas y registra sus estados. Las solicitudes de reejecución vuelven a la misma cola; la activación de una reparación actualiza la versión correspondiente antes de encolar el nuevo trabajo. Estas operaciones se agrupan en el ejecutor para mantener legible el diagrama.

El registro de fuentes es almacenamiento lógico y puede residir en la misma base de datos de LEIP. Su separación en el dibujo indica una responsabilidad distinta, no obliga a desplegar otra base de datos.

## 3. Inicio y control de la ejecución

El cron y las solicitudes manuales utilizan una misma entrada, que registra una tarea en la cola. La tarea identifica la fuente y, cuando corresponda, el período solicitado. El ejecutor toma esa tarea, asigna un identificador de ejecución y fija las versiones de configuración, motor y esquema que se utilizarán.

El ejecutor se encarga de:

- Cargar la configuración y llamar al motor de extracción correspondiente.
- Entregar el mismo contenido y contexto a los procesadores LLM y reunir sus respuestas.
- Invocar la validación y dirigir el resultado a cálculos, investigación o notificación técnica.
- Aplicar límites de tiempo y reintentos, sin permitir ciclos indefinidos.
- Registrar estados y evitar duplicar datos cuando una tarea se procesa nuevamente.

Cada reejecución tiene su propio identificador y conserva la referencia a la ejecución o incidente que la originó.

## 4. Registro de fuentes y motor de extracción

### Registro de fuentes

El registro se almacena en base de datos y define cómo obtener e interpretar cada fuente. Es la referencia de validación y no puede ser alterado por los procesadores A y B.

| Grupo | Información que contiene |
|---|---|
| Identidad | Identificador, nombre, institución, país, descripción y estado de la fuente. |
| Acceso | URL o endpoint, método, parámetros y referencias a credenciales cuando hagan falta. |
| Extracción | Tipo y versión del motor; ubicación de tablas, hojas, campos o secciones relevantes. |
| Publicación | Frecuencia, calendario, zona horaria y períodos esperados. |
| Significado | Variables, identificadores, definiciones, unidades, frecuencia y cobertura geográfica. |
| Estructura | Esquema de salida, campos obligatorios y transformaciones permitidas. |
| Validación | Encabezados esperados, reglas de completitud, coherencia y comparación. |
| Operación | Límites de tiempo, reintentos y responsable de atención de incidentes. |
| Versionado | Versión activa, historial, cambios y aprobaciones. |

Cada campo aplica según el tipo de fuente; una API y un archivo de Excel requieren configuraciones diferentes.

### Motor de extracción

Es código predefinido que consulta una API, obtiene una página o descarga y lee un documento según el registro. Su comportamiento depende de esa configuración. En la operación normal no delega al LLM la exploración del sitio ni la elección de la fuente.

Entrega un paquete con el contenido obtenido y sus metadatos: fuente, URL consultada, fecha de consulta, período solicitado, versión de configuración y ubicación de los datos dentro de la respuesta o documento.

El contenido se prepara una sola vez y se comparte con ambos procesadores. Puede transmitirse como texto, tablas o JSON según su naturaleza. Los archivos originales y las respuestas crudas se usan temporalmente durante la ejecución; no se mantienen en un archivo permanente.

## 5. Responsabilidad de cada agente

### Procesadores LLM A y B

**Función:** interpretar el contenido recibido y producir datos estructurados conforme al esquema de LEIP. Aunque se les denomine agentes, su trabajo normal es una transformación acotada, sin navegación autónoma.

| Aspecto | Definición |
|---|---|
| Entrada | El mismo contenido extraído, contexto de la fuente, definiciones de variables y esquema esperado. |
| Trabajo | Identificar datos, asociarlos con variables y períodos, y aplicar las normalizaciones autorizadas. |
| Salida | Respuesta estructurada con valores, unidades, períodos, identificadores y referencias al contenido de origen; faltantes o ambigüedades explícitos. |
| Herramientas | Sin herramientas de extracción o navegación en el recorrido normal. |
| Restricciones | No inventar valores, completar faltantes por suposición, cambiar la fuente ni modificar reglas de validación. |

Ambos tienen las mismas instrucciones y esquema. Puede variar el proveedor o modelo. Se ejecutan por separado y ninguno recibe la respuesta del otro. Sus resultados no se fusionan antes de compararlos.

### Agente investigador

**Función:** determinar la causa probable de un incidente de contenido y estimar su impacto.

Recibe la respuesta del validador, los resultados de los procesadores, la traza de ejecución y las versiones del registro y motor utilizados. Puede consultar registros e historial, reproducir la extracción y usar navegación asistida, como Playwright, para comprobar si la fuente cambió.

Produce un informe con evidencia, causa probable, incertidumbres, fuentes o períodos afectados y acción propuesta. Puede solicitar una reejecución, derivar al reparador o pedir asistencia humana. Las reejecuciones pasan por el ejecutor y sus límites.

No modifica configuraciones activas ni aprueba datos rechazados. Si necesita contenido crudo que ya fue eliminado, debe obtenerlo nuevamente y dejar constancia de que la nueva consulta puede diferir de la original.

### Agente reparador

**Función:** proponer y probar una solución al problema identificado.

Recibe el informe del investigador y los elementos necesarios para reproducir el fallo. Verifica los puntos relevantes para probar la reparación, aprovechando la investigación ya realizada.

Trabaja sobre una copia temporal de la configuración o del código de extracción. Puede utilizar herramientas de lectura, edición y ejecución de pruebas en un entorno aislado de producción.

Entrega el cambio propuesto, su justificación, el alcance, los resultados de las pruebas y sus limitaciones. Las pruebas incluyen pasar nuevamente por extracción, estructuración y validación, y comprobar casos previamente correctos cuando corresponda.

No activa cambios por sí mismo ni debilita las reglas de validación para conseguir una aprobación. Si el motor es compartido por varias fuentes, la propuesta debe identificar ese impacto y permitir activar la nueva versión únicamente donde haya sido aprobada.

## 6. Validación y tratamiento de resultados

El motor de validación es determinístico y aplica tres niveles, en este orden:

1. **Ejecución y estructura:** verifica que cada procesador haya respondido, que su respuesta respete el esquema y que no falten resultados necesarios.
2. **Contenido:** contrasta cada respuesta con el registro de la fuente: encabezados, identificadores, definiciones, unidades, períodos, campos obligatorios y cobertura esperada.
3. **Concordancia:** compara los resultados normalizados de A y B. Las diferencias de formato pueden normalizarse; los valores y su significado deben coincidir conforme a reglas explícitas. Una similitud textual alta no basta para aceptar diferencias numéricas.

La coincidencia entre modelos no garantiza que el contenido sea correcto. Se conserva una revisión humana por muestreo de casos aceptados, con una frecuencia definida por la operación.

| Resultado | Acción |
|---|---|
| Aprobado | Entregar los datos aceptados al motor de cálculos. |
| Error técnico | Registrar el fallo, aplicar el reintento permitido y notificar a ingeniería según su gravedad o persistencia. |
| Problema de contenido | Crear un incidente y entregarlo al investigador. |

El resultado del validador incluye como mínimo: ejecución, fuente, categoría, regla incumplida, campo o registro afectado, valor esperado, valor observado y referencia a la evidencia disponible. Una respuesta inválida del LLM se identifica como fallo de estructuración; no se etiqueta automáticamente como problema de infraestructura.

## 7. Aprobación humana y activación de reparaciones

El panel administrativo reúne el incidente, el diagnóstico, la propuesta de cambio y las pruebas. Un usuario autorizado puede probar la propuesta, aprobarla, rechazarla o solicitar cambios.

Cuando se aprueba una reparación, el sistema:

1. Registra la aprobación y crea una nueva versión de configuración o motor, conservando la anterior.
2. Activa la versión para la fuente autorizada.
3. Encola inmediatamente una nueva ejecución vinculada al incidente.
4. Repite el recorrido completo, incluida la validación.

La aprobación autoriza el cambio, no la aceptación automática de los datos. El incidente se considera resuelto cuando la nueva ejecución completa satisfactoriamente el procesamiento previsto.

## 8. Cálculos, almacenamiento y trazabilidad

Los datos aceptados se entregan al **motor de métricas por variable, cálculos y proyecciones**. Este componente aplica las fórmulas o modelos definidos para cada variable económica. Después se almacenan en la base de LEIP los datos aceptados y los resultados calculados, distinguiendo observaciones de proyecciones y conservando sus versiones y procedencia.

Esta base alimenta el backend y las interfaces del producto. El cálculo económico queda fuera de la responsabilidad de los agentes de estructuración. Si una etapa de cálculo falla, la ejecución queda incompleta y no se presenta como procesamiento exitoso.

Para operar y observar el sistema se conservan identificadores de tareas y ejecuciones, versiones utilizadas, estados, tiempos, errores, resultados estructurados de validación, incidentes, propuestas y aprobaciones. Las trazas no deben convertirse en una copia permanente de los archivos originales; los resultados intermedios y extractos de diagnóstico tendrán una retención acotada.

La elección del framework, la tecnología de cola y el proveedor de infraestructura se documentará por separado. Esta arquitectura define responsabilidades y contratos que pueden implementarse primero en un entorno local y desplegarse posteriormente en la infraestructura elegida.
