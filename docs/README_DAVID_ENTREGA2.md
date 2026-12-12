# David — Entrega 2 · Seguridad del warehouse

**Rama:** `david-entrega2` (crear desde `main` actualizado). Añadir los SQL en `sql/` sin modificar los archivos de los compañeros.

**Dependencias:** Snowflake Enterprise, warehouse `NOVARETAIL_WH` (script de Marcos), y tablas `TICKETS_SUPPORT` cargadas por Dani mediante `uv run novaretail load`. Los nombres de base de datos y esquema se toman del `.env` local, que no debe subirse.

1. Revisar `SNOWFLAKE_DATABASE` y `SNOWFLAKE_SCHEMA` con Dani. Ajustar los valores de `NR_DATABASE`, `NR_SCHEMA` en `01_roles_enmascarado.sql`; ajustar los `USE` en `02_verificacion_roles.sql`.
2. En un entorno Snowflake de pruebas, conceder los permisos administrativos necesarios y ejecutar `01_roles_enmascarado.sql` **después** de cargar las tablas gold. Las políticas `IF NOT EXISTS` son reaplicables si no se ha cambiado su definición. Consultar el procedimiento de cambios si se modifica una política ya existente.
3. Asignar los roles a usuarios de prueba distintos (no usar privilegios administrativos para la evidencia). Ejecutar `02_verificacion_roles.sql` por bloques, uno por rol.
4. Capturar para el Word la misma consulta desde `NR_SOPORTE` y `NR_ANALISIS`, y verificar denegación de consulta a tablas de negocio desde soporte. No compartir capturas con datos personales reales.
5. Revisar la matriz de acceso con el grupo; los roles son roles Snowflake **de consulta**. La identidad técnica que hace la carga requiere permisos de escritura propios y no se eleva automáticamente.

**Cautelas:** El uso de `GRANT SELECT ON ALL/FUTURE TABLES IN SCHEMA` presupone que el esquema está reservado a gold. Si no es así, hay que sustituirlo por `GRANT SELECT` tabla por tabla. Las masking policies protegen columnas específicas, no proporcionan seguridad a nivel de fila. Un agente de soporte con SELECT en `TICKETS_SUPPORT` puede leer todos los tickets, aunque estén seudonimizados: el filtrado por caso asignado requeriría una row access policy adicional.

**Verificaciones locales:** los scripts pueden revisarse como texto/estructura, pero no se pueden afirmar ejecuciones reales de Snowflake sin credenciales ni un usuario de pruebas. **No marcar capturas como realizadas** hasta ejecutar los dos bloques en Snowflake.

Documentación de referencia: https://docs.snowflake.com/en/sql-reference/sql/create-masking-policy ; https://docs.snowflake.com/en/sql-reference/sql/alter-table-column ; https://docs.snowflake.com/en/sql-reference/functions/is_role_in_session
