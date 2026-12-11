# Esquema de la capa gold

Todas las tablas se generan en `data/gold/<tabla>.parquet` mediante `uv run novaretail pipeline`.
Cada módulo en `src/novaretail/gold/` define `NAME`, `KEY`, `SOURCES` y `build(silver) -> DataFrame`.

## Tablas operativas (Responsable: Dani)

| Tabla gold | Clave (`KEY`) | Fuentes silver (`SOURCES`) | Descripción y decisión que apoya |
|---|---|---|---|
| `fulfilment_stages` | `warehouse`, `carrier`, `month` | `fulfilment_events` | P50 y P90 (en horas) de cada etapa (`created -> picked -> packed -> shipped -> delivered`) por almacén, transportista y mes. Detecta cuellos de botella operativos. |
| `wip_diario` | `day` | `fulfilment_events`, `orders` | Pedidos activos en curso al cierre de cada día (excluyendo pedidos cancelados). Dimensiona carga diaria de almacén y reparto. |
| `stock_risk` | `store_id`, `product_id` | `inventory_weekly`, `sales`, `products` | Cobertura en semanas, probabilidad de rotura, margen en riesgo (€) y unidades recomendadas a reponer por tienda y SKU. |
| `cohorts_retention` | `acquisition_channel`, `cohort_month`, `month_offset` | `orders`, `customers` | Porcentaje de retención mensual por cohorte de alta y canal de adquisición. Base para campañas de reactivación y modelo de churn (Entrega 3). |
| `tickets_support` | `ticket_id` | `tickets` | Tickets de atención al cliente clasificados por `category` y `priority`, con `customer_id` y `text_masked` ya seudonimizados. Usado por el rol de soporte. |
