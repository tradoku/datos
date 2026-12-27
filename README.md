# Datos de Tradoku

Últimas cifras de los principales indicadores económicos de Estados Unidos, leídas de sus fuentes oficiales (BLS, BEA, Oficina del Censo y Reserva Federal) para [MacroSense](https://tradoku.com/macrosense/). Con fines educativos: no sirven para operar.

BLS.gov cannot vouch for the data or analyses derived from these data after the data have been retrieved from BLS.gov.

- `calendario.py`: fechas de las publicaciones. Hay que añadir las de cada año.
- `fuentes.py`: lectura de cada fuente.
- `vigilar.py`: espera a la hora y prepara `publico/calendario.json`.
- `registro.csv`: segundos que tarda cada cifra en leerse desde su hora oficial.
