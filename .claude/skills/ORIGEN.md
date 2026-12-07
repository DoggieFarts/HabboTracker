# Origen de las skills de terceros

## reflect

- Archivo: `.claude/skills/reflect/SKILL.md`, copiado sin cambios.
- Fuente: [NeoLabHQ/context-engineering-kit](https://github.com/NeoLabHQ/context-engineering-kit), archivo `skills/reflect/SKILL.md` en el commit `23e2428e809d77717f8acc9659c374a3a1fcb93e`.
- Licencia: GPL-3.0, en `.claude/skills/LICENSE-context-engineering-kit`.
- Uso: `/reflect` en una sesión nueva de Claude Code abierta en este repo (las skills se leen al arrancar).

## frontend-ui-engineering

- Archivos: `.claude/skills/frontend-ui-engineering/SKILL.md` y `references/shared/accessibility-checklist.md`, copiados sin cambios.
- Fuente: [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills), carpeta `skills/frontend-ui-engineering`, rama principal al 6 de diciembre de 2026.
- Licencia: MIT, en `.claude/skills/LICENSE-agent-skills`.
- Uso: `/frontend-ui-engineering` al mejorar la página (accesibilidad, responsive, estados vacíos y de error, sin "estética de IA").

## ponytail

No vive en el repo: es un plugin. En claude.ai/customize/plugins agrega el marketplace `DietrichGebert/ponytail` y activa el plugin **ponytail**; en Claude Code de tu PC: `/plugin marketplace add DietrichGebert/ponytail` y `/plugin install ponytail@ponytail`.

## redesign-existing-projects

- Archivo: `.claude/skills/redesign-existing-projects/SKILL.md`, copiado sin cambios.
- Fuente: la copia de [nexu-io/open-design](https://github.com/nexu-io/open-design) de la skill de [Leonxlnx/taste-skill](https://github.com/Leonxlnx/taste-skill) (en el repo original ahora vive dentro de `design-taste-frontend`, pensada para sitios de empresa; esta versión suelta sirve mejor para rediseñar una página que ya existe), al 6 de diciembre de 2026.
- Licencia: MIT, en `.claude/skills/LICENSE-taste-skill`.
- Uso: `/redesign-existing-projects` para auditar la página y subirle el nivel sin romper lo que hace. Algunas reglas son para sitios de marketing (fotos de fondo, aviso de cookies, enlaces legales) y no aplican a un tablero de datos.

## business-intelligence

- Archivos: `.claude/skills/business-intelligence/` (`SKILL.md`, `scripts/` y `assets/`), copiados sin cambios.
- Fuente: [borghei/Claude-Skills](https://github.com/borghei/Claude-Skills), carpeta `data-analytics/business-intelligence` en el commit `8af464db1719d78007b18bb60079f805ab857739`.
- Licencia: MIT con Commons Clause (no permite vender la skill ni un servicio cuyo valor venga de ella), en `.claude/skills/LICENSE-borghei-claude-skills`.
- Uso: `/business-intelligence` para revisar definiciones de métricas y páginas como tableros. Los scripts solo usan la biblioteca estándar de Python y leen archivos locales:
  - `python3 .claude/skills/business-intelligence/scripts/metric_validator.py --definitions docs/metricas.json --strict`
  - `python3 .claude/skills/business-intelligence/scripts/dashboard_reviewer.py docs/tablero-portada.json`
  - `python3 .claude/skills/business-intelligence/scripts/dashboard_reviewer.py docs/tablero-salidas.json`

## data-analysis

- Archivos: `.claude/skills/data-analysis/` (`SKILL.md` y `references/`), copiados sin cambios.
- Fuente: [akillness/jeo-skills](https://github.com/akillness/jeo-skills), carpeta `.agent-skills/data-analysis` en el commit `0b7e57c276493378e27444c891ef3b016a948a10`.
- Licencia: MIT, en `.claude/skills/LICENSE-jeo-skills`.
- Uso: `/data-analysis` para revisar un análisis con el orden pregunta → confianza en los datos → análisis → hallazgos con evidencia y advertencias.
