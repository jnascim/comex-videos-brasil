"""Vídeo de progresso (corrida de barras), 1920x1080, a partir de um arquivo de configuração JSON.

  python video_progresso.py resumo   config.json
  python video_progresso.py preview  config.json [--tempos 0,30,60,fim] [--saida pasta]
  python video_progresso.py conferir config.json
  python video_progresso.py render   config.json saida.mp4
"""
import argparse, io, json, math, os, shutil, subprocess, sys, tempfile
from multiprocessing import Pool
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from dados import Erro, MESES, SKILL, chave, norm, preparar

ASSETS = SKILL / "assets"
W, H, FPS, SS = 1920, 1080, 30, 2
K = W / 1280 * SS                      # o desenho usa coordenadas de 1280x720
PALETA = ("#3d7ea6 #88b961 #57b1b4 #e58e2c #a35283 #7a9150 #a28b40 #d56a5c #a866a3 #efb62c #7b5a83 #2a9a82 "
          "#6b8fd0 #c46b68 #76649c #e8a33d #855683 #cf5f6f #35996e #9b4f7f #5d86c9 #4f9d5f #bb7b5f #5a6fae "
          "#c9a227 #6d9c6a #3aa6a0 #8f9a3c #b96a5a #4aa6c9 #8a8a5c #c0577f #2f6f8f #a1785c #4a5568 #5a9e4b").split()
FONTES_EMOJI = [("/System/Library/Fonts/Apple Color Emoji.ttc", 160),
                ("/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf", 109),
                ("C:/Windows/Fonts/seguiemj.ttf", 109)]


def px(*a):
    return [v * K for v in a]


_fc = {}
def fonte(tam, peso=400):
    if (tam, peso) not in _fc:
        arq = ASSETS / "fontes" / f"roboto-condensed-latin-{peso}-normal.woff"
        _fc[tam, peso] = ImageFont.truetype(str(arq), max(1, round(tam * K)))
    return _fc[tam, peso]


def largura(t, tam, peso=400):
    return fonte(tam, peso).getlength(t) / K


def cortar(t, tam, maximo, peso=400):
    if largura(t, tam, peso) <= maximo:
        return t
    while t and largura(t + "…", tam, peso) > maximo:
        t = t[:-1]
    return t.rstrip() + "…"


def num(x, d):
    return f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


class Formato:
    def __init__(self, cfg):
        f = cfg.get("valor", {})
        self.pre, self.suf = f.get("prefixo", ""), f.get("sufixo", "")
        self.casas, self.escala = f.get("casas"), f.get("escala", True)

    def __call__(self, v, casas_grandes=None):
        v = float(v)
        nome = ""
        d = None
        if self.escala:
            for lim, div, rot in ((1e12, 1e12, "tri"), (1e9, 1e9, "bi"), (1e6, 1e6, "mi"), (1e4, 1e3, "mil")):
                if v >= lim:
                    v, nome = v / div, " " + rot
                    if rot in ("tri", "bi"):
                        d = casas_grandes if casas_grandes is not None else 2
                    else:
                        d = 0 if v >= 10 else 1
                    break
        if d is None:
            d = 0 if abs(v - round(v)) < 1e-9 or v >= 100 else 1
        if self.casas is not None and casas_grandes is None:
            d = self.casas
        return f"{self.pre}{num(v, d)}{nome}{self.suf}"


class Cena:
    def __init__(self, caminho_cfg):
        caminho_cfg = Path(caminho_cfg).resolve()
        cfg = self.cfg = json.loads(caminho_cfg.read_text(encoding="utf-8"))
        self.dir = caminho_cfg.parent
        s = self.s = preparar(cfg, self.dir)
        self.M, self.NT = s.M, len(s.pontos)
        if self.NT < 2:
            raise Erro("é preciso ter pelo menos dois pontos no tempo")
        self.fmt = Formato(cfg)
        self.pico = np.maximum.accumulate(self.M.max(axis=0))
        self.paises = json.loads((ASSETS / "mapa/paises.json").read_text(encoding="utf-8"))
        self._por_nome = {norm(n): p for p in self.paises for n in p["nomes"]}
        self._por_iso = {p["iso2"]: p for p in self.paises}
        self._categorias()
        self._tempo()
        self._layout()
        self._textos()
        self._mapa()
        self.pos = self._posicoes()
        self.xm = self._escala()

    # ------------------------------------------------------------ categorias: rótulo, cor, ícone
    def _opcao(self, grupo, nome, rotulo=None):
        d = {chave(k): v for k, v in self.cfg.get(grupo, {}).items()}
        return d.get(chave(nome), d.get(chave(rotulo)) if rotulo else None)

    def _categorias(self):
        nomes = self.s.nomes
        self.rotulos = [self._opcao("rotulos", n) or n for n in nomes]
        ordem = sorted(range(len(nomes)), key=lambda k: (-self.M[k].max(), nomes[k]))
        cor = {k: PALETA[i % len(PALETA)] for i, k in enumerate(ordem)}
        self.cores = [self._opcao("cores", n, self.rotulos[i]) or cor[i] for i, n in enumerate(nomes)]
        self.icone_spec, self.pais = [], []
        for i, n in enumerate(nomes):
            r = self.rotulos[i]
            spec = self._opcao("icones", n, r)
            pais = self._por_nome.get(norm(n)) or self._por_nome.get(norm(r))
            if spec and spec.lower() in self._por_iso:
                pais = self._por_iso[spec.lower()]
                tipo = ("bandeira", spec.lower())
            elif spec and Path(spec).suffix.lower() in (".png", ".jpg", ".jpeg", ".svg", ".webp"):
                p = Path(spec).expanduser()
                p = p if p.is_absolute() else self.dir / p
                if not p.exists():
                    raise Erro(f"ícone não encontrado: {p}")
                tipo = ("imagem", str(p))
            elif spec:
                tipo = ("emoji", spec)
            elif self.cfg.get("bandeiras") and pais:
                tipo = ("bandeira", pais["iso2"])
            else:
                tipo = None
            self.icone_spec.append(tipo)
            self.pais.append(pais)
        self.fonte_emoji = next(((c, t) for c, t in FONTES_EMOJI if os.path.exists(c)), None)
        if not self.fonte_emoji:
            sem = sum(1 for t in self.icone_spec if t and t[0] == "emoji")
            if sem:
                self.s.avisos.append("não há fonte de emoji colorido neste computador: emojis omitidos")
            self.icone_spec = [None if t and t[0] == "emoji" else t for t in self.icone_spec]
        self._ic = {}

    def icone(self, k):
        if k not in self._ic:
            tipo, v = self.icone_spec[k]
            s = self.s_bar
            if tipo == "bandeira":
                import resvg_py
                png = bytes(resvg_py.svg_to_bytes(svg_path=str(ASSETS / "bandeiras" / f"{v}.svg"), width=640, height=480))
                im = Image.open(io.BytesIO(png)).convert("RGBA")
                im = im.resize((round(57 * s * K), round(39 * s * K)), Image.LANCZOS)
            else:
                if tipo == "emoji":
                    caminho, tam = self.fonte_emoji
                    im = Image.new("RGBA", (260, 260))
                    ImageDraw.Draw(im).text((40, 40), v, font=ImageFont.truetype(caminho, tam), embedded_color=True)
                    caixa = im.getbbox()
                    if not caixa:
                        raise Erro(f"o emoji {v!r} não existe na fonte do sistema")
                    im = im.crop(caixa)
                    lw, lh = 37 * s, 37 * s
                elif v.lower().endswith(".svg"):
                    import resvg_py
                    im = Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(svg_path=v, width=640)))).convert("RGBA")
                    lw, lh = 46 * s, 39 * s
                else:
                    im = Image.open(v).convert("RGBA")
                    lw, lh = 46 * s, 39 * s
                f = min(lw * K / im.width, lh * K / im.height)
                im = im.resize((max(1, round(im.width * f)), max(1, round(im.height * f))), Image.LANCZOS)
            self._ic[k] = im
        return self._ic[k]

    # ------------------------------------------------------------ tempo e geometria
    def _tempo(self):
        t = self.cfg.get("tempo", {})
        passo = {"mensal": 0.3, "trimestral": 0.8, "anual": 2.0}[self.s.freq]
        passo = max(passo, min(2.5, 30 / (self.NT - 1)))
        self.intro, self.passo, self.final = t.get("intro", 1.5), t.get("passo", passo), t.get("fim", 6.0)
        self.dur = self.intro + self.passo * (self.NT - 1) + self.final
        self.nf = int(round(self.dur * FPS))

    def t_de(self, f):
        return min(max((f / FPS - self.intro) / self.passo, 0.0), float(self.NT - 1))

    def valores(self, t):
        i = min(int(t), self.NT - 2)
        u = t - i
        return self.M[:, i] * (1 - u) + self.M[:, i + 1] * u

    def _layout(self):
        self.ntop = min(self.cfg.get("top", 16), len(self.s.nomes), 20)
        s = self.s_bar = min(697.6 / (self.ntop * 43.6), 1.6)
        self.pitch, self.bar_h, self.y_top = 43.6 * s, 40 * s, 9
        tipos = {t[0] for t in self.icone_spec if t}
        self.slot = (57 if "bandeira" in tipos else 46 if tipos else 0) * s
        # só as categorias que chegam a aparecer definem a largura da coluna de rótulos
        visiveis = set()
        for t in range(self.NT):
            visiveis.update(int(k) for k in np.argsort(-self.M[:, t], kind="stable")[:self.ntop])
        self.visiveis = sorted(visiveis)
        self.tam_rot = 25 * min(s, 1.2)
        maior = max(largura(self.rotulos[k], self.tam_rot) for k in self.visiveis)
        if maior > 320:
            self.tam_rot = 22 * min(s, 1.2)
            maior = max(largura(self.rotulos[k], self.tam_rot) for k in self.visiveis)
        self.x0 = min(max(maior + 14, 170), 360)
        self.cortados = [self.rotulos[k] for k in self.visiveis
                         if largura(self.rotulos[k], self.tam_rot) > self.x0 - 9]
        self.xmax = 850 if "bandeira" in tipos else 872
        self.tam_val = 25 * min(s, 1.3)

    def _textos(self):
        t = self.cfg.get("textos", {})
        s = self.s
        self.titulo = t.get("titulo", "")
        if not self.titulo:
            raise Erro('defina "textos": {"titulo": ...}')
        if s.freq == "anual" and s.agregacao != "acumulado":
            janela = f"Soma de {s.janela} anos" if s.janela > 1 else ""
        elif s.agregacao == "soma_movel":
            unid = "meses" if s.freq == "mensal" else "trimestres"
            janela = f"{s.janela} {unid}" if t.get("subtitulo") else f"Acumulado em {s.janela} {unid}"
        elif s.agregacao == "acumulado":
            a, p = s.inicio
            desde = str(a) if s.freq == "anual" else (f"{MESES[p-1]}/{a}" if s.freq == "mensal" else f"{p}º tri/{a}")
            janela = f"Acumulado desde {desde}"
        else:
            janela = ""
        partes = [t.get("subtitulo", ""), janela]
        if s.base:
            moeda = self.cfg.get("valor", {}).get("prefixo", "").strip() or "valores"
            partes.append(f"{moeda} de {MESES[int(s.base[5:]) - 1]}/{s.base[:4]}")
        linha = " · ".join(p for p in partes if p)
        if t.get("nota"):
            linha = f"{linha} {t['nota']}".strip()
        self.linha2 = t.get("linha2", linha)
        fnt = t.get("fonte", "")
        nome_ind = {"cpi_u_eua": "CPI-U (BLS, EUA)", "ipca": "IPCA (IBGE)"}
        if s.base:
            ind = self.cfg["inflacao"]["indice"]
            extra = f"Inflação: {self.cfg['inflacao'].get('nome') or nome_ind.get(Path(ind).stem, Path(ind).stem)}"
            fnt = f"{fnt} · {extra}" if fnt else extra
        self.linha3 = fnt
        self.indicador = {"mensal": 12, "trimestral": 4, "anual": 0}[s.freq]

    def linha_total(self, t):
        if self.s.total is None:
            return self.titulo
        tot = float(np.interp(t, range(self.NT), self.s.total))
        return f"{self.titulo}: {self.fmt(tot, 1)}"

    def data(self, t):
        ano, parte = self.s.pontos[int(round(t))]
        sub = "" if self.s.freq == "anual" else (MESES[parte - 1].upper() if self.s.freq == "mensal" else f"{parte}º TRI")
        return ano, parte, sub

    def linhas_cabecalho(self, t):
        """(texto, y, tamanho, peso, cor) das linhas abaixo da data."""
        y = 139 if self.indicador else 109
        out = [(self.linha_total(t), y, 24, 700, "#000000")]
        if self.linha2:
            out.append((self.linha2, y + 24, 16, 500, "#111111"))
        if self.linha3:
            out.append((self.linha3, y + (43 if self.linha2 else 21), 13, 400, "#333333"))
        return out

    def caixas_cabecalho(self, t):
        ano, _, sub = self.data(t)
        a = largura(str(ano), 72, 700)
        c = [(1272 - a, 30, 80)]
        if sub:
            c.append((1272 - a - 12 - largura(sub, 36, 700), 51, 78))
        if self.indicador:
            c.append((959, 93, 121))
        for texto, y, tam, peso, _ in self.linhas_cabecalho(t):
            acima, abaixo = {24: (11, 11), 16: (7, 8), 13: (6, 7)}[tam]
            c.append((1272 - largura(texto, tam, peso), y - acima, y + abaixo))
        return c

    # ------------------------------------------------------------ mapa ao fundo (opcional)
    def _proj(self, lon, lat):
        return 698 + (lon + 180) / 360 * 572, 192 + (84 - lat) / (84 + 58) * 228

    def _mapa(self):
        m = self.cfg.get("mapa")
        self.fundo = None
        if not m:
            return
        destaque = (m.get("destaque") if isinstance(m, dict) else None) or ""
        cod = self._por_iso.get(destaque.lower(), {}).get("ison")
        topo = json.loads((ASSETS / "mapa/countries-50m.json").read_text())
        (sx, sy), (tx, ty) = topo["transform"]["scale"], topo["transform"]["translate"]
        arcs = [np.cumsum(np.array(a, float), axis=0) * [sx, sy] + [tx, ty] for a in topo["arcs"]]

        def anel(ids):
            p = [arcs[i] if i >= 0 else arcs[~i][::-1] for i in ids]
            return np.concatenate([p[0]] + [q[1:] for q in p[1:]])

        im = Image.new("RGBA", (W * SS, H * SS), (255, 255, 255, 0))
        d = ImageDraw.Draw(im)
        for g in topo["objects"]["countries"]["geometries"]:
            if g["properties"]["name"] == "Antarctica":
                continue
            meu = cod and str(g.get("id", "")).zfill(3) == cod
            polys = [g["arcs"]] if g["type"] == "Polygon" else g.get("arcs", [])
            for p in polys:
                r = anel(p[0])
                if np.ptp(r[:, 0]) > 180:          # anel que cruza o antimeridiano
                    r = r.copy()
                    lado = 1 if np.median(r[:, 0]) > 0 else -1
                    r[r[:, 0] * lado < 0, 0] += 360 * lado
                pts = [tuple(px(*self._proj(lo, max(la, -58)))) for lo, la in r]
                if len(pts) > 2:
                    d.polygon(pts, fill="#2e9e5b" if meu else "#bdbdbd", outline="#2e9e5b" if meu else "#f4f4f4")
        self.fundo, self.fcaixa = im, im.getbbox()
        self.centro = {k: self._proj(*p["lonlat"]) for k, p in enumerate(self.pais) if p and p["lonlat"]}
        self.vref = self.M.max()

    def _bolhas(self, base, v):
        x0, y0, x1, y1 = [int(z) for z in px(638, 132, 1280, 480)]
        cam = Image.new("RGBA", (x1 - x0, y1 - y0))
        for k in np.argsort(-v):
            if k not in self.centro or v[k] < self.vref * 2e-4:
                continue
            r = 52 * math.sqrt(v[k] / self.vref) * K
            cx, cy = self.centro[k][0] * K - x0, self.centro[k][1] * K - y0
            bx, by = int(cx - r) - 1, int(cy - r) - 1
            d = int(2 * r) + 3
            c = Image.new("RGBA", (d, d))
            ImageDraw.Draw(c).ellipse([cx - r - bx, cy - r - by, cx + r - bx, cy + r - by], fill=(20, 112, 240, 135))
            cam.alpha_composite(c, (max(bx, 0), max(by, 0)), (max(-bx, 0), max(-by, 0)))
        base.alpha_composite(cam, (x0, y0))

    # ------------------------------------------------------------ linhas ao fundo
    def _linhas(self, d, t, v, ox, oy):
        LX0, LX1, LY0, LY1 = 175, 1122, 706, 205
        def P(*a):
            return [z * K - (oy if n % 2 else ox) for n, z in enumerate(a)]
        if t <= 0.02:
            return
        i = int(t)
        ts = list(range(i + 1)) + ([t] if t > i else [])
        vmax = max(self.pico[i], v.max()) or 1
        xs = [LX0 + (LX1 - LX0) * s / t for s in ts]
        top = [int(k) for k in np.argsort(-v)[:10] if v[k] > 0]
        for k in sorted(self.visiveis, key=lambda k: v[k]):
            vals = list(self.M[k, :i + 1]) + ([v[k]] if t > i else [])
            pts = [tuple(P(x, LY0 - (LY0 - LY1) * y / vmax)) for x, y in zip(xs, vals)]
            forte = k in top
            d.line(pts, fill=self.cores[k] + ("c0" if forte else "55"),
                   width=round((1.5 if forte else 1.0) * K), joint="curve" if forte else None)
        itens = sorted((LY0 - (LY0 - LY1) * v[k] / vmax, k) for k in top)
        if not itens:
            return
        ys = [y for y, _ in itens]
        for j in range(1, len(ys)):
            ys[j] = max(ys[j], ys[j - 1] + 13)
        ys[-1] = min(ys[-1], 708)
        for j in range(len(ys) - 2, -1, -1):
            ys[j] = min(ys[j], ys[j + 1] - 13)
        for y, (yr, k) in zip(ys, itens):
            d.ellipse(P(LX1 - 2.5, yr - 2.5, LX1 + 2.5, yr + 2.5), fill=self.cores[k])
            d.text(P(LX1 + 8, y), cortar(self.rotulos[k], 12.5, 144, 700), font=fonte(12.5, 700),
                   fill=self.cores[k], anchor="lm", stroke_width=round(2 * K), stroke_fill="white")

    # ------------------------------------------------------------ barras
    def _posicoes(self):
        pos = np.zeros((self.nf, len(self.s.nomes)))
        p = None
        for f in range(self.nf):
            v = self.valores(self.t_de(f))
            rank = np.empty(len(v))
            rank[np.argsort(-v, kind="stable")] = np.arange(len(v))
            alvo = np.minimum(rank, self.ntop + 0.6)
            p = alvo.copy() if p is None else p + (alvo - p) * 0.17
            pos[f] = p
        return pos

    def barras(self, f):
        """(k, valor, topo da barra, quantidade visível) das barras desenhadas no quadro f."""
        v = self.valores(self.t_de(f))
        p = self.pos[f]
        for k in sorted(np.where(p < self.ntop - 0.4)[0], key=lambda k: v[k]):
            if v[k] > 0:
                yield int(k), v[k], self.y_top + p[k] * self.pitch

    def desloc_valor(self):
        return self.slot + (10 if self.slot else 8)

    def _escala(self, janela=36):
        """Encurta a escala quando um valor encostaria no cabeçalho."""
        lim = np.full(self.nf, float(self.xmax))
        meio, alto = self.bar_h / 2, self.tam_val * 0.42
        for f in range(self.nf):
            t = self.t_de(f)
            vmax = self.valores(t).max()
            caixas = self.caixas_cabecalho(t)
            for k, v, y in self.barras(f):
                for x, y0, y1 in caixas:
                    if y + meio - alto < y1 and y + meio + alto > y0:
                        fim = x - 8 - self.desloc_valor() - largura(self.fmt(v), self.tam_val)
                        novo = self.x0 + (fim - self.x0) * vmax / v
                        lim[f] = min(lim[f], max(novo, self.x0 + 150))
        ext = np.pad(lim, janela, mode="edge")
        minimo = np.array([ext[i:i + 2 * janela + 1].min() for i in range(self.nf)])
        ext = np.pad(minimo, janela, mode="edge")
        return np.convolve(ext, np.ones(2 * janela + 1) / (2 * janela + 1), mode="valid")

    # ------------------------------------------------------------ quadro
    def quadro(self, f):
        t = self.t_de(f)
        v = self.valores(t)
        vmax = v.max() or 1
        xmax, x0 = self.xm[f], self.x0
        img = Image.new("RGBA", (W * SS, H * SS), "white")
        d = ImageDraw.Draw(img)
        bruto = vmax / 3.2
        e = 10.0 ** math.floor(math.log10(bruto))
        passo = next(m * e for m in (1, 2, 2.5, 5, 10) if m * e >= bruto)
        for j in range(1, 6):
            x = x0 + (xmax - x0) * j * passo / vmax
            if x > 1000:
                break
            d.line(px(x, 96, x, 708), fill="#e6e6e6", width=round(1.2 * K))
        if self.fundo is not None:
            img.alpha_composite(self.fundo.crop(self.fcaixa), self.fcaixa[:2])
            self._bolhas(img, v)
        if self.cfg.get("linhas", True):
            ox, oy = int(150 * K), int(180 * K)
            cam = Image.new("RGBA", (W * SS - ox, H * SS - oy))
            self._linhas(ImageDraw.Draw(cam), t, v, ox, oy)
            img.alpha_composite(cam, (ox, oy))
        d = ImageDraw.Draw(img)
        s = self.s_bar
        for k, val, y in self.barras(f):
            fim = x0 + (xmax - x0) * val / vmax
            d.rectangle(px(x0, y, max(fim, x0 + 2), y + self.bar_h), fill=self.cores[k])
            d.text(px(x0 - 7, y + self.bar_h / 2), cortar(self.rotulos[k], self.tam_rot, x0 - 9),
                   font=fonte(self.tam_rot), fill="#222222", anchor="rm")
            if self.icone_spec[k]:
                ic = self.icone(k)
                if self.icone_spec[k][0] == "bandeira":
                    fx, fy = round(fim * K), round((y + .5 * s) * K)
                    img.alpha_composite(ic, (fx, fy))
                    d.rectangle([fx, fy, fx + ic.width, fy + ic.height], outline="#dddddd", width=2)
                else:
                    img.alpha_composite(ic, (round((fim + 5) * K + (self.slot * K - ic.width) / 2),
                                             round((y + self.bar_h / 2) * K) - ic.height // 2))
            d.text(px(fim + self.desloc_valor(), y + self.bar_h / 2), self.fmt(val), font=fonte(self.tam_val),
                   fill="#222222", anchor="lm", stroke_width=round(2 * K), stroke_fill="white")
        self._cabecalho(d, t)
        return img.convert("RGB").reduce(SS)

    def _cabecalho(self, d, t):
        ano, parte, sub = self.data(t)
        halo = dict(stroke_width=round(3 * K), stroke_fill="white")
        d.text(px(1272, 55), str(ano), font=fonte(72, 700), fill="#000000", anchor="rm", **halo)
        if sub:
            larg = largura(str(ano), 72, 700)
            d.text(px(1272 - larg - 12, 64), sub, font=fonte(36, 700), fill="#000000", anchor="rm", **halo)
        n = self.indicador
        if n:
            vao = 3
            seg = (297 - (n - 1) * vao) / n
            x = 975
            d.rectangle(px(x - 4, 91, 1276, 122), fill="white")
            for i in range(n):
                atual = i == parte - 1
                d.rectangle(px(x, 95, x + seg, 103), fill="#000000" if i < parte else "#d4d4d4")
                rot = MESES[i][0].upper() if n == 12 else f"{i + 1}º TRI"
                d.text(px(x + seg / 2, 113), rot, font=fonte(13, 700 if atual else 400),
                       fill="#000000" if atual else "#555555", anchor="mm")
                x += seg + vao
        for texto, y, tam, peso, cor in self.linhas_cabecalho(t):
            d.text(px(1272, y), texto, font=fonte(tam, peso), fill=cor, anchor="rm", **halo)

    # ------------------------------------------------------------ relatórios
    def resumo(self):
        s = self.s
        rot = lambda p: str(p[0]) if s.freq == "anual" else (
            f"{MESES[p[1]-1]}/{p[0]}" if s.freq == "mensal" else f"{p[1]}º tri/{p[0]}")
        print(f"Frequência {s.freq} · agregação {s.agregacao} · janela {s.janela}"
              + (f" · preços de {s.base}" if s.base else " · valores nominais"))
        print(f"{self.NT} pontos, de {rot(s.pontos[0])} a {rot(s.pontos[-1])} · {len(s.nomes)} categorias "
              f"· {self.ntop} barras · vídeo de {self.dur:.1f} s")
        for i in (0, self.NT - 1):
            print(f"\n{rot(s.pontos[i])}" + (f" — total {self.fmt(s.total[i])}" if s.total is not None else ""))
            for n, k in enumerate(np.argsort(-self.M[:, i], kind="stable")[:self.ntop], 1):
                extra = "" if self.rotulos[k] == s.nomes[k] else f"  (dado: {s.nomes[k]})"
                print(f"  {n:2}. {self.rotulos[k]}: {self.fmt(self.M[k, i])}  [{self.M[k, i]:.6g}]{extra}")
        if self.cfg.get("icones") or self.cfg.get("bandeiras"):
            sem = [self.rotulos[k] for k in self.visiveis if not self.icone_spec[k]]
            if sem:
                print(f"\nSem ícone ({len(sem)}): {sem}")
        if self.fundo is not None:
            sem = [self.rotulos[k] for k in self.visiveis if k not in self.centro]
            if sem:
                print(f"Sem posição no mapa: {sem}")
        if self.cortados:
            print(f'\nRótulos cortados (defina nomes curtos em "rotulos"): {self.cortados}')
        if s.total is not None and len(s.total) > 6:
            ant = np.median(s.total[-7:-1])
            if s.agregacao != "acumulado" and ant > 0 and s.total[-1] < 0.6 * ant:
                s.avisos.append("o último período tem total muito abaixo dos anteriores: pode estar incompleto")
        for a in s.avisos:
            print(f"AVISO: {a}")

    def conferir(self):
        ruins, pior, fora = 0, 0.0, 0
        meio, alto = self.bar_h / 2, self.tam_val * 0.36
        for f in range(self.nf):
            t = self.t_de(f)
            vmax = self.valores(t).max() or 1
            caixas = self.caixas_cabecalho(t)
            ruim = False
            for k, v, y in self.barras(f):
                fim = self.x0 + (self.xm[f] - self.x0) * v / vmax
                direita = fim + self.desloc_valor() + largura(self.fmt(v), self.tam_val)
                fora += direita > 1280
                for x, y0, y1 in caixas:
                    if y + meio - alto < y1 and y + meio + alto > y0 and direita > x:
                        ruim, pior = True, max(pior, direita - x)
            ruins += ruim
        longos = [n for n, x in (("título/total", self.linha_total(self.NT - 1)), ("linha2", self.linha2),
                                  ("fonte", self.linha3))
                  if largura(x, {"título/total": 24, "linha2": 16, "fonte": 13}[n], 500) > 620]
        print(f"Quadros com valor encoberto pelo cabeçalho: {ruins} de {self.nf}"
              + (f" (até {pior:.0f} px)" if ruins else ""))
        print(f"Valores fora da tela: {fora}")
        print(f"Rótulos cortados: {self.cortados or 'nenhum'}")
        if longos:
            print(f"Textos longos demais no cabeçalho (encurte): {longos}")
        return not (ruins or fora or longos or self.cortados)


# ---------------------------------------------------------------- vídeo
_CENA = None


def _iniciar(cfg):
    global _CENA
    _CENA = Cena(cfg)


def _segmento(args):
    ini, fim, saida = args
    import imageio_ffmpeg
    p = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                          "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264", "-preset", "medium",
                          "-crf", "19", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709",
                          "-color_trc", "bt709", "-threads", "2", saida], stdin=subprocess.PIPE)
    for f in range(ini, fim):
        p.stdin.write(_CENA.quadro(f).tobytes())
    p.stdin.close()
    if p.wait():
        raise RuntimeError(f"ffmpeg falhou em {saida}")


def render(cena, cfg, saida):
    import imageio_ffmpeg
    saida = Path(saida).resolve()
    saida.parent.mkdir(parents=True, exist_ok=True)
    nproc = max(1, (os.cpu_count() or 4) - 2)
    n = min(cena.nf, max(nproc, 24))
    cortes = [cena.nf * i // n for i in range(n + 1)]
    tmp = Path(tempfile.mkdtemp(prefix="progresso_", dir=saida.parent))
    try:
        segs = [(cortes[i], cortes[i + 1], str(tmp / f"seg_{i:03d}.mp4")) for i in range(n)]
        with Pool(nproc, initializer=_iniciar, initargs=(cfg,)) as pool:
            pool.map(_segmento, segs, chunksize=1)
        (tmp / "lista.txt").write_text("".join(f"file '{Path(s[2]).name}'\n" for s in segs))
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-f", "concat", "-safe", "0",
                        "-i", str(tmp / "lista.txt"), "-c", "copy", "-movflags", "+faststart", str(saida)], check=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)       # apenas a pasta temporária criada acima
    print(f"{saida} · {cena.nf} quadros · {cena.dur:.1f} s")


def preview(cena, tempos, pasta):
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    imgs = []
    for s in tempos.split(","):
        f = cena.nf - 1 if s.strip() == "fim" else min(cena.nf - 1, int(float(s) * FPS))
        im = cena.quadro(f)
        arq = pasta / f"prev_{s.strip()}.png"
        im.save(arq)
        imgs.append(im)
        print(arq)
    folha = Image.new("RGB", (1920, 540 * ((len(imgs) + 1) // 2)), "#888888")
    for i, im in enumerate(imgs):
        folha.paste(im.resize((958, 538), Image.LANCZOS), ((i % 2) * 962, (i // 2) * 540))
    folha.save(pasta / "folha.png")
    print(pasta / "folha.png")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("comando", choices=["resumo", "preview", "conferir", "render"])
    ap.add_argument("config")
    ap.add_argument("video", nargs="?")
    ap.add_argument("--tempos", help="segundos separados por vírgula; aceita 'fim'")
    ap.add_argument("--saida", default="preview")
    a = ap.parse_args()
    if a.comando == "render" and not a.video:
        ap.error("render precisa do nome do vídeo de saída")
    try:
        cena = Cena(a.config)
        if a.comando == "resumo":
            cena.resumo()
        elif a.comando == "preview":
            d = cena.dur
            preview(cena, a.tempos or f"0,{d*.25:.0f},{d*.6:.0f},fim", a.saida)
        elif a.comando == "conferir":
            sys.exit(0 if cena.conferir() else 1)
        else:
            for x in cena.s.avisos:
                print(f"AVISO: {x}")
            render(cena, str(Path(a.config).resolve()), a.video)
    except Erro as e:
        sys.exit(f"ERRO: {e}")


if __name__ == "__main__":
    main()
