# Plan de llenado Summit

Plan día por día de la torre Summit (verticales en 4 tandas y losas por sector) desde la losa N107 hasta la N126, con vista 3D y pedidos a Cielo Azul.

Página: https://joelgra08.github.io/plan-summit/

## Viento (viento/)

Reporte de viento para la grúa: https://joelgra08.github.io/plan-summit/viento/

- `.github/workflows/viento.yml` lo genera de lunes a viernes a las 05:45 (hoy) y 18:30 (próximo día hábil).
- `viento/generar.py` toma el pronóstico de Open-Meteo, calcula la ráfaga a la altura de la grúa (losa del plan + 6 m) y dibuja `hoy.png` / `manana.png` (tarjeta + croquis).
- `viento/croquis.py` dibuja la planta de la torre (sectores del plan + viga volada), calles y grúas con las líneas de viento; si el viento rota 45° o más entre mañana y tarde, salen dos croquis.
- Límites en `generar.py`: grúa parada desde 45 km/h, cuidado desde 38. Ubicación: `LAT`, `LON`.
- Probar sin internet: `python viento/generar.py hoy --demo`.
