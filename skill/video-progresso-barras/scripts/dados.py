"""Leitura, agregação e deflacionamento dos dados do vídeo de progresso."""
import collections, csv, datetime as dt, json, math, re, unicodedata
from dataclasses import dataclass
from pathlib import Path
import numpy as np

SKILL = Path(__file__).resolve().parent.parent
MESES = "jan fev mar abr mai jun jul ago set out nov dez".split()
_NUM_MES = {m: i + 1 for i, m in enumerate(MESES)}
_NUM_MES.update({"feb": 2, "apr": 4, "may": 5, "aug": 8, "sep": 9, "oct": 10, "dec": 12, "ene": 1, "dic": 12})
_FREQ = {"mensal": 12, "trimestral": 4, "anual": 1}


class Erro(Exception):
    """Problema nos dados ou na configuração que o usuário precisa resolver."""


def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s).strip()


def chave(s):
    """Chave de comparação de categorias: ignora acentos, caixa e zeros à esquerda de códigos."""
    n = norm(s)
    return str(int(n)) if n.isdigit() else n


# ---------------------------------------------------------------- leitura
def ler_tabela(caminho, aba=None, delimitador=None, codificacao=None):
    """Devolve (cabeçalho, iterador de linhas)."""
    ext = caminho.suffix.lower()
    if ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(caminho, read_only=True, data_only=True)
        ws = wb[aba] if aba else wb.worksheets[0]
        ws.reset_dimensions()          # exportações de alguns sistemas declaram o tamanho errado
        it = ws.iter_rows(values_only=True)
    elif ext == ".json":
        regs = json.loads(caminho.read_text(encoding="utf-8-sig"))
        cab = list(dict.fromkeys(k for r in regs for k in r))
        return cab, ([r.get(k) for k in cab] for r in regs)
    else:
        if not codificacao:
            codificacao = "utf-8-sig"
            try:
                with open(caminho, encoding=codificacao) as f:
                    while f.read(1 << 20):
                        pass
            except UnicodeDecodeError:
                codificacao = "latin-1"
        f = open(caminho, encoding=codificacao, newline="")
        if not delimitador:
            primeira = f.readline()
            f.seek(0)
            delimitador = max(";,\t|", key=primeira.count)
        it = csv.reader(f, delimiter=delimitador)
    cab = next(it)
    return ["" if c is None else str(c).strip() for c in cab], it


def numero(x, decimal=None):
    if x is None or isinstance(x, bool):
        return 0.0
    if isinstance(x, (int, float)):
        return 0.0 if x != x else float(x)
    s = re.sub(r"[\s\u00a0]|R\$|US\$|%", "", str(x))
    if s in ("", "-", "–", "...", "NA", "N/A", "nan"):
        return 0.0
    if not decimal:
        if "," in s and "." in s:
            decimal = "," if s.rfind(",") > s.rfind(".") else "."
        elif "," in s:
            decimal = ","
        elif s.count(".") > 1:
            decimal = ","
        else:
            decimal = "."
    s = s.replace(".", "").replace(",", ".") if decimal == "," else s.replace(",", "")
    return float(s)


def mes_de(x):
    if isinstance(x, (int, float)):
        return int(x)
    s = norm(x)
    m = re.match(r"(\d{1,2})\b", s)
    if m:
        return int(m.group(1))
    if s[:3] in _NUM_MES:
        return _NUM_MES[s[:3]]
    raise Erro(f"mês não reconhecido: {x!r}")


def periodo_de(x):
    """Converte um valor em (ano, parte, frequência)."""
    if isinstance(x, (dt.date, dt.datetime)):
        return x.year, x.month, "mensal"
    if isinstance(x, float) and x.is_integer():
        x = int(x)
    s = norm(x)
    padroes = [
        (r"(\d{4})$", lambda g: (int(g[0]), 0, "anual")),
        (r"(\d{4})(\d{2})$", lambda g: (int(g[0]), int(g[1]), "mensal")),
        (r"(\d{4})[-/.](\d{1,2})([-/.]\d{1,2})?([ t].*)?$", lambda g: (int(g[0]), int(g[1]), "mensal")),
        (r"\d{1,2}[-/.](\d{1,2})[-/.](\d{4})$", lambda g: (int(g[1]), int(g[0]), "mensal")),
        (r"(\d{1,2})[-/.](\d{4})$", lambda g: (int(g[1]), int(g[0]), "mensal")),
        (r"(\d{4})[-/ .]?[tq]([1-4])$", lambda g: (int(g[0]), int(g[1]), "trimestral")),
        (r"([1-4])[oº]?[ ]?[tq][-/ .]?(\d{4})$", lambda g: (int(g[1]), int(g[0]), "trimestral")),
        (r"[tq]([1-4])[-/ .]?(\d{4})$", lambda g: (int(g[1]), int(g[0]), "trimestral")),
    ]
    for p, f in padroes:
        m = re.match(p, s)
        if m:
            return f(m.groups())
    m = re.match(r"([a-z]+)\.?[-/ ]+(?:de )?(\d{4})$", s)
    if m and m.group(1)[:3] in _NUM_MES:
        return int(m.group(2)), _NUM_MES[m.group(1)[:3]], "mensal"
    m = re.match(r"(\d{4})[-/ ]+([a-z]+)\.?$", s)
    if m and m.group(2)[:3] in _NUM_MES:
        return int(m.group(1)), _NUM_MES[m.group(2)[:3]], "mensal"
    raise Erro(f"período não reconhecido: {x!r}")


def registros(cfg, base):
    """Gera (categoria, ano, parte, frequência, valor) a partir do arquivo."""
    d = cfg["dados"]
    caminho = Path(d["arquivo"]).expanduser()
    if not caminho.is_absolute():
        caminho = base / caminho
    cab, linhas = ler_tabela(caminho, d.get("aba"), d.get("delimitador"), d.get("codificacao"))

    def col(nome):
        if isinstance(nome, int):
            return nome
        if nome in cab:
            return cab.index(nome)
        iguais = [i for i, c in enumerate(cab) if norm(c) == norm(nome)]
        if iguais:
            return iguais[0]
        raise Erro(f"coluna {nome!r} não existe. Colunas: {cab}")

    filtros = [(col(k), {chave(z) for z in (v if isinstance(v, list) else [v])})
               for k, v in d.get("filtro", {}).items()]
    dec = d.get("decimal")
    anos_cols = cats_cols = None
    if "anos_em_colunas" in d:
        rx = re.compile(d["anos_em_colunas"])
        anos_cols = [(i, int(rx.search(c).group(1))) for i, c in enumerate(cab) if rx.search(c)]
        if not anos_cols:
            raise Erro(f"nenhuma coluna casa com anos_em_colunas={rx.pattern!r}. Colunas: {cab}")
    if "categorias_em_colunas" in d:
        lista = d["categorias_em_colunas"]
        usadas = {col(d[k]) for k in ("periodo", "ano", "mes", "trimestre") if k in d}
        cats_cols = [i for i in range(len(cab)) if i not in usadas] if lista is True else [col(c) for c in lista]

    c_cat = None if cats_cols else col(d["categoria"])
    c_val = None if (cats_cols or anos_cols) else col(d["valor"])
    c_per = col(d["periodo"]) if "periodo" in d else None
    c_ano = col(d["ano"]) if "ano" in d else None
    c_mes = col(d["mes"]) if "mes" in d else None
    c_tri = col(d["trimestre"]) if "trimestre" in d else None

    for n, lin in enumerate(linhas, start=2):
        lin = list(lin) + [None] * (len(cab) - len(lin))
        if all(z in (None, "") for z in lin):
            continue
        if any(chave(lin[i]) not in v for i, v in filtros):
            continue
        try:
            if anos_cols:
                parte, freq = (mes_de(lin[c_mes]), "mensal") if c_mes is not None else (0, "anual")
                for i, ano in anos_cols:
                    v = numero(lin[i], dec)
                    yield str(lin[c_cat]).strip(), ano, parte, freq, v
                continue
            if c_per is not None:
                ano, parte, freq = periodo_de(lin[c_per])
            else:
                ano = int(float(str(lin[c_ano]).strip()))
                if c_mes is not None:
                    parte, freq = mes_de(lin[c_mes]), "mensal"
                elif c_tri is not None:
                    parte, freq = int(re.search(r"[1-4]", str(lin[c_tri])).group()), "trimestral"
                else:
                    parte, freq = 0, "anual"
            if cats_cols:
                for i in cats_cols:
                    yield cab[i], ano, parte, freq, numero(lin[i], dec)
            else:
                cat = lin[c_cat]
                if isinstance(cat, float) and cat.is_integer():
                    cat = int(cat)
                yield str(cat).strip(), ano, parte, freq, numero(lin[c_val], dec)
        except Erro as e:
            raise Erro(f"linha {n}: {e}")
        except (ValueError, TypeError, AttributeError) as e:
            raise Erro(f"linha {n}: valor inválido ({e}): {lin[:8]}")


# ---------------------------------------------------------------- índice de preços
def carregar_indice(cfg, base):
    inf = cfg.get("inflacao")
    if not inf:
        return None
    nome = inf["indice"]
    pronto = SKILL / "assets/indices" / f"{nome}.json"
    caminho = pronto if pronto.exists() else Path(nome).expanduser()
    if not caminho.is_absolute():
        caminho = base / caminho
    if not caminho.exists():
        raise Erro(f"índice {nome!r} não encontrado. Gere com scripts/atualizar_indice.py.")
    return {k: float(v) for k, v in json.loads(caminho.read_text()).items() if re.match(r"\d{4}-\d{2}$", k)}


def indice_mensal(ind, ano, mes, lacunas):
    k = f"{ano}-{mes:02d}"
    if k in ind:
        return ind[k]
    chaves = sorted(ind)
    antes = [c for c in chaves if c < k]
    depois = [c for c in chaves if c > k]
    if not antes or not depois:
        raise Erro(f"o índice vai de {chaves[0]} a {chaves[-1]} e não cobre {k}")
    ord_ = lambda c: int(c[:4]) * 12 + int(c[5:])
    a, b = antes[-1], depois[0]
    u = (ord_(k) - ord_(a)) / (ord_(b) - ord_(a))
    lacunas.add(k)
    return math.exp(math.log(ind[a]) * (1 - u) + math.log(ind[b]) * u)


# ---------------------------------------------------------------- série pronta
@dataclass
class Serie:
    pontos: list          # [(ano, parte)] do fim de cada janela
    freq: str
    nomes: list           # chaves das categorias exibidas
    M: np.ndarray         # categorias x pontos
    total: object         # np.ndarray ou None
    agregacao: str
    janela: int
    base: object          # "AAAA-MM" dos preços de referência, ou None
    inicio: tuple
    avisos: list


def preparar(cfg, base_dir):
    avisos = []
    somas = collections.defaultdict(float)
    freqs = set()
    for cat, ano, parte, freq, v in registros(cfg, base_dir):
        somas[cat, ano, parte] += v
        freqs.add(freq)
    if not somas:
        raise Erro("nenhum registro lido (confira o filtro e o nome das colunas)")
    if len(freqs) > 1:
        raise Erro(f"o arquivo mistura períodos diferentes: {sorted(freqs)}")
    origem = freqs.pop()
    freq = cfg.get("frequencia", origem)
    if _FREQ[freq] > _FREQ[origem]:
        raise Erro(f"dados {origem}is não permitem vídeo {freq}")
    n = _FREQ[freq]
    mult = cfg.get("multiplicador", 1)

    def ordinal(ano, parte, f):
        return ano * _FREQ[f] + (parte - 1 if f != "anual" else 0)

    # trabalha na frequência de origem (para deflacionar) e só depois reagrupa
    passo_origem = _FREQ[origem] // n
    cats = list(dict.fromkeys(k[0] for k in somas))
    ords = [ordinal(a, p, origem) for _, a, p in somas]
    ini, fim = min(ords), max(ords)
    totais = collections.defaultdict(float)
    for (c, a, p), v in somas.items():
        totais[ordinal(a, p, origem)] += abs(v)
    while fim > ini and totais[fim] == 0:
        fim -= 1                                   # meses futuros zerados em tabelas anuais

    def limite(txt, ultimo):
        a, p, f = periodo_de(txt)
        k = _FREQ[origem]
        if f == "anual":
            return a * k + (k - 1 if ultimo else 0)
        meses = 12 // _FREQ[f]
        mes = p * meses if ultimo else (p - 1) * meses + 1
        return a * k + (mes - 1) // (12 // k)

    if cfg.get("de"):
        ini = max(ini, limite(cfg["de"], False))
    if cfg.get("ate"):
        fim = min(fim, limite(cfg["ate"], True))

    ind = carregar_indice(cfg, base_dir)
    base_preco = None
    lacunas = set()
    fatores = {}
    if ind:
        pedido = cfg["inflacao"].get("base", "auto")
        base_preco = max(ind) if pedido == "auto" else pedido
        if base_preco not in ind:
            raise Erro(f"base {base_preco} não está no índice")
        meses_por = 12 // _FREQ[origem]
        ult = int(max(ind)[:4]) * 12 + int(max(ind)[5:]) - 1
        while fim >= ini and fim * meses_por > ult:
            avisos.append(f"período {_rotulo(fim, origem)} ficou de fora: o índice só vai até {max(ind)}")
            fim -= 1
        for o in range(ini, fim + 1):
            ms = [o * meses_por + j for j in range(meses_por) if o * meses_por + j <= ult]
            media = np.mean([indice_mensal(ind, m // 12, m % 12 + 1, lacunas) for m in ms])
            fatores[o] = ind[base_preco] / media
        if lacunas:
            avisos.append(f"índice sem {', '.join(sorted(lacunas))}: interpolado")
    if fim < ini:
        raise Erro("não sobrou nenhum período")

    g_ini, g_fim = ini // passo_origem, fim // passo_origem
    if passo_origem > 1:
        if ini % passo_origem:
            avisos.append(f"o primeiro período ({_rotulo(g_ini, freq)}) está incompleto")
        if fim % passo_origem != passo_origem - 1:
            avisos.append(f"o último período ({_rotulo(g_fim, freq)}) está incompleto: "
                          f"os dados vão até {_rotulo(fim, origem)}")
    T = g_fim - g_ini + 1
    agreg = cfg.get("agregacao", "soma_movel" if freq != "anual" else "valor")
    if agreg not in ("soma_movel", "valor", "acumulado"):
        raise Erro(f"agregacao desconhecida: {agreg!r}")
    if agreg == "valor" and passo_origem > 1:
        avisos.append("os períodos de origem foram somados; para estoques ou taxas, use a frequência original")

    bruto = {c: np.zeros(T) for c in cats}
    presentes = {c: np.zeros(T, bool) for c in cats}
    for (c, a, p), v in somas.items():
        o = ordinal(a, p, origem)
        if ini <= o <= fim:
            g = o // passo_origem - g_ini
            bruto[c][g] += v * mult * fatores.get(o, 1.0)
            presentes[c][g] = True
    vazios = [_rotulo(g_ini + i, freq) for i in range(T) if not any(presentes[c][i] for c in cats)]
    if vazios:
        avisos.append(f"{len(vazios)} período(s) sem nenhum dado, ex.: {vazios[:4]}")
    if cfg.get("lacunas") == "interpolar":
        for c in cats:
            tem = np.flatnonzero(presentes[c])
            if len(tem) > 1:
                dentro = np.arange(tem[0], tem[-1] + 1)
                bruto[c][dentro] = np.interp(dentro, tem, bruto[c][tem])
    elif agreg == "valor":
        furos = sum(1 for c in cats if presentes[c].any()
                    and (~presentes[c][np.flatnonzero(presentes[c])[0]:]).any())
        if furos:
            avisos.append(f"{furos} categoria(s) com períodos faltando (viram zero; "
                          f'use "lacunas": "interpolar" se for o caso)')

    janela = cfg.get("janela", n) if agreg == "soma_movel" else 1
    if T < janela + 1:
        raise Erro(f"são necessários pelo menos {janela + 1} períodos; há {T}")

    def agregar(v):
        if agreg == "acumulado":
            return np.cumsum(v)
        if janela > 1:
            return np.convolve(v, np.ones(janela), mode="valid")
        return v.copy()

    achar = lambda nomes: {c for c in cats if chave(c) in {chave(x) for x in nomes}}
    for campo in ("excluir", "excluir_do_total"):
        nao = [x for x in cfg.get(campo, []) if not achar([x])]
        if nao:
            avisos.append(f"{campo}: categorias não encontradas {nao}")
    linha_total = cfg.get("linha_total")
    if linha_total and not achar([linha_total]):
        raise Erro(f"linha_total {linha_total!r} não está nos dados")
    fora = achar(cfg.get("excluir", []) + ([linha_total] if linha_total else []))
    nomes = [c for c in cats if c not in fora]
    M = np.array([agregar(bruto[c]) for c in nomes])
    if not len(nomes) or M.max() <= 0:
        raise Erro("não há valores positivos para mostrar")
    if M.min() < -1e-9:
        i = np.unravel_index(M.argmin(), M.shape)[0]
        raise Erro(f"há valores negativos (ex.: {nomes[i]}); barras exigem valores de zero para cima")
    M = np.maximum(M, 0)

    total = None
    if cfg.get("total", True):
        if linha_total:
            total = agregar(sum(bruto[c] for c in achar([linha_total])))
        else:
            sem = achar(cfg.get("excluir_do_total", []))
            total = agregar(sum(bruto[c] for c in cats if c not in sem))

    pontos = [_par(g_ini + i, freq) for i in range(janela - 1, T)]
    return Serie(pontos, freq, nomes, M, total, agreg, janela, base_preco, _par(g_ini, freq), avisos)


def _par(o, f):
    k = _FREQ[f]
    return (o // k, o % k + 1) if f != "anual" else (o, 0)


def _rotulo(o, f):
    a, p = _par(o, f)
    return str(a) if f == "anual" else (f"{MESES[p - 1]}/{a}" if f == "mensal" else f"{p}º tri/{a}")
