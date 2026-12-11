# Esquema de la capa silver

Responsable: Pablo (Persona 2). Estado: **propuesta para acordar en el grupo** (decisión 4 del guion de la Entrega 2).

La capa silver está en `data/clean/` y tiene **un fichero Parquet por tabla**. Es la entrada de todas las tablas gold. Cualquier cambio en este documento se avisa en el grupo antes de hacer el merge, porque las funciones gold de Marcos y Dani dependen de él.

## Reglas comunes

- **Ninguna tabla de silver lleva datos personales en claro.** El nombre, los apellidos, el email y el teléfono de los clientes no llegan a silver.
- **`customer_id` está seudonimizado** en todas las tablas en las que aparece (`orders`, `sales`, `customers` y `tickets`). El seudónimo se calcula con HMAC-SHA256 y la clave `NOVARETAIL_PSEUDO_KEY` del `.env`, y tiene la forma `CP` seguida de 16 caracteres hexadecimales. La columna se sigue llamando `customer_id` y el mismo cliente tiene el mismo seudónimo en todas las tablas, así que los cruces entre tablas funcionan igual que antes.
- Sin `.env` se usa una clave de desarrollo. El pipeline anota qué clave se ha usado en `data/clean/_pseudo_key.json` (`{"key": "dev"}` o `{"key": "env"}`), y la carga al warehouse no sube nada si la clave es la de desarrollo.
- **Fechas.** Las marcas de tiempo son `datetime64`, sin zona horaria, en hora de Madrid. Las fechas sin hora son `datetime64` a medianoche.
- **Importes.** Siempre en euros, como `float64`, y las columnas terminan en `_eur`.
- Las filas con errores no llegan a silver: se quedan en `data/quarantine/<tabla>.parquet` con su `quarantine_reason`.

## Tablas

### orders · clave `order_id`

Viene de `orders.csv` y pasa por `contracts.clean_orders`.

| Columna | Tipo | Notas |
|---|---|---|
| order_id | str | `NR` + 7 dígitos |
| customer_id | str | seudónimo |
| store | str | `S` + 3 dígitos. Se cruza con `stores.store_id` |
| channel | str | tienda, web, app o marketplace |
| created_ts | datetime | |
| promised_ts | datetime | |
| delivered_ts | datetime, nulo | nulo si el pedido no se ha entregado |
| status | str | delivered, returned, cancelled, shipped, processing o pending |
| revenue_eur | float | > 0 |
| variable_cost_eur | float | ≥ 0 |

### sales · clave `sale_id`

Son las líneas de pedido. Viene de `sales.parquet` y pasa por `contracts.clean_sales`.

| Columna | Tipo | Notas |
|---|---|---|
| sale_id | str | |
| order_id | str | se cruza con `orders` |
| sale_ts | datetime | |
| product_id | str | existe en `products` |
| store_id | str | |
| customer_id | str | seudónimo |
| channel | str | |
| units | int | ≥ 1 |
| unit_price_eur | float | > 0 |
| discount_pct | int | de 0 a 100 |

### fulfilment_events · clave `order_id` + `activity` + `event_ts`

Viene de `fulfilment_events.csv` y pasa por `contracts.clean_events`.

| Columna | Tipo | Notas |
|---|---|---|
| order_id | str | |
| activity | str | created, picked, packed, shipped, delivered o returned |
| event_ts | datetime | |
| resource | str | |
| warehouse | str | |
| carrier | str | |

### inventory_weekly · clave `store_id` + `product_id` + `week`

Viene de `inventory_weekly.parquet` y pasa por `contracts.clean_inventory`.

| Columna | Tipo | Notas |
|---|---|---|
| store_id | str | |
| product_id | str | |
| week | datetime | lunes de la semana |
| on_hand_units | int | ≥ 0 |
| on_order_units | int | ≥ 0 |
| lead_time_days | int | > 0 |

### products · clave `product_id`

Viene de `products.csv`.

| Columna | Tipo | Notas |
|---|---|---|
| product_id | str | |
| product_name | str | |
| category | str | |
| list_price_eur | float | |
| unit_cost_eur | float | |
| supplier_lead_time_days | int | |

### stores · clave `store_id`

Viene de `stores.csv`.

| Columna | Tipo | Notas |
|---|---|---|
| store_id | str | |
| store_name | str | |
| region | str | Norte, Sur, Este o Centro |
| city | str | se cruza con `external_weather.city` |
| format | str | |
| opening_date | datetime | |
| sqm | int | |

### customers · clave `customer_id`

Viene de `customers.csv` y se minimiza al pasar a silver.

| Columna | Tipo | Notas |
|---|---|---|
| customer_id | str | seudónimo |
| age_band | str | tramo de edad calculado a partir de `birth_year`: 18-24, 25-34, 35-44, 45-54, 55-64 o 65+ |
| province_code | str | los dos primeros dígitos del código postal |
| region | str | |
| segment | str | |
| acquisition_channel | str | |
| signup_date | datetime | |

Columnas que **no** pasan a silver: first_name, last_name, email, phone, birth_year y postal_code.

### tickets · clave `ticket_id` (nueva)

Viene de `tickets.json`. Para enmascarar el texto se usa `privacy.mask_tickets` con los clientes y los pedidos de **bronze**, porque hacen falta los nombres, emails y teléfonos en claro para poder reconocerlos dentro del texto. Por eso este paso va antes de minimizar `customers`.

| Columna | Tipo | Notas |
|---|---|---|
| ticket_id | str | |
| created_ts | datetime | |
| channel | str | email, chat, telefono, formulario_web o redes_sociales |
| customer_id | str, nulo | seudónimo del cliente si el ticket se ha podido vincular (por número de pedido, email o teléfono); nulo si no |
| text_masked | str | el texto con los datos personales sustituidos por etiquetas como [NOMBRE], [EMAIL], [TELEFONO], [DIRECCION], [DNI], [IBAN] o [TARJETA] |

La clasificación (categoría y prioridad) **no** va en silver. Se calcula en la tabla gold de tickets, que es de Dani.

### catalog · clave `product_id` (nueva)

Viene de `catalog/page_*.html`, extraído con `ingest.load_catalog`.

| Columna | Tipo | Notas |
|---|---|---|
| product_id | str | |
| product_name | str | |
| category | str | |
| web_price_eur | float | |
| web_old_price_eur | float, nulo | precio anterior si el producto está en oferta |
| web_stock | str | |
| source_page | str | |

### invoices · clave `invoice_number` (nueva)

Viene de `invoices/*.pdf`, extraído con `ingest.load_invoices`.

| Columna | Tipo | Notas |
|---|---|---|
| invoice_number | str | |
| invoice_date | datetime | |
| supplier | str | |
| supplier_cif | str | es un dato de una empresa, no un dato personal |
| base_eur | float | |
| vat_rate | float | 0,21 = 21 % |
| vat_eur | float | |
| total_eur | float | |
| total_cuadra | bool | total = base + IVA (±0,01 €) |
| n_lines | int | |
| file | str | |

### external_weather · clave `city` + `day` (nueva, de Marcos)

Viene de la API de Open-Meteo, validada con el contrato `external_api.DailyWeather`. Marcos se encarga de la ingesta; el pipeline solo la guarda en silver.

| Columna | Tipo | Notas |
|---|---|---|
| city | str | se cruza con `stores.city` |
| day | datetime | |
| temp_max_c | float | |
| temp_min_c | float | |
| precipitation_mm | float | |

## Cómo se construye una tabla gold

Cada tabla gold es un módulo dentro de `src/novaretail/gold/`. El pipeline los encuentra solo, así que **no hay que tocar ningún fichero común** para añadir uno y no hay conflictos al hacer el merge.

```python
# src/novaretail/gold/wip_diario.py
"""WIP diario de pedidos activos. Responsable: Dani."""
import pandas as pd

from novaretail.silver import Silver

NAME = "wip_diario"           # nombre de la tabla en data/gold/ y en el warehouse
KEY = ["day"]                 # clave: los tests de Pablo comprueban que es única
SOURCES = ["orders"]          # tablas de silver que usa (para el linaje del README)
# Opcional: totales que tienen que cuadrar con silver. Si no cuadran, el pipeline se para.
# TOTALS = {"revenue_eur": ("orders", "revenue_eur")}


def build(silver: Silver) -> pd.DataFrame:
    orders = silver["orders"]
    ...
    return df
```

Reglas:

1. `build` recibe `silver`, que es un diccionario `{nombre_de_tabla: DataFrame}`, y devuelve un único DataFrame.
2. `build` solo lee de `silver`. No lee ficheros, no llama a APIs y no escribe nada; de leer y escribir se encarga el pipeline.
3. `NAME`, `KEY` y `SOURCES` son obligatorios. `TOTALS` es opcional, pero conviene ponerlo en las tablas con importes o recuentos (ingresos, pedidos): la suma de cada columna de gold que pongas ahí tiene que coincidir con la de silver, y si no coincide el pipeline se para. Solo sirve para tablas que reparten el total sin filtrar filas. Por ejemplo, ingresos por día y canal sí; P90 de entrega, no.
4. Para probar una tabla gold sin el pipeline completo:

```python
from novaretail import silver
from novaretail.gold import wip_diario

df = wip_diario.build(silver.load())
```
