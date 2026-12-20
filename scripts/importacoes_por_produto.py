"""Importações do Brasil por categoria de produto (capítulo SH2), 1997-2026: vídeo de corrida de barras.
Uso: python scripts/importacoes_por_produto.py preview 0,60 | render saida/video.mp4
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
XLSX = COMEX / "importacao_por_produto.xlsx"
NAO_PAIS = {99}          # "Transações especiais" não é produto
CAP = {
 27: ("Petróleo e combustíveis", "🛢", "#4a5568"), 12: ("Soja e oleaginosas", "🫘", "#5a9e4b"),
 26: ("Minérios", "⛏", "#b5651d"),                 2: ("Carnes", "🥩", "#c0504d"),
 9: ("Café, chá e especiarias", "☕", "#7b4f32"),   87: ("Veículos e autopeças", "🚗", "#3d7ea6"),
 17: ("Açúcar e confeitaria", "🍬", "#e07a9a"),     84: ("Máquinas mecânicas", "⚙", "#6b8fd0"),
 72: ("Ferro e aço", "🔩", "#7f8c8d"),              47: ("Celulose", "🌳", "#2a9a82"),
 10: ("Milho e cereais", "🌽", "#d9a400"),          23: ("Farelo de soja e rações", "🐄", "#8f9a3c"),
 71: ("Ouro, pedras e metais", "🪙", "#c9a227"),    85: ("Máquinas elétricas", "🔌", "#8a6db0"),
 28: ("Químicos inorgânicos", "⚗", "#3aa6a0"),     52: ("Algodão", "🧶", "#57b1b4"),
 88: ("Aeronaves", "✈", "#5d86c9"),                20: ("Sucos e conservas", "🍊", "#e58e2c"),
 24: ("Tabaco", "🚬", "#a1785c"),                   44: ("Madeira", "🪵", "#9c6b3f"),
 39: ("Plásticos", "🧴", "#a866a3"),                15: ("Óleos e gorduras", "🫒", "#7a9150"),
 48: ("Papel e cartão", "📄", "#88a0b0"),           21: ("Alimentos diversos", "🍲", "#bb7b5f"),
 40: ("Borracha", "🛞", "#555555"),                 73: ("Obras de ferro e aço", "🔗", "#95a5a6"),
 76: ("Alumínio", "🥫", "#9aa7b8"),                 29: ("Químicos orgânicos", "🧪", "#35996e"),
 16: ("Carnes preparadas", "🍖", "#a35283"),        64: ("Calçados", "👞", "#8d5a97"),
 41: ("Couros e peles", "👜", "#a28b40"),           89: ("Navios e plataformas", "🚢", "#2f6f8f"),
 22: ("Bebidas e etanol", "🍾", "#76649c"),         1: ("Animais vivos", "🐂", "#b96a5a"),
 63: ("Artefatos têxteis", "🧵", "#cf5f6f"),        38: ("Químicos diversos", "🧫", "#4f9d5f"),
 37: ("Fotografia e cinema", "🎞", "#777799"),      94: ("Móveis", "🪑", "#c98a3c"),
 31: ("Adubos e fertilizantes", "🌱", "#5b8c3a"),   30: ("Produtos farmacêuticos", "💊", "#d1495b"),
 90: ("Ópticos e médicos", "🔬", "#4a7c8c"), 74: ("Cobre", "🟫", "#b87333"),
 32: ("Tintas e corantes", "🎨", "#c0629a"),        54: ("Filamentos sintéticos", "🪢", "#8c7aa9"),
 3: ("Peixes e frutos do mar", "🐟", "#3f7fb5"),    4: ("Laticínios, ovos e mel", "🧀", "#d8b13c"),
 8: ("Frutas", "🍎", "#c94f4f"),                    11: ("Malte e farinhas", "🌾", "#b59a55"),
 55: ("Fibras sintéticas", "🪡", "#9a8fb5"),        7: ("Hortaliças", "🥔", "#8a9a4b"),
 25: ("Sal, enxofre e cimento", "🧂", "#8d99a6"),
}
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
    anos = [int(x[:4]) for x in r[0][3:]]
    idx = {am: i for i, am in enumerate(MESES_REF)}
    nominal = collections.defaultdict(lambda: np.zeros(len(MESES_REF)))
    for lin in r[1:]:
        m = int(lin[0][:2])
        for a, x in zip(anos, lin[3:]):
            if (a, m) in idx: nominal[int(lin[1])][idx[a, m]] += x or 0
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

FLAG_W, FLAG_H, PITCH, BAR_H, X0, XMAX, Y_TOP = 46, 39, 43.6, 40, 268, 872, 9
EMOJI = ImageFont.truetype("/System/Library/Fonts/Apple Color Emoji.ttc", 160)
_ic = {}
def icone(cap):
    if cap not in _ic:
        im = Image.new("RGBA", (220, 220))
        ImageDraw.Draw(im).text((25, 25), CAP[cap][1], font=EMOJI, embedded_color=True)
        caixa = im.getbbox()
        assert caixa, ("ícone vazio", cap)
        im = im.crop(caixa)
        k = round(37 * K) / max(im.size)
        _ic[cap] = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    return _ic[cap]

def num(x, d):
    return f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")

def dinheiro(v, d=2):
    if v >= 1e9: return f"US$ {num(v/1e9, d)} bi"
    return f"US$ {num(v/1e6, 0)} mi"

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
        d.line(pts, fill=CAP.get(NOMES[k], (0, 0, "#999999"))[2] + ("c0" if forte else "55"),
               width=round((1.5 if forte else 1.0) * K), joint="curve" if forte else None)
    # rótulos no fim das linhas, sem sobreposição
    itens = sorted(((LY0 - (LY0 - LY1) * v[k] / vmax, k) for k in top))
    ys = [y for y, _ in itens]
    for j in range(1, len(ys)): ys[j] = max(ys[j], ys[j - 1] + 13)
    ys[-1] = min(ys[-1], 708)
    for j in range(len(ys) - 2, -1, -1): ys[j] = min(ys[j], ys[j + 1] - 13)
    for y, (yr, k) in zip(ys, itens):
        cor = CAP[NOMES[k]][2]
        d.ellipse(P(LX1 - 2.5, yr - 2.5, LX1 + 2.5, yr + 2.5), fill=cor)
        d.text(P(LX1 + 8, y), CAP[NOMES[k]][0], font=fonte(12.5, 700), fill=cor, anchor="lm", stroke_width=round(2 * K), stroke_fill="white")

# ---------------------------------------------------------------- escala que desvia do cabeçalho
def larg(t, tam, peso=400): return fonte(tam, peso).getlength(t) / K

def escala(pos, janela=36):
    br, bm = map(int, BASE.split("-"))
    ano, mes = larg("2026", 72, 700), larg("NOV", 36, 700)
    sub = larg(f"Por categoria de produto · 12 meses · US$ de {ABREV[bm-1]}/{br} (FOB)", 16, 500)
    fnt = larg("Fonte: Comex Stat/MDIC (capítulos SH2) · Inflação: CPI-U (BLS, EUA)", 13)
    lim = np.full(NF, float(XMAX))
    for f in range(NF):
        t = t_de(f); v = valores(t); tot = float(np.interp(t, range(NT), TOTAL))
        total = larg(f"Importações do Brasil: {dinheiro(tot, 1)}", 24, 700)
        caixas = [(1272 - ano, 30, 80), (1272 - ano - 12 - mes, 51, 78), (959, 93, 121),
                  (1272 - total, 128, 150), (1272 - sub, 156, 171), (1272 - fnt, 176, 189)]
        vmax = v.max()
        for k in np.where(pos[f] < NTOP - 0.4)[0]:
            if v[k] <= 0: continue
            y = Y_TOP + pos[f][k] * PITCH
            for x, y0, y1 in caixas:
                if y + 10 < y1 and y + 30 > y0:
                    fim = x - 6 - FLAG_W - 10 - larg(dinheiro(v[k]), 25)
                    lim[f] = min(lim[f], X0 + (fim - X0) * vmax / v[k])
    # mínimo móvel seguido de média móvel: suave e nunca acima do limite
    ext = np.pad(lim, janela, mode="edge")
    minimo = np.array([ext[i:i + 2 * janela + 1].min() for i in range(NF)])
    ext = np.pad(minimo, janela, mode="edge")
    return np.convolve(ext, np.ones(2 * janela + 1) / (2 * janela + 1), mode="valid")

# ---------------------------------------------------------------- quadro
def quadro(f, pos):
    t = t_de(f); v = valores(t)
    vmax = v.max()
    xmax = XM[f]
    img = Image.new("RGBA", (W * SS, H * SS), "white")
    d = ImageDraw.Draw(img)
    passo = next(p for p in (1, 2, 5, 10, 20, 25, 50, 100) if vmax / 1e9 / p <= 3.2) * 1e9
    for j in range(1, 6):
        x = X0 + (xmax - X0) * j * passo / vmax
        if x > 1000: break
        d.line(px(x, 96, x, 708), fill="#e6e6e6", width=round(1.2 * K))
    cam = Image.new("RGBA", (W * SS - OX, H * SS - OY))
    linhas(ImageDraw.Draw(cam), t, v)
    img.alpha_composite(cam, (OX, OY))
    d = ImageDraw.Draw(img)
    p = pos[f]
    for k in sorted(np.where(p < NTOP - 0.4)[0], key=lambda k: v[k]):
        if v[k] <= 0: continue
        n = NOMES[k]
        y = Y_TOP + p[k] * PITCH
        fim = X0 + (xmax - X0) * v[k] / vmax
        d.rectangle(px(X0, y, max(fim, X0 + 2), y + BAR_H), fill=CAP[n][2])
        d.text(px(X0 - 7, y + BAR_H / 2), CAP[n][0], font=fonte(23), fill="#222222", anchor="rm")
        ic = icone(n)
        img.alpha_composite(ic, (round((fim + 5 + FLAG_W / 2) * K) - ic.width // 2,
                                 round((y + BAR_H / 2) * K) - ic.height // 2))
        tx = fim + FLAG_W + 10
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
    d.text(px(1272, 163), f"Por categoria de produto · 12 meses · US$ de {ABREV[bm-1]}/{br} (FOB)", font=fonte(16, 500),
           fill="#111111", anchor="rm", **halo)
    d.text(px(1272, 182), "Fonte: Comex Stat/MDIC (capítulos SH2) · Inflação: CPI-U (BLS, EUA)", font=fonte(13),
           fill="#333333", anchor="rm", **halo)
    return img.convert("RGB").reduce(SS)

POS = posicoes()
XM = escala(POS)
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
