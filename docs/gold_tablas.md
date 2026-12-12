# Capa gold: tablas, claves e interfaz

Acuerdo del grupo (decisiones del primer día, Entrega 2). Si una tabla cambia, se avisa en el grupo antes del merge: Pablo la prueba, Dani la carga y David la protege.

## Cómo se construyen

Cada tabla es un módulo de `src/novaretail/gold/` con `NAME`, `KEY`, `SOURCES`, `TOTALS` (opcional) y `build(silver)`, como explica Pablo en `docs/silver_esquema.md`. El pipeline los encuentra solo, comprueba que la clave es única y que los `TOTALS` cuadran con silver, y escribe `data/gold/<NAME>.parquet`.

Acuerdos para las tablas gold:

- Nombres de columnas en castellano y `snake_case`; importes en euros con sufijo `_eur`, sin redondear (la regla `TOTALS` compara al céntimo); fechas sin hora (`datetime64`, medianoche).
- **Solo sumas y recuentos** siempre que se pueda, para poder agregar en el warehouse sin errores. Las tasas se calculan como numerador / denominador. Si hace falta un percentil, se guarda ya calculado con filas `TODOS`.
- Las tablas de Marcos comparten la lógica en `gold/_negocio.py` (el guion bajo hace que no cuente como tabla).

## Tablas de negocio (Marcos)

| Tabla (`NAME`) | Clave (`KEY`) | Columnas | Filas* |
|---|---|---|---|
| `kpi_pedidos_diario` | `fecha`, `canal`, `region`, `nivel_descuento` | `pedidos`, `ingresos_eur`, `ingresos_netos_eur`, `coste_variable_eur`, `margen_contribucion_eur`, `margen_neto_eur`, `pedidos_entregados`, `pedidos_devueltos`, `pedidos_cancelados`, `pedidos_en_curso` | 27.949 |
| `entregas_diario` | `fecha_entrega`, `canal`, `region` (`TODOS` = total) | `entregas`, `entregas_a_tiempo`, `puntualidad`, `p50_horas`, `p90_horas` | 4.584 |
| `margen_descuento_diario` | `fecha`, `canal`, `region`, `descuento_pct` | `nivel_descuento`, `lineas`, `unidades`, `ingreso_eur`, `coste_producto_eur`, `margen_bruto_eur` | 45.067 |
| `kpi_objetivos` | `kpi` | `descripcion`, `tipo`, `proceso`, `responsable`, `unidad`, `objetivo`, `sentido`, `dias_alerta`, `tabla_gold` | 6 |
| `kpi_alertas_diario` | `fecha`, `kpi` | `valor`, `objetivo`, `sentido`, `cumple`, `racha_incumplimiento`, `dias_alerta`, `alerta`, `tipo`, `responsable` | 3.822 |

\* Con la semilla 42 y escala 1.0. `TOTALS`: `kpi_pedidos_diario` cuadra `ingresos_eur` y `coste_variable_eur` con `orders`; `margen_descuento_diario` cuadra `unidades` con `sales`.

Notas:

- `fecha` = día de creación del pedido o de la venta; `fecha_entrega` = día de entrega. Las entregas se fechan por el día de entrega para que el P90 de un día no cambie después.
- `nivel_descuento`: `0%`, `5-15%`, `20%`, `30-50%` (y `sin_lineas` para los 183 pedidos sin líneas válidas). En `kpi_pedidos_diario` es el descuento máximo de las líneas del pedido.
- `entregas_diario` solo tiene pedidos online (web, app, marketplace): en tienda la entrega es inmediata.
- `margen_contribucion_eur` = ingresos − coste variable (incluye logística), igual que en la Entrega 1. `margen_bruto_eur` = ingreso de la línea − coste de producto (antes de logística).

## Tabla de la fuente externa (Marcos)

| Tabla (`NAME`) | Clave (`KEY`) | Columnas | Filas* |
|---|---|---|---|
| `clima_region_diario` | `fecha`, `region` | `ciudades`, `temp_max_media_c`, `temp_min_media_c`, `precipitacion_media_mm`, `ciudades_con_lluvia`, `dia_lluvia`, `dia_calor`, `pedidos`, `pedidos_tienda`, `pedidos_online`, `ingresos_eur` | 2.676 |

Lee `external_weather` de silver (esquema en `docs/silver_esquema.md`). Sin `TOTALS`: solo entran los días y regiones con clima.

## Tablas operativas (Dani)

| Tabla gold | Clave (`KEY`) | Fuentes silver (`SOURCES`) | Descripción y decisión que apoya |
|---|---|---|---|
| `fulfilment_stages` | `warehouse`, `carrier`, `month` | `fulfilment_events` | P50 y P90 (en horas) de cada etapa (`created -> picked -> packed -> shipped -> delivered`) por almacén, transportista y mes. Detecta cuellos de botella operativos. |
| `wip_diario` | `day` | `fulfilment_events`, `orders` | Pedidos activos en curso al cierre de cada día (excluyendo pedidos cancelados). Dimensiona carga diaria de almacén y reparto. |
| `stock_risk` | `store_id`, `product_id` | `inventory_weekly`, `sales`, `products` | Cobertura en semanas, probabilidad de rotura, margen en riesgo (€) y unidades recomendadas a reponer por tienda y SKU. |
| `cohorts_retention` | `acquisition_channel`, `cohort_month`, `month_offset` | `orders`, `customers` | Porcentaje de retención mensual por cohorte de alta y canal de adquisición. Base para campañas de reactivación y modelo de churn (Entrega 3). |
| `tickets_support` | `ticket_id` | `tickets` | Tickets de atención al cliente clasificados por `category` y `priority`, con `customer_id` y `text_masked` ya seudonimizados. Usado por el rol de soporte. |
