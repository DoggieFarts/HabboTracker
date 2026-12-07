# Auditoría de pronóstico — Salidas de tienda [Audit]
_Auditado el 2026-12-07. Pronóstico: precio de un furni recién salido de la tienda a 7 y 30 días = precio de lanzamiento × distribución de precio/lanzamiento de las salidas anteriores (habbo.es, 195 salidas en 2 años); rango 10–90 y probabilidad de seguir en el precio en vivo.
Decisión que depende de él: la tarjeta "Salió de la tienda" de la ficha y la señal "Para vender" de recién salidos (vender ahora o esperar).
Qué se tenía: `salidas.json` publicado el 2026-12-07 18:20 UTC; backtest walk-forward reconstruido con la misma regla de la página (`inputs/2026-12-07-backtest-salidas.py` → `inputs/2026-12-07-backtest-salidas.json`): 158 casos a 7 días, 119 a 30.
Solo lectura: calculado con el kit `forecast_checks.py` sobre ese backtest; no se ajustó ni reentrenó nada._

## Revisiones
| Revisión | Evidencia (calculada / estructural) | Estado | Qué mala decisión provocaría | Dirección de la corrección |
|---|---|---|---|---|
| Fuga de información — datos disponibles y orden | Para cada salida solo se usan salidas cuyo resultado se conocía antes (`salida + h + 3 días < fecha`). Pero el backtest solo incluye salidas **confirmadas al día siguiente** (promedio ≥ 1.2× lanzamiento); la detección en vivo decide el día 0 sin esa confirmación. En 8 de 20 salidas con dato, la oferta más barata pasó 1.3× de 1 a 5 días antes de confirmarse; en 2 el precio regresó (seguía en la tienda). | Latent | Aplicar a un "parece que salió" la precisión medida solo con salidas confirmadas | Medir aparte cómo les fue a las detecciones en vivo no confirmadas, o mostrar el pronóstico completo solo tras confirmar |
| Diseño del backtest — origen móvil | Ventana que crece en el tiempo; cada caso usa solo el pasado | `pass` | — | — |
| Habilidad vs. ingenuo — `mape_vs_naive` | 7 d: pronóstico 0.314 vs. "sigue en el precio del día de salida" 0.463 → **le gana**; vs. "vuelve a su precio de lanzamiento" 0.312 → **no le gana**. 30 d: 0.605 vs. 0.844 (le gana) y vs. 0.485 (**pierde**) | Blocking (para el número "lo más probable") | Presentar "lo más probable 72" como si supiera más que decir "regresa a su precio de lanzamiento" | No presentar la mediana como pronóstico con habilidad mientras no le gane a ese ingenuo; mostrar rango y probabilidad, o validar con una métrica que no castigue de más los pronósticos altos (el MAPE favorece pronósticos bajos) |
| Cobertura del rango — `interval_coverage` | nominal 80%: 7 d = 79.1% (n=158), 30 d = 84.9% (n=119) → honesto | `pass` | — | — |
| Deriva — `error_trend` | 7 d: estable (pendiente relativa −0.05); 30 d: mejorando (−0.18). 2025-T4 con error alto a 30 d (1.48) | `pass` | — | Vigilar cada trimestre |
| Dirección (probabilidad de seguir arriba) | Brier 0.209 vs. 0.250 de moneda al aire a 7 días; acertó arriba/abajo del precio de salida 73% (salidas.py) | `pass` (moderado) | — | Es la tasa base de salidas pasadas, no un modelo por furni: no prometer más |
| Agrupamiento por campaña | 195 salidas en 153 fechas; mediana a 7 d igual con una por fecha (1.275 vs. 1.268) | Advisory | Exagerar cuánta evidencia independiente hay | Citar n de fechas, no solo de furnis |

## Por verificar (paste-back)
- Precisión de las detecciones **en vivo sin confirmar**: guardar cada detección en vivo (fecha, furni, precio) y, a 7 y 30 días, correr `interval_coverage` y `mape_vs_naive` solo con ellas. Queda `unverified` hasta tener esos datos.
- ~~Métrica de error en escala logarítmica para el número "lo más probable"~~ → **corrida el 2026-12-07** (mismo backtest, |log(pronóstico/real)|): 7 d: lo más probable 0.288, regresa a lanzamiento 0.359, se queda en el precio de salida 0.328; 30 d: 0.422, 0.431 y 0.479. Sesgo medio: lo más probable −0.01 (7 d) y +0.02 (30 d); regresa a lanzamiento −0.25 y −0.22. El MAPE premiaba al ingenuo de lanzamiento por quedarse bajo. **Resultado: a 7 días el número sí tiene habilidad; a 30 días no.**

## Veredicto
**Actualizado 2026-12-07, después de la métrica logarítmica: `trustworthy` a 7 días; a 30 días solo rango y probabilidad.** La página dejó de mostrar "lo más probable" a 30 días. Sigue pendiente medir las detecciones en vivo (se guardan desde ahora en `salidas_en_vivo.json`).

Veredicto original: **`hold-pending-checks`** — el rango (80%) y la probabilidad de seguir arriba son honestos y le ganan a "se queda en el precio de hoy", que es la decisión de vender o esperar. Pero el número **"lo más probable"** no le gana a "regresa a su precio de lanzamiento" (7 d empate, 30 d peor), y la detección en vivo se aplica a casos que el backtest no incluye.

**Volver a auditar cuando:** haya 30 detecciones en vivo con su resultado a 7 días, o cambie la regla de detección (1.3× / 1.2× / 40 días / 20 ventas al día), o pasen 3 meses (2027-03-07).

**Decisión del dueño:** David puede seguir sin estas correcciones. Si lo hace, se anota en `decisions.md` con fecha y motivo y la página sigue mostrando el pronóstico con la advertencia.

## Ruta
- Corregir cómo se muestra "lo más probable" y probar con la métrica nueva → decisión de diseño de David.
- Detecciones en vivo → registrar y re-auditar con este mismo kit.
