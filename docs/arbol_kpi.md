# Árbol de KPI (borrador para la sesión 11)

Borrador de Marcos para no rehacer gold en la sesión 11. Cada KPI sale de una tabla gold que ya existe; los objetivos están en `kpi_objetivos` y las alertas en `kpi_alertas_diario`. El linaje de cada KPI está en el README.

- **Lagging (resultado):** lo que mide dirección cada mes. Llega tarde: cuando se mueve, el daño ya está hecho.
- **Leading (adelantado):** se mueve antes que el resultado y deja tiempo para actuar.
- **Guardrail (límite):** no se busca mejorarlo, solo que no empeore mientras se empujan los demás (p. ej. bajar descuentos sin disparar las devoluciones).
- **Palanca:** la decisión concreta que cambia el KPI y quién la toma.

```mermaid
flowchart LR
    MC["Margen de contribución neto (€)<br/>LAGGING · Dirección"]
    IN["Ingresos netos (€)<br/>lagging"]
    MP["Margen de contribución %<br/>lagging · objetivo ≥ 20 %"]
    PE["Pedidos<br/>lagging"]
    CA["Tasa de cancelación<br/>leading · ≤ 2,5 %"]
    DE["Tasa de devolución<br/>guardrail · ≤ 12 %"]
    DA["Peso del descuento ≥ 30 %<br/>guardrail · ≤ 15 %"]
    PU["Puntualidad online<br/>leading · ≥ 85 %"]
    P90["P90 de entrega<br/>leading · ≤ 96 h"]
    RO["Riesgo de rotura<br/>leading · gold de Dani"]
    TK["Tickets por retraso<br/>leading · gold de Dani"]

    MC --> IN & MP
    IN --> PE & CA & DE
    MP --> DA
    PE --> RO
    CA --> PU
    PU --> P90
    TK -.-> PU

    L1(["Palanca: tope de descuento 20-30 %<br/>Comercial"]) -.-> DA
    L2(["Palanca: transportista y capacidad de almacén<br/>Operaciones"]) -.-> P90
    L3(["Palanca: reposición anticipada<br/>Compras"]) -.-> RO
    L4(["Palanca: intervenir pedidos en riesgo hoy<br/>Operaciones"]) -.-> CA
```

| KPI | Tipo | Proceso | Objetivo y alerta | Tabla gold | Palanca (responsable) |
|---|---|---|---|---|---|
| Margen de contribución neto (€) | lagging | Pedido | — (se sigue la tendencia mensual) | `kpi_pedidos_diario` | Resultado de todas las demás |
| Margen de contribución % | lagging | Pedido | ≥ 20 %, 7 días seguidos | `kpi_pedidos_diario` | Tope de descuento, precio de marketplace (Comercial / Finanzas) |
| Peso del descuento ≥ 30 % en ingresos | guardrail | Pedido | ≤ 15 %, 7 días seguidos | `margen_descuento_diario` | Tope de descuento del 20-30 % (Comercial) |
| Tasa de cancelación | leading | Pedido | ≤ 2,5 %, 3 días seguidos | `kpi_pedidos_diario` | Intervenir hoy los pedidos en riesgo (Operaciones) |
| Puntualidad online | leading | Entrega | ≥ 85 %, 3 días seguidos (meta a medio plazo: 90 %) | `entregas_diario` | Transportista y capacidad de almacén (Operaciones) |
| P90 de horas hasta la entrega | leading | Entrega | ≤ 96 h, 3 días seguidos | `entregas_diario` | Transportista y capacidad de almacén (Operaciones) |
| Tasa de devolución | guardrail | Entrega | ≤ 12 %, 7 días seguidos | `kpi_pedidos_diario` | Que bajar descuentos o cambiar de transportista no la empeore (Comercial / Operaciones) |
| Riesgo de rotura | leading | Inventario | Pendiente (Dani) | gold de inventario (Dani) | Reposición anticipada (Compras) |
| Tickets por retraso | leading | Soporte | Pendiente (Dani) | gold de tickets (Dani) | Priorizar tickets y avisar al cliente (Soporte) |

## Pendiente para la sesión 11

- Validar los objetivos con cada responsable (ahora son propuestas del grupo calibradas con 2025-2026).
- Añadir los KPI operativos de Dani (rotura, WIP, tickets) con su objetivo en `kpi_objetivos`.
- Decidir si las alertas se calculan también por canal y región (hoy son para el total de la empresa).
