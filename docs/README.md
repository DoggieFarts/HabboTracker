# Definiciones de métricas y tableros

- `metricas.json`: cómo se calcula cada número que muestra la página (precio justo, ventas por día, lo normal para comprar y para vender, precio de lanzamiento, probabilidad de seguir arriba, cobertura del rango). Si cambias un cálculo, cambia aquí su definición.
- `tablero-portada.json` y `tablero-salidas.json`: la portada y la pestaña Salidas descritas como tableros, para revisarlas con la skill `business-intelligence`.

Revisión (sin red, solo Python):

```
python3 .claude/skills/business-intelligence/scripts/metric_validator.py --definitions docs/metricas.json --strict
python3 .claude/skills/business-intelligence/scripts/dashboard_reviewer.py docs/tablero-portada.json
python3 .claude/skills/business-intelligence/scripts/dashboard_reviewer.py docs/tablero-salidas.json
```
