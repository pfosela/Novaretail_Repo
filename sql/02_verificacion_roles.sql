-- Para obtener capturas reales de la memoria una vez aplicado 01_roles_enmascarado.sql.
-- Cada usuario de prueba debe tener asignado su rol por un administrador.
-- Ejecutar cada bloque con un usuario al que se haya concedido ese rol.
-- Sustituir NOVARETAIL y PUBLIC por los valores reales de SNOWFLAKE_DATABASE/SCHEMA.
USE WAREHOUSE NOVARETAIL_WH;
USE DATABASE NOVARETAIL;
USE SCHEMA PUBLIC;

USE ROLE NR_SOPORTE;
SELECT CURRENT_ROLE() AS rol, TICKET_ID, CUSTOMER_ID, TEXT_MASKED
FROM TICKETS_SUPPORT ORDER BY TICKET_ID LIMIT 3;
-- ESPERADO: seudónimo CP... y texto previamente limpiado (no el original).

USE ROLE NR_ANALISIS;
SELECT CURRENT_ROLE() AS rol, TICKET_ID, CUSTOMER_ID, TEXT_MASKED
FROM TICKETS_SUPPORT ORDER BY TICKET_ID LIMIT 3;
-- ESPERADO: '[ID_RESTRINGIDO]' y '[TEXTO_RESTRINGIDO]'.

USE ROLE NR_DIRECCION;
SELECT CURRENT_ROLE() AS rol, COUNT(*) AS tickets
FROM TICKETS_SUPPORT;
-- ESPERADO: puede obtener agregados, sin detalles de identificadores/textos.

-- Evidencia negativa: con NR_SOPORTE, SELECT sobre tablas de negocio no debe estar permitido.
-- Esta consulta debe FALLAR: ejecutar por separado y capturar el error.
-- USE ROLE NR_SOPORTE;
-- SELECT * FROM KPI_PEDIDOS_DIARIO LIMIT 1;
