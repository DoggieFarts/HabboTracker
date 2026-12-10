# Furnómetro

Rastreador público de precios del Mercadillo de Habbo (por ejemplo `habbo.es` y `habbo.com`), solo de furnis que se compran con créditos. Todo corre gratis en GitHub: Actions consulta los precios y GitHub Pages muestra la página en habbomarket.live. Antes se llamaba Mercadillo / HabboTracker.

## El veredicto del Furnómetro

Cada furni lleva un sello con la mascota (una moneda de crédito con un medidor; la aguja apunta hacia donde va el precio):

- **COMPRA** (aguja a la derecha): la misma regla que "buen momento para comprar" (ver abajo), con precio en vivo reciente.
- **VENDE** (aguja a la izquierda): la misma regla que "buen momento para vender", o un recién salido de la tienda cuyo pronóstico a 7 días dice que lo más probable es que baje (menos de 40% de seguir en su precio, con los mínimos de 10% y 5 créditos). Para este segundo caso basta el precio de la última actualización: el cuadro de la salida de tienda ya lo decía con ese precio.
- **ESPERA** (aguja al centro): todo lo demás: precio cerca de lo normal, precio justo dudoso, sin precio en vivo reciente o sin ventas recientes.

El sello sale en la ficha (grande, con la razón), en Explorar, en Salidas de tienda y en "Buen momento ahora". En el celular, en las tablas, la mascota va en la esquina del icono del furni.

## Qué tiene

- **Diseño:** oscuro por defecto y claro con el botón del encabezado (se guarda en el navegador). Letra Geist y cifras en Geist Mono; un solo color de marca, el dorado de los créditos. La ficha de un furni es una página completa.
- **Inicio:** Buscador grande, accesos por categoría (Raros, Ropa, Navidad, Halloween, Club, Menos de 50 créditos; salen del código de cada furni) y filas que se deslizan: "Buen momento ahora" (los 2 mejores para comprar y para vender, en vivo), "Abajo de su precio justo", "Lo más vendido" y "Recién llegados"; al final, el índice del mercado y el estado de los datos. En el celular, barra flotante abajo. Es un sitio de fans y lo dice en la página: no está afiliado a Habbo ni a Sulake.
- **Explorar:** todos los furnis con ventas (y los que no se han vendido en 30 días ni tienen ofertas pero sí se vendieron alguna vez, atenuados con su última venta, como el Huevo Habberge Dragón; se ocultan quitando "Incluir sin ventas recientes"), con su precio justo (mediana de 30 días), rango normal, minigráfica de 30 días y días para revender. Buscador de los ~18,000 furnis de cada hotel, con filtro por categoría.
- **Lanzamientos:** furnis nuevos de los últimos 30 días y cuánto han bajado desde su máximo.
- **Presupuesto:** arma una lista de compras según tus créditos y en cuánto quieres revender.
- **Gangas (en vivo):** furnis publicados muy por debajo de su precio justo que se venden lo bastante seguido para revenderlos pronto. Cada visitante ajusta sus filtros (descuento, ganancia, días para revender, ventas por día, precio máximo) y se guardan en su navegador; los valores de inicio salen de `vigia` en `avisos.json`. Los raros sin ventas en el último mes no entran: no hay un precio justo confiable con qué compararlos.
- **Últimas 48 horas y buen momento para vender (en vivo):** en el detalle de cada uno de los 500 más vendidos, la oferta más barata y las ofertas abiertas cada 5 minutos. Marca "buen momento para vender" cuando lo que recibirías al precio en vivo (ya sin comisión) está al menos 10% y 5 créditos arriba de lo normal (el mayor entre el precio justo y la mediana de los últimos 7 días con ventas, para no avisar cuando el precio solo subió de nivel), las ofertas abiertas bajaron al menos 20% contra hace 6 horas y en el último mes hubo un día cuyo promedio de venta llegó al 70% del precio en vivo (si no, puede ser la única oferta cara que quedó después de que compraron las baratas). También entran los recién salidos de la tienda cuyo pronóstico a 7 días dice que lo más probable es que baje (menos de 40% de seguir en el precio en vivo), con los mismos mínimos de 10% y 5 créditos contra lo más probable. Al revés, marca "buen momento para comprar" cuando revenderlo a lo normal tomado por lo bajo (el menor entre el precio justo, la mediana de los últimos 7 días y el promedio de su último día con ventas, para no comprar algo que se está desplomando), ya sin comisión, deja al menos 10% y 5 créditos sobre el precio en vivo; ahí basta con el precio, porque una oferta barata se compra en minutos. Las dos listas están en la pestaña En vivo.
- **Radar:** furnis cuyas señales (menos ofertas, más ventas, tendencia, caídas que se corrigen) solían venir antes de una subida. Compiten tres modelos: señales lineales, XGBoost (~20 señales, incluido el precio en el otro hotel) y la mezcla de ambos. Se prueban en cada actualización contra el último año sin mirar el futuro, comprando en los 3 días *siguientes* a la señal, y solo se recomienda si el mejor le gana al mercado con claridad y además deja ganancia.
- **Salidas de tienda:** Habbo no publica cuándo quita un furni de la tienda, así que se deduce del precio: mientras está a la venta, el precio del Mercadillo se queda pegado al de la tienda; cuando el promedio del día llega a 1.3 veces su precio de lanzamiento (mediana de sus primeros 3 días con ventas) y al día siguiente sigue arriba, cuenta como salida (solo furnis que se vendían al menos 20 veces al día). Un lanzamiento reciente cuya oferta más barata ya está 1.3 veces arriba se marca en el momento con el precio en vivo como "parece que salió" hasta que lo confirme el promedio del día: en 8 de 20 salidas pasadas con ese dato, la oferta más barata ya pasaba 1.3 veces de 1 a 5 días antes de la confirmación, casi siempre justo antes de salir. Esas detecciones se guardan en `salidas_en_vivo.json` (con el precio del servidor en vivo en cada corrida) y, al cumplir 7 y 30 días, se mide cuántas se confirmaron y qué tan bien les fue al rango y a la dirección. "Lo más probable" solo se muestra a 7 días: medido con error en escala logarítmica le gana a "regresa a su lanzamiento" a 7 días y empata a 30. En la ficha de un furni que salió hace menos de 30 días aparece qué tan probable es que en 7 y 30 días siga arriba del precio actual, lo más probable y el rango de 80%, sacado de todas las salidas de los últimos 2 años; su precio justo se marca "de tienda" y ya no se usa para gangas ni para las señales que dependen de lo normal. La pestaña Salidas muestra los recién salidos y cómo les fue a los anteriores. Se probó sin mirar el futuro: separar por tipo de furni, tamaño del salto o volumen no mejoró el pronóstico, y tomar como base el precio de lanzamiento se equivocó menos que el del día de la salida.
- **Índice del mercado:** cómo se mueve el precio del furni típico contra su propio nivel de los últimos dos años, con su cambio a 7, 30 y 90 días.
- **Pronóstico por furni:** rango probable del precio dentro de 14 días (XGBoost por cuantiles) y la probabilidad de ganar si compras al precio actual, ya con comisión. Se dibuja en la gráfica del detalle.
- **Historial de 2 años** por furni, traído de habboapi.site. La gráfica muestra los datos de cada día al pasar el mouse y tiene rangos de 7 días a todo el historial.
- **Gráfica del historial:** la línea principal (dorada, en escalones) es la oferta más barata de cada día, también los días sin ventas; se guarda desde el 30 sep 2026, antes solo hay precio medio de venta. El precio medio de venta va punteado, con un punto por día con ventas. Abajo, en su propia franja, las piezas vendidas por día. Si un día raro pasa de 1.5 veces el percentil 90 de los precios del periodo, el eje se corta en 1.3 veces ese percentil (marcado con dos rayitas) y los picos llevan una flechita arriba; el valor real sale al pasar el mouse.

## Archivos

| Archivo | Para qué sirve |
|---|---|
| `index.html` | La página. |
| `recolector.py` | Consulta precios en Habbo. No guarda furnis NFT (código con "nft"): no se compran con créditos. Guarda los que no tienen ventas en 30 días si alguna vez se vendieron. Prueba: `python -m unittest test_recolector`. |
| `historial.py` | Rellena el historial de 2 años desde habboapi.site. |
| `prediccion.py` | El radar: calcula señales, prueba los modelos contra el último año y publica recomendaciones solo si le ganan al mercado. Escribe `prediccion.json` y `pronostico.json`. |
| `salidas.py` | Detecta las salidas de tienda y mide qué pasó con el precio después. Escribe `salidas.json` y guarda las detecciones en vivo en `salidas_en_vivo.json`. Prueba: `python -m unittest test_salidas`. |
| `modelo.py` | Índice del mercado, retador XGBoost y pronóstico por cuantiles. Si `xgboost` no está instalado, el radar sigue solo con las señales lineales. |
| `publicar.sh` | Publica los datos en la rama `datos`, que es la que muestra Pages. |
| `avisos.json` | Configuración: hoteles, comisión del Mercadillo y dirección de los precios en vivo. |
| `en_vivo.py` | Corre sin parar en una máquina virtual de Azure y mantiene los precios en vivo y la gráfica de 48 horas. |
| `test_en_vivo.py` | Prueba sin red de los lotes y la gráfica de 48 horas: `python -m unittest test_en_vivo`. |
| `azure-cloud-init.yml` | Instala todo en una VM nueva: Python, Caddy con HTTPS y CORS, el servicio con reinicio automático y la descarga diaria de `en_vivo.py`. |
| `.github/workflows/recolectar.yml` | Corre el recolector a las 7 a. m. y 7 p. m. (hora del centro de México). |
| `.github/workflows/historial-completo.yml` | Carga inicial del historial, a mano y una sola vez. |

La rama `datos` la crea el recolector sola y siempre tiene un solo commit. No la edites. Si hay varios hoteles, cada uno vive en su propia carpeta dentro de esa rama.

## Cómo funciona cada corrida

1. Trae los datos guardados de la rama `datos`.
2. Actualiza primero los furnis que llevan más tiempo sin actualizarse (y entre ellos, los que más se venden), con un máximo de 45 minutos.
3. Rellena hasta 30 minutos de historial largo.
4. Publica la página.

La página siempre sigue visible con la última versión publicada mientras una corrida trabaja.

## Precios en vivo

Una máquina virtual de Azure (hoy una **Standard B2ats v2**) corre una instancia de `en_vivo.py` por hotel todo el tiempo:

- Toma la lista de furnis de `indice.json` en la página publicada del hotel correspondiente.
- Pide hasta 25 furnis de piso y 25 de pared por consulta, lo máximo que acepta Habbo (si algún día rechaza el lote, vuelve sola a 20). `recolector.py` hace lo mismo.
- Refresca los 500 más vendidos lo más rápido que Habbo permite y rota el resto del mercado. Empieza con una consulta cada 3 s y acelera sola mientras Habbo no se queje (hasta `PAUSA_MIN`, 1 s por defecto); si Habbo responde 429, frena y no vuelve a ese ritmo durante una hora.
- Escribe `vivo.json` cada 10 segundos, que Caddy entrega por HTTPS con certificado automático. Si `HOTEL` está definido en `/etc/mercadillo.env`, el archivo se llama `vivo-<hotel>.json`; el nombre tiene que coincidir con `en_vivo_url` en `avisos.json`.

- Cada 5 minutos resume a los 500 más vendidos (oferta más barata del intervalo y ofertas abiertas al cierre) y escribe las últimas 48 horas de cada uno en `intradia/<room|wall>/<clase>.json`, junto a `vivo.json`. En `vivo.json` agrega `offers_6h` (ofertas abiertas de hace ~6 h, para la señal de venta) e `intradia` (la carpeta). Al reiniciar, rehace las 48 horas con las lecturas guardadas. Caddy tiene que servir también `intradia/`; si no, la página simplemente no muestra la gráfica. En una VM con un Caddyfile propio, basta con agregar dentro del bloque del sitio:

  ```
  handle /intradia/* {
  	root * /var/lib/mercadillo
  	file_server
  }
  ```

La página lo consulta cada 15 segundos (solo con la pestaña visible; si el archivo no cambió, el navegador no lo vuelve a descargar) cuando `en_vivo_url` está en `avisos.json`. Si la máquina no responde, la página sigue con los datos publicados por GitHub.

Para una VM nueva, pega `azure-cloud-init.yml` en "Datos personalizados" al crearla (abre los puertos 80 y 443 y revisa el nombre DNS que trae el Caddyfile).

La máquina baja la versión más reciente de `en_vivo.py` desde el repo cada día a las 10:00 UTC, así que para actualizarla basta con cambiar el archivo en GitHub.

## Lecturas guardadas (para el modelo del mismo día)

`en_vivo.py` guarda cada lectura (hora, furni, oferta más barata, ofertas abiertas) en `/var/lib/mercadillo/historial[-hotel]/AAAA-MM-DD.csv.gz`: de ~4 MB por día (una consulta cada 5 s) a ~21 MB por día (una por segundo), y borra lo que tenga más de `GUARDAR_DIAS` (120 por defecto). Con 4 a 8 semanas de lecturas se podrá entrenar y probar un modelo de reventa el mismo día; antes de eso no hay datos para hacerlo bien.
