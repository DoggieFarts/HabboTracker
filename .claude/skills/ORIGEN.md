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
