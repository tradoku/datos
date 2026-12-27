"""Espera a la hora de cada publicación, lee la cifra en cuanto sale y prepara publico/calendario.json.
Lo arranca GitHub unos minutos antes; si no hay nada cerca, termina en segundos.
Para añadir o cambiar fechas, calendario.py. Para probar sin esperar: python vigilar.py --ahora"""
import json, os, sys, time
from datetime import datetime, timedelta
from pathlib import Path
import calendario as C, fuentes as F

AQUI = Path(__file__).resolve().parent
DATOS, SALIDA, REGISTRO = AQUI / 'datos.json', AQUI / 'publico' / 'calendario.json', AQUI / 'registro.csv'
ANTELACION, PACIENCIA, RESCATE = timedelta(minutes=80), timedelta(minutes=45), timedelta(days=5)
GRACIA = 45                    # segundos de espera a otra cifra de la misma hora antes de publicar la primera
ahora = lambda: datetime.now(C.UTC)
dormir = time.sleep


def pendientes(d, t0):
    return sorted((C.momento(t, x), t, x) for t, xs in C.FECHAS.items() if t != 'actas' for x in xs
                  if t0 - RESCATE <= C.momento(t, x) <= t0 + ANTELACION and not C.completo(d, t, x))


def leer(d, grupo):
    """Intenta leer un grupo de publicaciones ya salidas. Devuelve los errores."""
    fallos, bls = [], [g for g in grupo if g[1] in C.BLS]
    if bls:
        try:
            C.anotar_bls(d, F.leer_bls())
        except Exception as e:
            fallos.append(f'BLS: {e}')
    for m, t, x in grupo:
        if t in C.BLS:
            continue
        try:
            v = C.limpiar(t, C.LEER[t](F.periodo(t, m.astimezone(C.NY)), m.astimezone(C.NY)))
            if v:
                d['leidos'][f'{t}-{x}'] = v
        except Exception as e:
            fallos.append(f'{t}-{x}: {e}')
    return fallos


def pausa(seg, bls):
    """Cuánto esperar entre intentos, según los segundos desde la hora de publicación."""
    if bls and not os.environ.get('BLS_KEY', '').strip():
        return 45 if seg < 120 else 180 if seg < 900 else 600          # sin clave solo hay 25 consultas al día
    return (15 if bls else 10) if seg < 600 else 60


def guardar(d, forzar=False):
    """Escribe solo si hay alguna cifra distinta. Devuelve True si hay que publicar."""
    viejo = json.loads(SALIDA.read_text(encoding='utf-8')) if SALIDA.exists() else {}
    nuevo = C.montar(d, ahora())
    if not forzar and viejo.get('eventos') == nuevo['eventos'] and viejo.get('festivos') == nuevo['festivos']:
        return False
    d['revisado'] = nuevo['calendario'] = ahora().isoformat(timespec='seconds')
    DATOS.write_text(json.dumps(d, ensure_ascii=False, indent=1) + '\n', encoding='utf-8', newline='\n')
    SALIDA.parent.mkdir(exist_ok=True)
    SALIDA.write_text(json.dumps(nuevo, ensure_ascii=False, separators=(',', ':')), encoding='utf-8', newline='\n')
    return True


def vigilar(d):
    """Devuelve (hay que seguir en otra pasada, error)."""
    P = pendientes(d, ahora())
    viejas = [g for g in P if ahora() - g[0] > PACIENCIA]
    if viejas:                                                   # se quedó sin leer otro día: un intento y listo
        for f in leer(d, viejas):
            print('::warning::' + f)
    P = [g for g in P if g not in viejas]
    primera, ult = None, {}
    while P:
        t0 = ahora()
        salidas = [g for g in P if g[0] <= t0]
        if not salidas:
            if primera:
                break                                            # publicar ya; lo siguiente, en otra pasada
            falta = (P[0][0] - t0).total_seconds()
            print(f'{t0:%H:%M:%S} UTC · faltan {falta/60:.1f} min para {P[0][1]}', flush=True)
            dormir(min(falta + 1, 600))
            continue
        toca = []
        for es_bls in (True, False):
            g = [x for x in salidas if (x[1] in C.BLS) == es_bls]
            if g and (es_bls not in ult or (t0 - ult[es_bls]).total_seconds() >= pausa((t0 - g[0][0]).total_seconds(), es_bls)):
                toca, ult[es_bls] = toca + g, t0
        for f in leer(d, toca) if toca else []:
            print(f'{ahora():%H:%M:%S}', f, flush=True)
        for g in [g for g in toca if C.completo(d, g[1], g[2])]:
            seg = round((ahora() - g[0]).total_seconds())
            print(f'{ahora():%H:%M:%S} LEÍDO {g[1]}-{g[2]} a los {seg} s', flush=True)
            nuevo = not REGISTRO.exists()
            with REGISTRO.open('a', encoding='utf-8', newline='\n') as f:
                f.write(('publicacion,segundos_tras_la_hora\n' if nuevo else '') + f'{g[1]}-{g[2]},{seg}\n')
            P.remove(g)
            primera = primera or ahora()
        if primera and (ahora() - primera).total_seconds() >= GRACIA:
            break
        tarde = [g for g in P if ahora() - g[0] > PACIENCIA]
        if tarde:
            return False, 'Sin cifra después de 45 minutos: ' + ', '.join(f'{t}-{x}' for _, t, x in tarde)
        if P:
            dormir(5)
    return bool(P), None


def main():
    d = json.loads(DATOS.read_text(encoding='utf-8'))
    sigue, error = False, None
    if '--ahora' in sys.argv or ahora() - datetime.fromisoformat(d['revisado']) > timedelta(days=7):
        pasadas = [g for g in pendientes(d, ahora()) if g[0] <= ahora()]
        for f in leer(d, pasadas + [(None, 'ipc', None)]):       # repaso semanal: entran las correcciones
            print('::warning::' + f)
        publicar = guardar(d, forzar=True)
        sigue = bool(pendientes(d, ahora()))
    else:
        sigue, error = vigilar(d)
        publicar = guardar(d)
    if error:
        print('::error::' + error)
    print('publicar:', publicar, '· sigue:', sigue)
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a') as f:
            f.write(f"publicar={'si' if publicar else 'no'}\nsigue={'si' if sigue else 'no'}\nerror={'si' if error else 'no'}\n")


if __name__ == '__main__':
    main()
