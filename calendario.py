"""Fechas de 2027 y montaje del calendario que lee MacroSense."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import fuentes as F

NY, UTC = ZoneInfo("America/New_York"), timezone.utc
# Días de enero a diciembre: https://www.whitehouse.gov/wp-content/uploads/2026/10/FY2027-PFEI.pdf (OMB)
PFEI = {'nominas': [8,5,5,2,7,4,2,6,3,8,5,3], 'ipp': [14,12,12,14,13,11,15,10,10,15,12,15], 'ipc': [13,11,10,13,12,10,14,11,14,14,10,10],
        'pce': [28,25,31,29,27,25,29,25,30,28,24,22], 'pib': [28,25,31,29,27,25,29,25,30,28,24,22], 'ventas': [15,17,16,16,14,16,16,16,16,15,16,15]}
# Fed: segundo día de cada reunión. La de octubre (26-27) es de estrategia y no se incluye.
FOMC = [(1,27),(3,17),(4,28),(6,9),(7,28),(9,15),(11,17)]
JOLTS = [date(2027,1,5)]      # añadir las siguientes cuando el BLS las confirme
ANTES = {'pib': date(2026,12,23), 'pce': date(2026,12,23), 'ventas': date(2026,12,16), 'fomc': date(2026,12,9)}
FESTIVOS = ['2027-01-01','2027-01-18','2027-02-15','2027-05-31','2027-06-18','2027-07-05','2027-09-06','2027-10-11','2027-11-11','2027-11-25','2027-12-24','2027-12-31']
MEDIDAS = {'ipc': [('general_anual','%',1),('general_mensual','%',1),('subyacente_anual','%',1),('subyacente_mensual','%',1)], 'ipp': [('mensual','%',1),('anual','%',1)],
           'nominas': [('empleos','empleos',0),('paro','%',1),('salarios_mensual','%',1),('salarios_anual','%',1)], 'jolts': [('vacantes','vacantes',0),('renuncias','%',1)],
           'pce': [('subyacente_mensual','%',1),('subyacente_anual','%',1),('general_anual','%',1)], 'pib': [('crecimiento','%',1)], 'ventas': [('total','%',1)],
           'fomc': [('rango','%',2)], 'actas': []}
HORA = {'fomc': (14,0), 'actas': (14,0), 'jolts': (10,0)}
BLS = ('ipc','ipp','nominas','jolts')
LEER = {'pib': F.de_pib, 'pce': F.de_pce, 'ventas': F.de_ventas, 'fomc': F.de_fed}


def momento(t, d):
    return datetime(d.year, d.month, d.day, *HORA.get(t, (8,30)), tzinfo=NY)


def fechas():
    f = {t: [date(2027, i+1, x) for i, x in enumerate(v)] for t, v in PFEI.items()}
    f['fomc'], f['jolts'] = [date(2027, m, d) for m, d in FOMC], JOLTS
    f['actas'] = [d + timedelta(days=21) for d in [ANTES['fomc']] + f['fomc']]
    return f


FECHAS = fechas()


def creible(c, v):
    """Un valor absurdo suele ser un error de lectura: mejor no publicarlo."""
    if c == 'rango':
        return len(v) == 2 and 0 <= v[0] < v[1] <= 15 and v[1] - v[0] <= .5
    lim = {'empleos': (-3e6, 3e6), 'vacantes': (2e6, 2e7), 'paro': (1, 20), 'renuncias': (.5, 6), 'crecimiento': (-15, 15), 'total': (-12, 12)}
    a, b = lim.get(c, (-3, 3) if c.endswith('mensual') else (-5, 15))
    return a <= v <= b


def limpiar(t, r):
    v = {k: x[0] for k, x in r.items() if x[0] is not None}
    malos = [k for k in v if not creible(k, v[k])]
    if malos:
        raise ValueError(f"{t}: valores increíbles {[(k, v[k]) for k in malos]}")
    return v


def clave_bls(t, p):
    return f'{t}|{p[1]}-{p[2]:02d}'


def anotar_bls(d, s):
    """Guarda todos los periodos del calendario; así entran también las correcciones de cifras anteriores."""
    nuevo = {}
    for t in BLS:
        p0 = F.periodo(t, momento(t, FECHAS[t][0]))
        for p in [('m', *F.mes_menos(p0[1], p0[2], 1))] + [F.periodo(t, momento(t, x)) for x in FECHAS[t]]:
            v = limpiar(t, F.de_bls(t, p, s))
            if v:
                nuevo[clave_bls(t, p)] = v
    d['bls'].update(nuevo)


def resultado(d, t, x):
    return d['bls'].get(clave_bls(t, F.periodo(t, momento(t, x))), {}) if t in BLS else d['leidos'].get(f'{t}-{x}', {})


def completo(d, t, x):
    r = resultado(d, t, x)
    return all(c in r for c, _, _ in MEDIDAS[t])


def montar(d, ahora):
    ev = []
    for t, xs in FECHAS.items():
        for i, x in enumerate(xs):
            m = momento(t, x)
            p = F.periodo(t, m)
            res = resultado(d, t, x) if m <= ahora else {}
            if t in BLS:
                ant = d['bls'].get(clave_bls(t, ('m', *F.mes_menos(p[1], p[2], 1))), {})
            else:
                ant = d['leidos'].get(f"{t}-{xs[i-1] if i else ANTES.get(t)}", {})
            mismo = t == 'pib' and x.month % 3 != 1
            med = [dict(clave=c, unidad=u, decimales=dec, signo=c == 'empleos', periodo=F.nombre(p), periodoAnterior=F.anterior(p, mismo),
                        anterior=ant.get(c), consenso=None, resultado=res.get(c), revision=None) for c, u, dec in MEDIDAS[t]]
            ev.append(dict(id=f'{t}-{x}', tipo=t, inicio=m.astimezone(UTC).isoformat(), organismo=F.ORG[t], medidas=med))
    ev.sort(key=lambda e: (e['inicio'], e['id']))
    return dict(calendario=d['revisado'], eventos=ev, festivos=FESTIVOS)
