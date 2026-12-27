"""Lee las cifras en las fuentes oficiales de EE. UU.: BLS, BEA, Oficina del Censo y Reserva Federal.
Lo que no se puede leer o no es del periodo esperado se deja sin dato: nunca se inventa ni se estima."""
import html, json, os, re, urllib.request
from datetime import timedelta
from email.utils import parsedate_to_datetime


def bajar(url, datos=None):
    cab = {"User-Agent": "Mozilla/5.0 (compatible; TradokuDatos/1.0; +https://tradoku.com)", "Cache-Control": "no-cache"}
    if datos is not None:
        cab["Content-Type"] = "application/json"
        datos = json.dumps(datos).encode()
    with urllib.request.urlopen(urllib.request.Request(url, data=datos, headers=cab), timeout=20) as r:
        return r.read(8_000_000)


def leer_bls():
    """Una consulta con todas las series. Con clave (gratuita) se puede preguntar 500 veces al día; sin ella, 25."""
    clave = os.environ.get("BLS_KEY", "").strip()
    q = {"seriesid": sorted(SERIES)}
    if clave:
        q["registrationkey"] = clave
    r = json.loads(bajar(f"https://api.bls.gov/publicAPI/v{2 if clave else 1}/timeseries/data/", q))
    if r.get("status") != "REQUEST_SUCCEEDED":
        raise RuntimeError(f"BLS: {r.get('status')}")      # sin el mensaje: podría repetir la clave
    s = {}
    for x in r["Results"]["series"]:
        s[x["seriesID"]] = {(int(v["year"]), int(v["period"][1:])): float(v["value"]) for v in x["data"]
                            if re.fullmatch(r"M(0\d|1[0-2])", v["period"]) and re.fullmatch(r"-?[\d.]+", v["value"])}
    if set(s) != SERIES or not all(s.values()):
        raise RuntimeError("BLS: faltan series")
    return s


MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()

MONTHS = "January February March April May June July August September October November December".split()

TRIM = ["primer", "segundo", "tercer", "cuarto"]

ORG = {"ipc": "BLS", "ipp": "BLS", "nominas": "BLS", "jolts": "BLS", "pib": "BEA", "pce": "BEA", "ventas": "Oficina del Censo", "fomc": "Reserva Federal",
       "actas": "Reserva Federal", "adp": "ADP Research", "michigan": "Universidad de Míchigan"}


def texto(b):
    t = re.sub(r"(?s)<(script|style).*?</\1>", " ", b.decode("utf-8", "replace"))
    t = html.unescape(re.sub(r"<[^>]+>", " ", t)).replace("\u2011", "-")
    return re.sub(r"\s+", " ", t)


def mes_menos(a, m, n):
    i = a * 12 + m - 1 - n
    return i // 12, i % 12 + 1


def periodo(tipo, t):
    """Periodo al que se refiere: ('m', año, mes) · ('t', año, trimestre) · ('s', fecha) · ('r', año, mes)."""
    if tipo == "pib":
        a, m = mes_menos(t.year, t.month, 3)
        return "t", a, (m - 1) // 3 + 1
    if tipo == "solicitudes":
        return "s", (t - timedelta(days=(t.weekday() + 2) % 7)).date()      # sábado anterior
    if tipo in ("fomc", "actas"):
        return "r", t.year, t.month
    atras = 0 if tipo in ("confianza", "michigan") or (tipo == "adp" and t.day >= 25) else 1
    if (tipo == "jolts" and t.day < 25) or (tipo == "pce" and t.day < 15):
        atras = 2
    return ("m", *mes_menos(t.year, t.month, atras))


def nombre(p, titulo=""):
    if p[0] == "m":
        return f"{MESES[p[2] - 1]} de {p[1]}"
    if p[0] == "t":
        return f"{TRIM[p[2] - 1]} trimestre de {p[1]}"
    if p[0] == "s":
        return f"semana hasta el {p[1].day} de {MESES[p[1].month - 1]}"
    return f"reunión de {MESES[p[2] - 1]} de {p[1]}"


def anterior(p, revisa_mismo):
    if p[0] == "m" and revisa_mismo:
        return nombre(p) + " (preliminar)"
    if p[0] == "m":
        return nombre(("m", *mes_menos(p[1], p[2], 1)))
    if p[0] == "t":
        if revisa_mismo:
            return nombre(p) + " (estimación anterior)"
        return nombre(("t", *((p[1] - 1, 4) if p[2] == 1 else (p[1], p[2] - 1))))
    return nombre(("s", p[1] - timedelta(days=7))) if p[0] == "s" else "reunión anterior"

SERIES = {"CUUR0000SA0", "CUSR0000SA0", "CUUR0000SA0L1E", "CUSR0000SA0L1E", "CES0000000001", "LNS14000000", "CES0500000003",
          "JTS000000000000000JOL", "JTS000000000000000QUR", "WPSFD4", "WPUFD4"}


def red(x, n=1):
    return round(x + (1e-9 if x >= 0 else -1e-9), n) + 0.0


def de_bls(tipo, p, s):
    a, m = p[1], p[2]

    def var(serie, n, atras=0):
        x = s[serie]
        y, z = x.get(mes_menos(a, m, atras)), x.get(mes_menos(a, m, atras + n))
        return red((y / z - 1) * 100) if y is not None and z else None

    def dif(serie, atras=0):
        y, z = s[serie].get(mes_menos(a, m, atras)), s[serie].get(mes_menos(a, m, atras + 1))
        return (y - z) * 1000 if None not in (y, z) else None

    def niv(serie, k=1, atras=0):
        y = s[serie].get(mes_menos(a, m, atras))
        return y * k if y is not None else None

    par = lambda f, *q: (f(*q), f(*q, 1))
    if tipo == "ipc":
        return {"general_mensual": par(var, "CUSR0000SA0", 1), "general_anual": par(var, "CUUR0000SA0", 12),
                "subyacente_mensual": par(var, "CUSR0000SA0L1E", 1), "subyacente_anual": par(var, "CUUR0000SA0L1E", 12)}
    if tipo == "ipp":
        return {"mensual": par(var, "WPSFD4", 1), "anual": par(var, "WPUFD4", 12)}
    if tipo == "nominas":
        return {"empleos": par(dif, "CES0000000001"), "paro": par(niv, "LNS14000000", 1),
                "salarios_mensual": par(var, "CES0500000003", 1), "salarios_anual": par(var, "CES0500000003", 12)}
    return {"vacantes": par(niv, "JTS000000000000000JOL", 1000), "renuncias": par(niv, "JTS000000000000000QUR", 1)}


def pct(t):
    """'increased 0.2 percent' / 'down 0.4 percent' / 'unchanged' -> número con signo."""
    m = re.search(r"(increased|decreased|up|down|rose|fell)\s+(?:at an annual rate of\s+)?(\d+\.\d+) percent", t)
    if m:
        return float(m[2]) * (-1 if m[1] in ("decreased", "down", "fell") else 1)
    return 0.0 if re.search(r"unchanged", t) else None


def de_pib(p, t):
    for it in re.findall(r"(?s)<item.*?</item>", bajar("https://apps.bea.gov/rss/rss.xml").decode("utf-8", "replace")):
        tit, f = re.search(r"<title>(.*?)</title>", it), re.search(r"<pubDate>(.*?)</pubDate>", it)
        if not (tit and f and tit[1].startswith(("GDP", "Gross Domestic Product"))) or parsedate_to_datetime(f[1]).date() != t.date():
            continue
        x = texto(html.unescape(it).encode())
        m = re.search(r"Real gross domestic product \(GDP\) ((?:increased|decreased) at an annual rate of \d+\.\d+ percent) in the (\w+) quarter of (\d{4})", x)
        if m and int(m[3]) == p[1] and ["first", "second", "third", "fourth"].index(m[2]) + 1 == p[2]:
            return {"crecimiento": (pct(m[1]), None)}
    return {}


def de_pce(p, t):
    mes = MONTHS[p[2] - 1]
    x = texto(bajar(f"https://www.bea.gov/news/{t.year}/personal-income-and-outlays-{mes.lower()}-{p[1]}"))
    c = r"((?:increased|decreased) \d+\.\d+ percent|was unchanged)"
    m = re.search(rf"From the preceding month, the PCE price index for {mes} {c}\s*\. Excluding food and energy, the PCE price index {c}", x)
    a = re.search(rf"From the same month one year ago, the PCE price index for {mes} {c}\s*\. Excluding food and energy, the PCE price index {c}", x)
    v = re.search(r"PCE price index excluding food and energy (-?\d+\.\d+) (-?\d+\.\d+) For", x)
    r = {}
    if m:
        s = pct(m[2])
        r["subyacente_mensual"] = (s, float(v[1]) if v and float(v[2]) == s else None)
    if a:
        r["general_anual"], r["subyacente_anual"] = (pct(a[1]), None), (pct(a[2]), None)
    return r


def de_ventas(p, t):
    x = texto(bajar("https://www.census.gov/retail/sales.html"))
    c = r"(virtually unchanged|unchanged|up \d+\.\d+ percent|down \d+\.\d+ percent)"
    m = re.search(rf"food services sales for {MONTHS[p[2] - 1]} {p[1]}, .{{0,200}}?were \$[\d.,]+ billion, {c} .{{0,40}}?from the previous month", x)
    if not m:
        return {}
    v = re.search(rf"percent change was revised from {c}.{{0,40}}? to {c}", x)
    return {"total": (pct(m[1]), pct(v[2]) if v else None)}


def fraccion(t):
    m = re.fullmatch(r"(\d+)(?:-(\d)/(\d))?", t) or re.fullmatch(r"()(\d)/(\d)", t)
    return (int(m[1] or 0) + (int(m[2]) / int(m[3]) if m[2] else 0)) if m else None


def de_fed(p, t):
    x = texto(bajar(f"https://www.federalreserve.gov/newsevents/pressreleases/monetary{t:%Y%m%d}a.htm"))
    m = re.search(r"target range for the federal funds rate (?:by [\d/\- ]+ percentage points? )?(?:at|to) ([\d\-/]+) to ([\d\-/]+) percent", x)
    v = [fraccion(m[1]), fraccion(m[2])] if m else [None]
    return {"rango": (v, None)} if None not in v else {}
