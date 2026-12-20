# Vídeos do comércio exterior do Brasil (1997–2026)

Scripts que geram quatro vídeos de "corrida de barras" (1920×1080, 30 fps, cerca de 112 s) com dados do Comex Stat/MDIC.

| Script (`scripts/`) | Vídeo | Dados (`dados/`) |
|---|---|---|
| `exportacoes_por_pais.py` | Exportações por país de destino, com mapa | `exportacao_por_pais.xlsx` |
| `importacoes_por_pais.py` | Importações por país de origem, com mapa | `importacao_por_pais.xlsx` |
| `exportacoes_por_produto.py` | Exportações por capítulo SH2 | `exportacao_por_produto.xlsx` |
| `importacoes_por_produto.py` | Importações por capítulo SH2 | `importacao_por_produto.xlsx` |

`conferir_sobreposicao.py` verifica se algum valor fica encoberto pelo cabeçalho.

## Como gerar

Requer Python 3 e macOS (os vídeos por produto usam a fonte Apple Color Emoji para os ícones).

```bash
python3 -m venv .venv
```

```bash
.venv/bin/pip install -r requirements.txt
```

```bash
.venv/bin/python scripts/exportacoes_por_pais.py render saida/exportacoes_por_pais.mp4
```

Para ver quadros avulsos (instantes em segundos), use `preview 0,60,111`. As imagens ficam em `saida/tmp/`.

## Skill para outros dados

`skill/video-progresso-barras/` é uma skill do Claude que gera o mesmo modelo de vídeo a partir de outras fontes (XLSX, CSV ou JSON; dados mensais, trimestrais ou anuais; correção por CPI ou IPCA). Os campos da configuração estão em [`references/configuracao.md`](skill/video-progresso-barras/references/configuracao.md).

Para instalar no Claude Code, a partir da pasta do repositório:

```bash
mkdir -p ~/.claude/skills && cp -R skill/video-progresso-barras ~/.claude/skills/
```

Ela traz as próprias bandeiras, mapa, fonte e índice CPI, com as licenças em `assets/`.

## Método

- Cada valor é a soma dos últimos 12 meses; o vídeo vai de dezembro de 1997 a novembro de 2026.
- Valores FOB em dólares de novembro de 2026, corrigidos mês a mês pelo CPI-U dos EUA (BLS, série `CUUR0000SA0`).
- Outubro de 2025 não foi publicado pelo BLS; é a média geométrica de setembro e novembro.
- Fora do ranking (mas somados no total): itens que não são países, "Brasil" como origem de importação e o capítulo 99, "Transações especiais".
- Os nomes das categorias são versões curtas das descrições dos capítulos SH2.

## Fontes e licenças

- Dados de comércio e tabelas auxiliares: [Comex Stat/MDIC](https://comexstat.mdic.gov.br/), baixados em 20/12/2026 (conforme o nome dos arquivos).
- Inflação: [U.S. Bureau of Labor Statistics](https://www.bls.gov/cpi/).
- Bandeiras: [flag-icons](https://github.com/lipis/flag-icons) (MIT).
- Mapa: [world-atlas](https://github.com/topojson/world-atlas), derivado do Natural Earth.
- Fonte: Roboto Condensed, via Fontsource (ver licença na pasta).

Os vídeos finais não estão no repositório.
