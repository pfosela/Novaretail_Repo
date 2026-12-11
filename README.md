# NovaRetail · Plataforma de datos y soporte a la decisión

Proyecto de grupo de la Unit 17 (Business Process Support), Pearson HND Applied Computing & AI, UCS 2026-2027.

## Puesta en marcha (desde cero)

```bash
git clone <url-del-repo> && cd novaretail
uv sync                       # instala Python y dependencias exactas (uv.lock)
uv run novaretail pipeline    # genera los datos y ejecuta bronze -> silver -> gold (no necesita credenciales)
uv run pytest                 # tests (los de datos leen data/clean y data/gold: antes hay que ejecutar el pipeline)
```

Para cargar gold en el warehouse hace falta el `.env` con las credenciales y la clave de seudonimización (`NOVARETAIL_PSEUDO_KEY`): `uv run novaretail load`. Sin esa clave, el pipeline usa una de desarrollo y la carga se niega a subir los datos.

Comandos sueltos: `uv run novaretail generate`, `validate` (para con código 1 si falla una regla crítica), `external` (Open-Meteo, con caché), `pipeline --no-generate` (no regenera los datos) y `lineage` (imprime las tablas de linaje de abajo). `uv run novaretail all` es el flujo de la Entrega 1 y se mantiene para los notebooks.

Para los notebooks, abrid `notebooks/` en VS Code o en Jupyter con el kernel del `.venv`.

## Estructura

```
├── scripts/generate_data.py   # generador reproducible (semilla 42) -> data/raw, data/_meta
├── src/novaretail/
│   ├── config.py              # rutas y constantes compartidas
│   ├── cli.py                 # `novaretail generate | validate | all`
│   ├── kpis.py                # P1: KPIs y árbol de valor
│   ├── ingest.py              # P2: carga de fuentes (bronze)
│   ├── contracts.py           # P2: contratos de calidad y cuarentena (bronze -> silver)
│   ├── external_api.py        # P2: fuente externa vía API + contrato pydantic
│   ├── flow.py                # P3: métricas de flujo del event log
│   ├── stock.py               # P3: riesgo de rotura por margen
│   ├── cohorts.py             # P3: cohortes de clientes
│   ├── privacy.py             # P4: enmascarado y clasificación de tickets
│   ├── pipeline.py            # E2: pipeline bronze -> silver -> gold y reglas críticas
│   ├── pseudonymize.py        # E2: seudonimización y minimización de datos personales
│   ├── silver.py              # E2: carga de silver y linaje (esquema en docs/silver_esquema.md)
│   └── gold/                  # E2: una tabla gold por fichero, con build(silver)
├── notebooks/                 # un notebook por bloque de análisis
├── tests/
├── docs/
│   ├── ficha_decision.md      # plantilla de la sesión 5
│   ├── contribuciones.md      # tabla de contribución individual (obligatoria)
│   ├── uso_ia.md              # anexo de uso de IA (obligatorio)
│   └── figuras/               # gráficos que van a la memoria
└── data/                      # NO se sube: se regenera con `uv run novaretail all`
    ├── raw/                   # bronze
    ├── quarantine/            # filas rechazadas, con el motivo
    ├── clean/                 # silver
    ├── gold/                  # gold (lo que se carga en el warehouse)
    └── _meta/                 # control del generador (no usar como entrada)
```

La lógica va en `src/novaretail/` y los notebooks solo la llaman y muestran resultados. Así el código se puede testear y reutilizar en el pipeline (entrega 2) y en el dashboard.

## Reparto (Entrega 1)

| Persona | Bloque | Módulos |
|---|---|---|
| 1 | Contexto, procesos y valor (apartados 1–2) | `kpis.py`, `01_contexto_kpis` |
| 2 | Calidad e ingesta (apartado 3) | `ingest.py`, `contracts.py`, `external_api.py`, `02_calidad_ingesta` |
| 3 | Event log, stock y cohortes (apartado 3) | `flow.py`, `stock.py`, `cohorts.py`, `03`, `04` |
| 4 | Legal, ética y seguridad (apartado 5) | `privacy.py`, `05_privacidad_tickets` |

Las tareas pendientes de cada uno están marcadas como `TODO(Persona N)` en el código.

## Forma de trabajar

1. Nunca se trabaja directamente en `main`. Cada uno usa su propia rama: `git switch -c p3/event-log`.
2. Commits pequeños y con un mensaje claro: `flow: P50/P90 por almacén`.
3. Pull request a `main` (con la plantilla) y revisión de otro miembro antes de hacer el merge.
4. Las librerías se añaden con `uv add <paquete>` y se suben `pyproject.toml` y `uv.lock`. Nunca `pip install`.
5. Antes de cada entrega: clon limpio, `uv sync`, `uv run novaretail pipeline`, `uv run pytest` y ejecutar todos los notebooks.
6. Las claves de API y las credenciales del warehouse van en `.env`, que ya está en `.gitignore`.

## Pipeline y linaje (Entrega 2)

```mermaid
flowchart LR
    subgraph B[bronze · data/raw]
        b1[orders.csv]
        b2[sales.parquet]
        b3[fulfilment_events.csv]
        b4[inventory_weekly.parquet]
        b5[products · stores · customers .csv]
        b6[tickets.json]
        b7[catalog/*.html]
        b8[invoices/*.pdf]
        b9[API Open-Meteo]
    end
    subgraph S[silver · data/clean]
        s1[orders · sales · fulfilment_events · inventory_weekly]
        s2[products · stores]
        s3[customers seudonimizados]
        s4[tickets enmascarados]
        s5[catalog · invoices]
        s6[external_weather]
    end
    Q[(data/quarantine)]
    G[gold · data/gold]
    W[(warehouse)]
    b1 & b2 & b3 & b4 -->|contratos pandera| s1
    b1 & b2 & b3 & b4 -.->|filas con errores| Q
    b5 --> s2
    b5 -->|minimización + HMAC| s3
    b6 -->|privacy.mask_tickets| s4
    b7 & b8 -->|BeautifulSoup · pdfplumber| s5
    b9 -->|contrato pydantic| s6
    S -->|build silver de cada módulo de gold/| G
    G -->|novaretail load| W
```

### Reglas que detienen el pipeline

El pipeline sale con código 1 y un mensaje `[CRÍTICO]` si:

- falta algún fichero de bronze, o no hay ni API ni respuesta guardada para la fuente externa;
- a un dataset le faltan columnas, está vacío o tiene más de un 10 % de filas en cuarentena;
- una tabla de silver o de gold tiene claves nulas o duplicadas, o una columna con datos personales;
- un total declarado en `TOTALS` de una tabla gold no cuadra con silver.

Las filas con errores (duplicados, importes negativos, fechas incoherentes, costes ausentes…) no paran el pipeline: van a `data/quarantine/<tabla>.parquet` con su motivo.

Las líneas de venta y los eventos de los pedidos que están en cuarentena se quedan en silver a propósito (en torno al 5 %), porque son válidos por sí mismos. Por eso `sales.order_id` y `fulfilment_events.order_id` no siempre tienen su pedido en `orders`.

### Linaje por tabla

Se genera con `uv run novaretail lineage`. La parte de gold se rellena sola a partir de `NAME`, `KEY`, `SOURCES` y `TOTALS` de cada módulo: hay que volver a ejecutarlo y pegar el resultado aquí cada vez que se añade una tabla gold.

| Tabla silver | Clave | Sale de (bronze) | Proceso |
|---|---|---|---|
| orders | order_id | orders.csv | contracts.clean_orders (concilia con sales) + seudonimización |
| sales | sale_id | sales.parquet | contracts.clean_sales + seudonimización |
| fulfilment_events | order_id, activity, event_ts | fulfilment_events.csv | contracts.clean_events |
| inventory_weekly | store_id, product_id, week | inventory_weekly.parquet | contracts.clean_inventory |
| products | product_id | products.csv | copia |
| stores | store_id | stores.csv | tipos de fecha |
| customers | customer_id | customers.csv | pseudonymize.minimize_customers |
| tickets | ticket_id | tickets.json (+ customers.csv y orders.csv para reconocer datos personales) | privacy.mask_tickets + seudonimización |
| catalog | product_id | catalog/page_*.html | ingest.load_catalog (BeautifulSoup) |
| invoices | invoice_number | invoices/*.pdf | ingest.load_invoices (pdfplumber) |
| external_weather | city, day | API Open-Meteo (o respuesta guardada) | external_api.load_weather (pydantic) |

| Tabla gold | Clave | Sale de (silver) | Totales que cuadran con silver |
|---|---|---|---|

### Linaje por KPI

Lo rellena Marcos con los KPI del dashboard.

| KPI | Tabla gold | Columnas de silver | Fichero de bronze | Regla de calidad que se le aplica |
|---|---|---|---|---|
| _Ejemplo:_ ingresos validados | _kpi_diario_ | _orders.revenue_eur_ | _orders.csv_ | _importe > 0, conciliado con sales, sin duplicados; TOTALS = orders.revenue_eur_ |
