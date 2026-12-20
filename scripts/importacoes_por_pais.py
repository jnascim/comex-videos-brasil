"""Importações do Brasil por país, 1997-2026: vídeo de corrida de barras.
Uso: python scripts/importacoes_por_pais.py preview 0,60 | render saida/video.mp4
"""
import io, json, math, subprocess, sys, collections, os
from multiprocessing import Pool
from pathlib import Path
import numpy as np, openpyxl, resvg_py, imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

RAIZ = Path(__file__).resolve().parent.parent
A = RAIZ / "assets"
COMEX = RAIZ / "dados"
SAIDA = RAIZ / "saida"
S = SAIDA / "tmp"
S.mkdir(parents=True, exist_ok=True)
XLSX = COMEX / "importacao_por_pais.xlsx"
NAO_PAIS = {"Brasil", "Provisão de Navios e Aeronaves", "Não Declarados", "A Designar", "Bancos Centrais"}
ROTULO = {"Países Baixos (Holanda)": "Países Baixos", "Emirados Árabes Unidos": "Emirados Árabes",
          "Coveite (Kuweit)": "Kuwait", "Taiwan (Formosa)": "Taiwan"}
ISO2 = {"China": "cn", "Estados Unidos": "us", "Argentina": "ar", "Países Baixos (Holanda)": "nl",
        "Chile": "cl", "Itália": "it", "Alemanha": "de", "Japão": "jp", "México": "mx", "Espanha": "es",
        "Bélgica": "be", "Reino Unido": "gb", "Coreia do Sul": "kr", "França": "fr", "Venezuela": "ve",
        "Índia": "in", "Rússia": "ru", "Canadá": "ca", "Singapura": "sg", "Indonésia": "id",
        "Uruguai": "uy", "Paraguai": "py", "Turquia": "tr", "Malásia": "my", "Colômbia": "co",
        "Portugal": "pt", "Argélia": "dz", "Nigéria": "ng", "Suécia": "se", "Suíça": "ch", "Taiwan (Formosa)": "tw", "Vietnã": "vn", "Bahamas": "bs", "Bolívia": "bo", "Egito": "eg", "Irã": "ir", "Santa Lúcia": "lc", "Arábia Saudita": "sa", "Emirados Árabes Unidos": "ae", "Hong Kong": "hk"}
COR = {"China": "#3d7ea6", "Estados Unidos": "#88b961", "Argentina": "#57b1b4",
       "Países Baixos (Holanda)": "#e58e2c", "Chile": "#a35283", "Itália": "#7a9150", "Alemanha": "#a28b40",
       "Japão": "#d56a5c", "México": "#a866a3", "Espanha": "#efb62c", "Bélgica": "#7b5a83",
       "Reino Unido": "#2a9a82", "Coreia do Sul": "#6b8fd0", "França": "#c46b68", "Venezuela": "#76649c",
       "Índia": "#e8a33d", "Rússia": "#855683", "Canadá": "#cf5f6f", "Singapura": "#35996e",
       "Indonésia": "#9b4f7f", "Uruguai": "#5d86c9", "Paraguai": "#4f9d5f", "Turquia": "#bb7b5f",
       "Malásia": "#5a6fae", "Colômbia": "#c9a227", "Portugal": "#6d9c6a", "Argélia": "#4d9a7a", "Nigéria": "#7aa84f", "Suécia": "#4f86b8", "Suíça": "#c25b52", "Taiwan (Formosa)": "#8a6db0", "Vietnã": "#c98a3c", "Bahamas": "#3aa6a0", "Bolívia": "#8f9a3c", "Egito": "#b96a5a", "Irã": "#6a9e63", "Santa Lúcia": "#4aa6c9", "Arábia Saudita": "#3f8f54",
       "Emirados Árabes Unidos": "#8a8a5c", "Hong Kong": "#c0577f"}
NTOP = 16

# ---------------------------------------------------------------- dados
CPI = json.loads((COMEX / "cpi_u_eua.json").read_text())
ABREV = "jan fev mar abr mai jun jul ago set out nov dez".split()
BASE = max(CPI)                      # último índice publicado = preços de referência
MESES_REF = [(a, m) for a in range(1997, 2027) for m in range(1, 13) if f"{a}-{m:02d}" <= BASE]

def cpi(a, m):
    k = f"{a}-{m:02d}"
    if k in CPI: return CPI[k]
    assert k == "2025-10", k         # não publicado (paralisação do governo dos EUA)
    return math.sqrt(CPI["2025-09"] * CPI["2025-11"])

def carregar():
    wb = openpyxl.load_workbook(XLSX, read_only=True)
    ws = wb["Resultado"]; ws.reset_dimensions()
    r = list(ws.iter_rows(values_only=True))
    anos = [int(x[:4]) for x in r[0][2:]]
    idx = {am: i for i, am in enumerate(MESES_REF)}
    nominal = collections.defaultdict(lambda: np.zeros(len(MESES_REF)))
    for lin in r[1:]:
        m = int(lin[0][:2])
        for a, x in zip(anos, lin[2:]):
            if (a, m) in idx: nominal[lin[1]][idx[a, m]] += x or 0
            else: assert not x, (a, m, x)
    fator = np.array([CPI[BASE] / cpi(a, m) for a, m in MESES_REF])
    doze = lambda v: np.convolve(v * fator, np.ones(12), mode="valid")
    total = doze(sum(nominal.values()))
    return {k: doze(v) for k, v in nominal.items() if k not in NAO_PAIS}, total, nominal, fator

DADOS, TOTAL, NOMINAL, FATOR = carregar()
PONTOS = MESES_REF[11:]              # (ano, mês) final de cada janela de 12 meses
NOMES = list(DADOS)
M = np.array([DADOS[n] for n in NOMES])          # países x meses
NT = len(PONTOS)
PICO = np.maximum.accumulate(M.max(axis=0))

# ---------------------------------------------------------------- tempo
FPS, INTRO, PASSO, FIM = 30, 1.5, 0.3, 6.0
DUR = INTRO + PASSO * (NT - 1) + FIM
NF = int(round(DUR * FPS))

def t_de(f):
    return min(max((f / FPS - INTRO) / PASSO, 0.0), float(NT - 1))

def valores(t):
    i = min(int(t), NT - 2); u = t - i
    return M[:, i] * (1 - u) + M[:, i + 1] * u

# posições das barras suavizadas quadro a quadro
def posicoes():
    pos = np.zeros((NF, len(NOMES)))
    p = None
    for f in range(NF):
        v = valores(t_de(f))
        rank = np.empty(len(v)); rank[np.argsort(-v, kind="stable")] = np.arange(len(v))
        alvo = np.minimum(rank, NTOP + 0.6)
        p = alvo.copy() if p is None else p + (alvo - p) * 0.17
        pos[f] = p
    return pos

# ---------------------------------------------------------------- desenho (coordenadas 1280x720)
W, H = 1920, 1080
SS = 2
K = W / 1280 * SS
def px(*a): return [v * K for v in a]

FD = A / "font/package/files"
_fc = {}
def fonte(tam, peso=400):
    if (tam, peso) not in _fc:
        _fc[tam, peso] = ImageFont.truetype(str(FD / f"roboto-condensed-latin-{peso}-normal.woff"), round(tam * K))
    return _fc[tam, peso]

FLAG_W, FLAG_H, PITCH, BAR_H, X0, XMAX, Y_TOP = 57, 39, 43.6, 40, 238, 850, 9
_flags = {}
def bandeira(nome):
    if nome not in _flags:
        svg = next(A.glob("flag-icons-*/package/flags/4x3/" + ISO2[nome] + ".svg"))
        png = bytes(resvg_py.svg_to_bytes(svg_path=str(svg), width=640, height=480))
        im = Image.open(io.BytesIO(png)).convert("RGBA")
        _flags[nome] = im.resize((round(FLAG_W * K), round(FLAG_H * K)), Image.LANCZOS)
    return _flags[nome]

def num(x, d):
    return f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")

def dinheiro(v, d=2):
    if v >= 1e9: return f"US$ {num(v/1e9, d)} bi"
    return f"US$ {num(v/1e6, 0)} mi"

# ---------------------------------------------------------------- mapa
MX, MY, MW, MH, LAT_N, LAT_S = 698, 192, 572, 228, 84, -58
def proj(lon, lat):
    return MX + (lon + 180) / 360 * MW, MY + (LAT_N - lat) / (LAT_N - LAT_S) * MH

def aneis_mundo():
    topo = json.loads(next(A.glob("world-atlas-*/package/countries-50m.json")).read_text())
    (sx, sy), (tx, ty) = topo["transform"]["scale"], topo["transform"]["translate"]
    arcs = []
    for a in topo["arcs"]:
        c = np.cumsum(np.array(a, float), axis=0)
        arcs.append(c * [sx, sy] + [tx, ty])
    def anel(ids):
        partes = [arcs[i] if i >= 0 else arcs[~i][::-1] for i in ids]
        return np.concatenate([partes[0]] + [p[1:] for p in partes[1:]])
    out = []
    for g in topo["objects"]["countries"]["geometries"]:
        polys = [g["arcs"]] if g["type"] == "Polygon" else g.get("arcs", [])
        rings = []
        for p in polys:
            r = anel(p[0])
            # corta anéis que cruzam o antimeridiano
            if np.ptp(r[:, 0]) > 180:
                r = r.copy()
                lado = 1 if np.median(r[:, 0]) > 0 else -1
                r[r[:, 0] * lado < 0, 0] += 360 * lado
            rings.append(r)
        out.append((str(g.get("id", "")), g["properties"]["name"], rings))
    return out

def area_centro(r):
    x, y = r[:, 0], r[:, 1]
    c = x * np.roll(y, -1) - np.roll(x, -1) * y
    a = c.sum() / 2
    if abs(a) < 1e-9: return 0, (x.mean(), y.mean())
    return abs(a), (((x + np.roll(x, -1)) * c).sum() / (6 * a), ((y + np.roll(y, -1)) * c).sum() / (6 * a))

# (lon, lat) fixos: territórios pequenos ou centróides pouco intuitivos
FIXO = {"SGP": (103.8, 1.35), "HKG": (114.2, 22.3), "USA": (-98, 39), "FRA": (2.5, 46.5), "CAN": (-102, 57),
        "RUS": (80, 60), "NOR": (9, 61), "NLD": (5.3, 52.2), "PRT": (-8, 39.6), "GIB": (-5.35, 36.1),
        "MTQ": (-61, 14.6), "GLP": (-61.5, 16.2), "REU": (55.5, -21.1), "GUF": (-53, 4), "BHS": (-77, 25),
        "VGB": (-64.6, 18.4), "BES": (-68.3, 12.2), "ANT": (-69, 12.2), "SDN": (30, 15)}

def centros():
    wb = openpyxl.load_workbook(COMEX / "TABELAS_AUXILIARES.xlsx", read_only=True)
    ws = wb["10"]; ws.reset_dimensions()
    cod = {x[3]: (str(x[1]).zfill(3), x[2]) for x in list(ws.iter_rows(values_only=True))[1:]}
    geo = {}
    for i, _, rings in MUNDO:
        if rings:
            geo[i.zfill(3)] = max((area_centro(r) for r in rings), key=lambda z: z[0])[1]
    out, sem = {}, []
    for k, n in enumerate(NOMES):
        ison, iso3 = cod.get(n, (None, None))
        if iso3 in FIXO: out[k] = proj(*FIXO[iso3])
        elif ison in geo: out[k] = proj(*geo[ison])
        else: sem.append(n)
    return out, sem

MUNDO = aneis_mundo()
CENTRO, SEM_COORD = centros()

def fundo_mapa():
    im = Image.new("RGBA", (W * SS, H * SS), (255, 255, 255, 0))
    d = ImageDraw.Draw(im)
    for i, nome, rings in MUNDO:
        if nome == "Antarctica": continue
        cor = "#2e9e5b" if nome == "Brazil" else "#bdbdbd"
        for r in rings:
            pts = [tuple(px(*proj(lo, max(la, LAT_S)))) for lo, la in r]
            if len(pts) > 2: d.polygon(pts, fill=cor, outline="#f4f4f4" if nome != "Brazil" else "#2e9e5b")
    return im

RMAX, VREF = 52, M.max()

def bolhas(base, v):
    x0, y0, x1, y1 = [int(z) for z in px(MX - 60, MY - 60, 1280, MY + MH + 60)]
    cam = Image.new("RGBA", (x1 - x0, y1 - y0))
    for k in np.argsort(-v):
        if k not in CENTRO or v[k] < 2e7: continue
        r = RMAX * math.sqrt(v[k] / VREF) * K
        cx, cy = CENTRO[k][0] * K - x0, CENTRO[k][1] * K - y0
        bx, by = int(cx - r) - 1, int(cy - r) - 1
        d = int(2 * r) + 3
        c = Image.new("RGBA", (d, d))
        ImageDraw.Draw(c).ellipse([cx - r - bx, cy - r - by, cx + r - bx, cy + r - by], fill=(20, 112, 240, 135))
        cam.alpha_composite(c, (max(bx, 0), max(by, 0)), (max(-bx, 0), max(-by, 0)))
    base.alpha_composite(cam, (x0, y0))

# ---------------------------------------------------------------- linhas ao fundo
LX0, LX1, LY0, LY1 = 175, 1122, 706, 205
LINHAS = sorted(set(int(k) for a in range(NT) for k in np.argsort(-M[:, a])[:20]))

OX, OY = int(150 * K), int(180 * K)
def linhas(d, t, v):
    def P(*a): return [z * K - (OY if n % 2 else OX) for n, z in enumerate(a)]
    if t <= 0.02: return
    i = int(t)
    ts = list(range(i + 1)) + ([t] if t > i else [])
    vmax = max(PICO[i], v.max())
    xs = [LX0 + (LX1 - LX0) * s / t for s in ts]
    top = set(int(k) for k in np.argsort(-v)[:10])
    for k in sorted(LINHAS, key=lambda k: v[k]):
        vals = list(M[k, :i + 1]) + ([v[k]] if t > i else [])
        pts = [tuple(P(x, LY0 - (LY0 - LY1) * y / vmax)) for x, y in zip(xs, vals)]
        forte = k in top
        d.line(pts, fill=COR.get(NOMES[k], "#999999") + ("b0" if forte else "55"),
               width=round((1.5 if forte else 1.0) * K), joint="curve" if forte else None)
    # rótulos no fim das linhas, sem sobreposição
    itens = sorted(((LY0 - (LY0 - LY1) * v[k] / vmax, k) for k in top))
    ys = [y for y, _ in itens]
    for j in range(1, len(ys)): ys[j] = max(ys[j], ys[j - 1] + 13)
    ys[-1] = min(ys[-1], 708)
    for j in range(len(ys) - 2, -1, -1): ys[j] = min(ys[j], ys[j + 1] - 13)
    for y, (yr, k) in zip(ys, itens):
        cor = COR.get(NOMES[k], "#777777")
        d.ellipse(P(LX1 - 2.5, yr - 2.5, LX1 + 2.5, yr + 2.5), fill=cor)
        d.text(P(LX1 + 8, y), ROTULO.get(NOMES[k], NOMES[k]), font=fonte(12.5, 700), fill=cor, anchor="lm", stroke_width=round(2 * K), stroke_fill="white")

# ---------------------------------------------------------------- quadro
def quadro(f, pos):
    t = t_de(f); v = valores(t)
    vmax = v.max()
    img = Image.new("RGBA", (W * SS, H * SS), "white")
    d = ImageDraw.Draw(img)
    passo = next(p for p in (1, 2, 5, 10, 20, 25, 50, 100) if vmax / 1e9 / p <= 3.2) * 1e9
    for j in range(1, 6):
        x = X0 + (XMAX - X0) * j * passo / vmax
        if x > 1000: break
        d.line(px(x, 96, x, 708), fill="#e6e6e6", width=round(1.2 * K))
    img.alpha_composite(FUNDO.crop(FCAIXA), FCAIXA[:2])
    bolhas(img, v)
    cam = Image.new("RGBA", (W * SS - OX, H * SS - OY))
    linhas(ImageDraw.Draw(cam), t, v)
    img.alpha_composite(cam, (OX, OY))
    d = ImageDraw.Draw(img)
    p = pos[f]
    for k in sorted(np.where(p < NTOP - 0.4)[0], key=lambda k: v[k]):
        if v[k] <= 0: continue
        n = NOMES[k]
        y = Y_TOP + p[k] * PITCH
        fim = X0 + (XMAX - X0) * v[k] / vmax
        d.rectangle(px(X0, y, max(fim, X0 + 2), y + BAR_H), fill=COR.get(n, "#999999"))
        d.text(px(X0 - 7, y + BAR_H / 2), ROTULO.get(n, n), font=fonte(25), fill="#333333", anchor="rm")
        tx = fim + 8
        if n in ISO2:
            fl = bandeira(n)
            fx, fy = round(fim * K), round((y + .5) * K)
            img.alpha_composite(fl, (fx, fy))
            d.rectangle([fx, fy, fx + fl.width, fy + fl.height], outline="#dddddd", width=2)
            tx = fim + FLAG_W + 8
        d.text(px(tx, y + BAR_H / 2), dinheiro(v[k]), font=fonte(25), fill="#222222", anchor="lm",
               stroke_width=round(2 * K), stroke_fill="white")
    # cabeçalho
    j = int(round(t)); ano, mes = PONTOS[j]
    tot = float(np.interp(t, range(NT), TOTAL))
    halo = dict(stroke_width=round(3 * K), stroke_fill="white")
    d.text(px(1272, 55), str(ano), font=fonte(72, 700), fill="#000000", anchor="rm", **halo)
    larg = d.textlength(str(ano), font=fonte(72, 700)) / K
    d.text(px(1272 - larg - 12, 64), ABREV[mes - 1].upper(), font=fonte(36, 700), fill="#000000",
           anchor="rm", **halo)
    seg, vao = 23, 3
    x = 1272 - 12 * seg - 11 * vao
    d.rectangle(px(x - 4, 91, 1276, 122), fill="white")
    for n in range(12):
        d.rectangle(px(x, 95, x + seg, 103), fill="#000000" if n < mes else "#d4d4d4")
        d.text(px(x + seg / 2, 113), ABREV[n][0].upper(), font=fonte(13, 700 if n == mes - 1 else 400),
               fill="#000000" if n == mes - 1 else "#555555", anchor="mm")
        x += seg + vao
    d.text(px(1272, 139), f"Importações do Brasil: {dinheiro(tot, 1)}", font=fonte(24, 700),
           fill="#000000", anchor="rm", **halo)
    br, bm = map(int, BASE.split("-"))
    d.text(px(1272, 163), f"Por país de origem · 12 meses · US$ de {ABREV[bm-1]}/{br} (FOB)", font=fonte(16, 500),
           fill="#111111", anchor="rm", **halo)
    d.text(px(1272, 182), "Fonte: Comex Stat/MDIC · Inflação: CPI-U (BLS, EUA)", font=fonte(13),
           fill="#333333", anchor="rm", **halo)
    return img.convert("RGB").reduce(SS)

FUNDO = fundo_mapa()
FCAIXA = FUNDO.getbbox()
POS = posicoes()
FF = imageio_ffmpeg.get_ffmpeg_exe()

def segmento(args):
    ini, fim, saida = args
    p = subprocess.Popen([FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv",
                          "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
                          "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                          "-threads", "2", saida], stdin=subprocess.PIPE)
    for f in range(ini, fim):
        p.stdin.write(quadro(f, POS).tobytes())
    p.stdin.close()
    if p.wait(): raise RuntimeError(f"ffmpeg falhou em {saida}")
    return saida

if __name__ == "__main__":
    if sys.argv[1] == "preview":
        print("sem coordenada:", SEM_COORD)
        for s in sys.argv[2].split(","):
            quadro(int(float(s) * FPS), POS).save(S / f"prev_{s}.png")
    else:
        out = sys.argv[2]
        n = 24
        cortes = [NF * i // n for i in range(n + 1)]
        segs = [(cortes[i], cortes[i + 1], str(S / f"seg_{Path(__file__).stem}_{i:02d}.mp4")) for i in range(n)]
        with Pool(max(2, os.cpu_count() - 2)) as pool:
            pool.map(segmento, segs, chunksize=1)
        lst = S / f"segs_{Path(__file__).stem}.txt"
        lst.write_text("".join(f"file '{s[2]}'\n" for s in segs))
        subprocess.run([FF, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
                        "-movflags", "+faststart", out], check=True)
        print(out, NF, "quadros", round(DUR, 1), "s")
