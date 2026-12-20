"""Baixa um índice de preços mensal e grava como {"AAAA-MM": valor}.

  python atualizar_indice.py cpi_u_eua saida.json [--de 1990]   # CPI-U, BLS (para valores em US$)
  python atualizar_indice.py ipca      saida.json [--de 1990]   # IPCA número-índice, IBGE (para R$)
"""
import argparse, datetime as dt, json, urllib.request
from pathlib import Path


def pedir(url, corpo=None):
    req = urllib.request.Request(url, data=corpo, headers={"User-Agent": "video-progresso",
                                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def cpi_u(de, ate):
    out = {}
    for a in range(de, ate + 1, 10):            # a API sem chave aceita 10 anos por consulta
        corpo = json.dumps({"seriesid": ["CUUR0000SA0"], "startyear": str(a), "endyear": str(min(a + 9, ate))})
        r = pedir("https://api.bls.gov/publicAPI/v1/timeseries/data/", corpo.encode())
        if r.get("status") != "REQUEST_SUCCEEDED":
            raise SystemExit(f"BLS: {r.get('message')}")
        for x in r["Results"]["series"][0]["data"]:
            if x["period"] != "M13" and x["value"] not in ("-", ""):
                out[f"{x['year']}-{x['period'][1:]}"] = float(x["value"])
    return out


def ipca(de, ate):
    r = pedir("https://apisidra.ibge.gov.br/values/t/1737/n1/all/v/2266/p/all")
    out = {}
    for x in r[1:]:
        p = x["D3C"]
        if de <= int(p[:4]) <= ate and x["V"] not in ("-", "...", ".."):
            out[f"{p[:4]}-{p[4:]}"] = float(x["V"])
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("indice", choices=["cpi_u_eua", "ipca"])
    ap.add_argument("saida")
    ap.add_argument("--de", type=int, default=1990)
    a = ap.parse_args()
    dados = (cpi_u if a.indice == "cpi_u_eua" else ipca)(a.de, dt.date.today().year)
    if not dados:
        raise SystemExit("nenhum dado recebido")
    Path(a.saida).write_text(json.dumps(dict(sorted(dados.items())), indent=0))
    print(f"{a.saida}: {len(dados)} meses, de {min(dados)} a {max(dados)}")
