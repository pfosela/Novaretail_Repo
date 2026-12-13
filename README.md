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

Comandos sueltos: `uv run novaretail generate`, `validate` (para con código 1 si falla una regla crítica), `external` (Open-Meteo; sin red usa la respuesta guardada en `data/snapshots`; `--update-snapshot` la actualiza), `pipeline --no-generate` (no regenera los datos) y `lineage` (imprime las tablas de linaje de abajo). `uv run novaretail all` es el flujo de la Entrega 1 y se mantiene para los notebooks.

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
| external_weather | city, day | API Open-Meteo (o respuesta guardada en data/snapshots) | external_api.load_weather (pydantic + pandera) |

| Tabla gold | Clave | Sale de (silver) | Totales que cuadran con silver |
|---|---|---|---|
| clima_region_diario | fecha, region | external_weather, stores, orders | — |
| cohorts_retention | acquisition_channel, cohort_month, month_offset | orders, customers | — |
| entregas_diario | fecha_entrega, canal, region | orders, stores | — |
| fulfilment_stages | warehouse, carrier, month | fulfilment_events | — |
| kpi_alertas_diario | fecha, kpi | orders, sales, products, stores | — |
| kpi_objetivos | kpi |  | — |
| kpi_pedidos_diario | fecha, canal, region, nivel_descuento | orders, sales, stores | ingresos_eur = orders.revenue_eur, coste_variable_eur = orders.variable_cost_eur |
| margen_descuento_diario | fecha, canal, region, descuento_pct | sales, products, stores | unidades = sales.units |
| stock_risk | store_id, product_id | inventory_weekly, sales, products | — |
| tickets_support | ticket_id | tickets | — |
| wip_diario | day | fulfilment_events, orders | — |

### Linaje por KPI

KPI del dashboard (Marcos). Para cada uno: de qué tabla gold sale, qué columnas de silver y de qué fichero de bronze, y qué reglas de calidad se le aplican por el camino. Los nombres de las reglas son los de `contracts.py` y `external_api.py`; el árbol de KPI está en `docs/arbol_kpi.md`.

| KPI | Tabla gold | Columnas de silver | Fichero de bronze | Regla de calidad que se le aplica |
|---|---|---|---|---|
| Pedidos | kpi_pedidos_diario (`pedidos`) | orders.order_id, orders.created_ts | orders.csv | `order_id_reenviado`, `fecha_creacion_invalida` y `fecha_futura` → cuarentena; clave única en silver y gold |
| Ingresos validados y netos | kpi_pedidos_diario (`ingresos_eur`, `ingresos_netos_eur`) | orders.revenue_eur, orders.status | orders.csv (+ sales.parquet para conciliar) | `importe_positivo`, `importe_no_cuadra_con_lineas`, `estado_valido`; TOTALS = orders.revenue_eur |
| Margen de contribución (€ y %) | kpi_pedidos_diario (`margen_contribucion_eur`, `margen_neto_eur`) | orders.revenue_eur, orders.variable_cost_eur, orders.status | orders.csv | `coste_ausente` → cuarentena, `coste_no_negativo`, `importe_positivo`; TOTALS = orders.variable_cost_eur |
| Tasa de cancelación | kpi_pedidos_diario (`pedidos_cancelados` / `pedidos`) | orders.status | orders.csv | `estado_valido` (estado en blanco → cuarentena) |
| Tasa de devolución | kpi_pedidos_diario (`pedidos_devueltos` / (`pedidos_entregados` + `pedidos_devueltos`)) | orders.status | orders.csv | `estado_valido` |
| Puntualidad online | entregas_diario (`entregas_a_tiempo` / `entregas`) | orders.delivered_ts, orders.promised_ts, orders.channel | orders.csv | `entrega_tras_creacion`, `promesa_tras_creacion`, `canal_valido`; sin canal tienda |
| P50 / P90 de entrega | entregas_diario (`p50_horas`, `p90_horas`) | orders.created_ts, orders.delivered_ts, orders.channel | orders.csv | `entrega_tras_creacion`, `fecha_creacion_invalida`; sin canal tienda (entrega inmediata) |
| Margen bruto por nivel de descuento | margen_descuento_diario (`ingreso_eur`, `coste_producto_eur`, `margen_bruto_eur`) | sales.unit_price_eur, sales.units, sales.discount_pct; products.unit_cost_eur | sales.parquet, products.csv | `precio_positivo`, `unidades_positivas`, `descuento_0_100`, `producto_inexistente` → cuarentena; TOTALS = sales.units |
| Peso del descuento ≥ 30 % | margen_descuento_diario (`ingreso_eur` del nivel `30-50%` / total) | sales.discount_pct, sales.unit_price_eur, sales.units | sales.parquet | `descuento_0_100`, `precio_positivo`, `unidades_positivas` |
| Región (dimensión de todos) | columna `region` | orders.store, sales.store_id → stores.region | stores.csv | `tienda_valida`; integridad referencial orders.store → stores |
| Clima por región | clima_region_diario | external_weather.*, stores.city → stores.region | API Open-Meteo o `data/snapshots/open_meteo_archive.json` | Por registro: `DailyWeather` (rangos físicos); por dataset: `WEATHER_SCHEMA` (clave ciudad-día, máx ≥ mín), 12 ciudades y calendario completo (críticas) |
| Objetivos y alertas | kpi_objetivos, kpi_alertas_diario | Las de los KPI anteriores | — | Heredan las de cada KPI; test: alerta ⇔ racha ≥ `dias_alerta` |
