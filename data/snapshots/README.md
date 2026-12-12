# Respuestas guardadas de fuentes externas

Esta carpeta **sí se sube a Git**: así el pipeline funciona sin red (clon limpio, GitHub Action, profesor).

- `open_meteo_archive.json`: respuesta de la Open-Meteo Historical Weather API para las 12 ciudades con tienda (2025-01-01 a 2026-10-31).

Se crea o actualiza a propósito, con conexión a internet:

```bash
uv run novaretail external --update-snapshot
git add data/snapshots/open_meteo_archive.json
```

Antes de guardarla se comprueban las reglas críticas del contrato (12 ciudades, calendario completo, sin claves duplicadas). Si fallan, no se guarda.
