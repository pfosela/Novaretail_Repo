-- NovaRetail · Warehouse de cómputo y control de coste (Snowflake, Enterprise, AWS EU Frankfurt)
-- Responsable: Marcos. Se ejecuta una vez con ACCOUNTADMIN; se puede volver a aplicar sin efectos (IF NOT EXISTS / OR REPLACE).
-- Los roles y el enmascarado van en el script de David; la carga, en el de Dani.

-- 1) Warehouse X-Small (1 crédito/hora) que se suspende tras 60 s sin consultas y se reanuda solo.
CREATE WAREHOUSE IF NOT EXISTS NOVARETAIL_WH
  WAREHOUSE_SIZE = 'XSMALL'
  AUTO_SUSPEND = 60          -- segundos sin actividad antes de suspender: no se paga cómputo parado
  AUTO_RESUME = TRUE
  INITIALLY_SUSPENDED = TRUE
  COMMENT = 'NovaRetail: carga diaria de gold, dashboard y análisis';

ALTER WAREHOUSE NOVARETAIL_WH SET AUTO_SUSPEND = 60 AUTO_RESUME = TRUE;   -- por si ya existía con otro valor

-- 2) Tope de gasto: monitor de 30 créditos al mes (doble del escenario base de 4.6).
--    Avisa al 80 % y suspende el warehouse al 100 %, para que un error no dispare la factura.
CREATE OR REPLACE RESOURCE MONITOR NOVARETAIL_RM
  WITH CREDIT_QUOTA = 30
  FREQUENCY = MONTHLY
  START_TIMESTAMP = IMMEDIATELY
  TRIGGERS
    ON 80 PERCENT DO NOTIFY
    ON 100 PERCENT DO SUSPEND;

ALTER WAREHOUSE NOVARETAIL_WH SET RESOURCE_MONITOR = NOVARETAIL_RM;

-- 3) Comprobación para la memoria (captura en 4.6): tamaño, auto-suspend y monitor.
SHOW WAREHOUSES LIKE 'NOVARETAIL_WH';

-- 4) Consumo real del mes (en créditos), para contrastar con la estimación de 4.6.
--    ACCOUNT_USAGE tiene hasta 3 h de retraso.
SELECT warehouse_name,
       DATE_TRUNC('month', start_time)      AS mes,
       ROUND(SUM(credits_used), 3)          AS creditos
FROM snowflake.account_usage.warehouse_metering_history
WHERE warehouse_name = 'NOVARETAIL_WH'
GROUP BY 1, 2
ORDER BY 2;
