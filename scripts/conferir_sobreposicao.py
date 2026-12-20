"""Confere se algum valor fica encoberto pelo cabeçalho.
Uso: python scripts/conferir_sobreposicao.py exportacoes_por_produto
"""
import sys, importlib; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
V=importlib.import_module(sys.argv[1]); K=V.K
TAM = 25
def larg(t,tam,p=400): return V.fonte(tam,p).getlength(t)/K
def caixas(tot):
    br,bm=map(int,V.BASE.split("-"))
    l2 = max(larg("Por categoria de produto · 12 meses · US$ de nov/2026 (FOB)",16,500), larg("Acumulado em 12 meses · US$ de nov/2026 (FOB)",16,500), larg("Por país de origem · 12 meses · US$ de nov/2026 (FOB)",16,500)) if False else None
    return [(1272-larg("2026",72,700),30,80), (1272-larg("2026",72,700)-12-larg("NOV",36,700),51,78), (959,93,121),
            (1272-larg(f"Exportações do Brasil: {V.dinheiro(tot,1)}",24,700),128,150),
            (L2,156,171),(L3,176,189)]
src=Path(V.__file__).read_text()
sub = "Por categoria de produto" if "Por categoria" in src else "Por país de origem" if "Por país de origem" in src else "Acumulado em 12 meses"
L2 = 1272-larg(f"{sub} · 12 meses · US$ de nov/2026 (FOB)" if sub.startswith("Por") else "Acumulado em 12 meses · US$ de nov/2026 (FOB)",16,500)
fonte_txt = "Fonte: Comex Stat/MDIC (capítulos SH2) · Inflação: CPI-U (BLS, EUA)" if "capítulos SH2)" in src else "Fonte: Comex Stat/MDIC · Inflação: CPI-U (BLS, EUA)"
L3 = 1272-larg(fonte_txt,13)
ruins=[]
for f in range(V.NF):
    t=V.t_de(f); v=V.valores(t); p=V.POS[f]
    cx=caixas(float(np.interp(t,range(V.NT),V.TOTAL)))
    xm = V.XM[f] if hasattr(V,"XM") else V.XMAX
    for k in np.where(p<V.NTOP-0.4)[0]:
        if v[k]<=0: continue
        y=V.Y_TOP+p[k]*V.PITCH
        fim=V.X0+(xm-V.X0)*v[k]/v.max()
        dir_=fim+V.FLAG_W+9+larg(V.dinheiro(v[k]),TAM)
        if any(dir_>x and y+11<y1 and y+29>y0 for x,y0,y1 in cx): ruins.append(f); break
print(sys.argv[1], "| quadros com valor encoberto:", len(ruins), f"({len(ruins)/V.FPS:.1f} s)", ruins[:3])
