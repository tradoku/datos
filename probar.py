"""Comprueba que se pueden leer las cuatro fuentes con publicaciones ya salidas. No cambia nada."""
import json, sys
from pathlib import Path
import calendario as C, fuentes as F

d = json.loads((Path(__file__).parent / 'datos.json').read_text(encoding='utf-8'))
mal = 0
for t, x in C.ANTES.items():
    m = C.momento(t, x)
    try:
        v = C.limpiar(t, C.LEER[t](F.periodo(t, m), m))
        ok = bool(v)
        print(t, 'OK' if ok else 'SIN CIFRA', v, '' if v == d['leidos'][f'{t}-{x}'] else '(distinta de la guardada)')
    except Exception as e:
        ok = False
        print(t, 'ERROR', e)
    mal += not ok
try:
    print('BLS OK', len(F.leer_bls()), 'series')
except Exception as e:
    mal += 1
    print('BLS ERROR', e)
sys.exit(bool(mal))
