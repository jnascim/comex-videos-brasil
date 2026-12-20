# config.json

Caminhos relativos valem a partir da pasta do próprio `config.json`.

## Conteúdo
- [Leitura dos dados](#leitura-dos-dados)
- [Cálculo](#cálculo)
- [Textos e valores](#textos-e-valores)
- [Aparência e tempo](#aparência-e-tempo)
- [Exemplos](#exemplos)

## Leitura dos dados (`dados`)

| campo | uso |
|---|---|
| `arquivo` | XLSX, CSV/TSV ou JSON (lista de objetos) |
| `aba` | aba do XLSX (padrão: a primeira) |
| `delimitador`, `codificacao`, `decimal` | CSV; detectados sozinhos. Fixe `"decimal": ","` se houver `1.234` querendo dizer mil duzentos e trinta e quatro |
| `filtro` | `{"coluna": valor}` ou `{"coluna": [v1, v2]}` para usar só parte das linhas |

Há três formatos de tabela:

1. **Longo** (uma linha por período e categoria): `categoria`, `valor` e o período em `periodo` (uma coluna: `2024`, `2024-03`, `03/2024`, `15/03/2024`, `mar/2024`, `2024-T1`, `202403` ou data) ou em `ano` + `mes` / `trimestre`.
2. **Anos em colunas** (uma coluna por ano, como as tabelas do Comex Stat): `categoria`, `anos_em_colunas` (expressão regular cujo primeiro grupo é o ano, ex.: `"^(\\d{4})"`) e, se mensal, `mes`.
3. **Categorias em colunas** (uma coluna por categoria): `periodo` (ou `ano`/`mes`) e `categorias_em_colunas`: `true` (todas as demais colunas) ou uma lista.

Linhas repetidas do mesmo período e categoria são somadas.

## Cálculo

| campo | padrão | uso |
|---|---|---|
| `frequencia` | a dos dados | `"trimestral"` ou `"anual"` para reagrupar por soma |
| `agregacao` | `soma_movel` (mensal/trimestral), `valor` (anual) | ou `acumulado` |
| `janela` | 12 meses / 4 trimestres | tamanho da soma móvel |
| `de`, `ate` | tudo | recorte, ex.: `"2010-01"`, `"2024"` |
| `multiplicador` | 1 | ex.: `1000` se o arquivo está em milhares |
| `excluir` | | categorias que não viram barra (continuam no total) |
| `excluir_do_total` | | categorias fora do total |
| `linha_total` | | categoria do arquivo que já é o total (ex.: `"Mundo"`) |
| `total` | `true` | `false` quando somar não faz sentido (taxas, médias) |
| `lacunas` | zero | `"interpolar"` para estoques com períodos faltando |
| `inflacao` | sem correção | `{"indice": "cpi_u_eua"}` ou `{"indice": "ipca.json", "base": "2026-11", "nome": "IPCA (IBGE)"}` |

`indice` é `cpi_u_eua` (incluído) ou um arquivo `{"AAAA-MM": número-índice}`. Para gerar ou atualizar:

```bash
PY scripts/atualizar_indice.py ipca ipca.json --de 1995
```
```bash
PY scripts/atualizar_indice.py cpi_u_eua cpi.json --de 1995
```

Sem `base`, os preços são os do último mês do índice. Meses sem índice são interpolados; períodos posteriores ao índice ficam de fora, com aviso.

## Textos e valores

- `textos.titulo` (obrigatório): vem antes do total ("Exportações do Brasil: US$ 391,4 bi").
- `textos.subtitulo`, `textos.nota` (ex.: `"(FOB)"`), `textos.fonte`. A segunda linha é montada sozinha (janela e preços de referência); `textos.linha2` substitui por inteiro.
- `valor`: `{"prefixo": "US$ ", "sufixo": " t", "casas": 1, "escala": true}`. Com `escala`, abrevia em mil, mi, bi, tri.

## Aparência e tempo

| campo | uso |
|---|---|
| `rotulos` | `{"valor no arquivo": "nome exibido"}`, inclusive para códigos |
| `cores` | `{"categoria": "#rrggbb"}` |
| `icones` | `{"categoria": "🚗"}`, ou código de país (`"br"`), ou caminho de PNG/JPG/SVG |
| `bandeiras` | `true` para reconhecer países pelo nome |
| `mapa` | `true` ou `{"destaque": "br"}` |
| `linhas` | `false` tira as linhas históricas do fundo |
| `top` | número de barras (16) |
| `tempo` | `{"passo": segundos por período, "intro": 1.5, "fim": 6}`; o passo padrão é 0,3 s (mensal), 0,8 s (trimestral), 2 s (anual), mais lento em séries curtas |

Em `rotulos`, `cores`, `icones` e `excluir`, acentos, maiúsculas e zeros à esquerda de códigos são ignorados.

## Exemplos

Comércio exterior por país (tabela do Comex Stat com meses nas linhas e anos nas colunas):

```json
{
  "dados": {"arquivo": "exportacao.xlsx", "mes": "Mês", "categoria": "Países", "anos_em_colunas": "^(\\d{4})"},
  "excluir": ["Não Declarados", "A Designar", "Provisão de Navios e Aeronaves", "Bancos Centrais"],
  "inflacao": {"indice": "cpi_u_eua"},
  "valor": {"prefixo": "US$ "},
  "bandeiras": true,
  "mapa": {"destaque": "br"},
  "textos": {"titulo": "Exportações do Brasil", "nota": "(FOB)", "fonte": "Fonte: Comex Stat/MDIC"}
}
```

Categorias com emoji, a partir de CSV longo com códigos:

```json
{
  "dados": {"arquivo": "produtos.csv", "periodo": "mes", "categoria": "codigo", "valor": "valor"},
  "rotulos": {"27": "Petróleo e combustíveis", "12": "Soja e oleaginosas"},
  "icones": {"27": "🛢", "12": "🫘"},
  "valor": {"prefixo": "US$ "},
  "textos": {"titulo": "Exportações do Brasil", "subtitulo": "Por categoria de produto"}
}
```

Série anual com uma coluna por categoria, sem dinheiro:

```json
{
  "dados": {"arquivo": "producao.csv", "periodo": "Ano", "categorias_em_colunas": true},
  "valor": {"sufixo": " t"},
  "textos": {"titulo": "Produção de frutas", "fonte": "Fonte: ..."}
}
```
