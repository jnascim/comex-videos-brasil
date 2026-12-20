---
name: video-progresso-barras
description: Gera vídeo MP4 (1920x1080) de progresso no tempo, em formato de corrida de barras ("bar chart race"), a partir de qualquer planilha ou arquivo de dados (XLSX, CSV, JSON), no modelo dos vídeos de exportações e importações do Brasil (barras ranqueadas que trocam de posição, bandeiras ou ícones, ano com indicador de mês, total no cabeçalho, linhas históricas ao fundo, mapa opcional, correção por inflação). Use sempre que o usuário pedir um vídeo de evolução, progresso, ranking animado, corrida de barras ou "o mesmo modelo de vídeo" com outros dados (comércio exterior, orçamento, vendas, população, matrículas, grants, eleições, qualquer série por categoria ao longo do tempo), mesmo que não diga "bar chart race".
---

# Vídeo de progresso (corrida de barras)

Os scripts fazem a leitura, a agregação, a correção por inflação e o desenho. O seu trabalho é entender os dados, escrever um `config.json`, conferir os números e olhar os quadros antes de gerar o vídeo. Não reescreva o gerador para um caso específico: quase tudo se resolve na configuração.

## Preparação (uma vez por máquina)

```bash
python3 -m venv ~/.cache/video-progresso/venv && ~/.cache/video-progresso/venv/bin/pip install -q -r <pasta-da-skill>/requirements.txt
```

Nos comandos abaixo, `PY` é `~/.cache/video-progresso/venv/bin/python` e `VP` é `<pasta-da-skill>/scripts/video_progresso.py`.

## Passos

1. **Inspecione o arquivo.** Cabeçalhos, primeiras linhas, unidade dos valores (unidades, milhares, milhões?), periodicidade, se há linha de total, categorias que não deveriam competir ("Não declarado", "Outros", "Total") e se o último período está completo. Um total misturado com as categorias ou um último ano pela metade distorcem o vídeo sem gerar erro.
2. **Decida o que o número significa**, porque isso define a agregação:
   - *Fluxo* (exportações, vendas, gastos) mensal ou trimestral: `soma_movel` (12 meses), o padrão. Evita o sobe e desce sazonal.
   - *Fluxo anual*, *estoque* ou *taxa* (população, saldo, percentual): `valor`.
   - "Quanto já somou desde o início": `acumulado`.
   - Dinheiro em série de vários anos: corrija pela inflação (`inflacao`), com CPI-U para US$ e IPCA para R$. Comparar valores nominais de décadas diferentes engana. Se o usuário preferir nominal, deixe sem `inflacao`.
3. **Escreva o `config.json`** na pasta de trabalho do usuário (não dentro da skill). Campos e exemplos em [references/configuracao.md](references/configuracao.md). Os textos vão em português, salvo pedido em contrário.
4. **Confira os números:** `PY VP resumo config.json`. Mostra período, ranking no primeiro e no último ponto, total, categorias sem ícone, rótulos cortados e avisos. Recalcule dois ou três desses valores direto do arquivo de origem, por um caminho independente, e explique cada aviso.
5. **Confira a imagem:** `PY VP preview config.json --saida preview` e abra `preview/folha.png`. Veja cabeçalho, rótulos, ícones (emojis parecidos ou ausentes) e cores de categorias vizinhas. Barras se cruzando no meio de uma troca de posição são normais.
6. **Confira sobreposições:** `PY VP conferir config.json` percorre todos os quadros. Se apontar problema, encurte rótulos (`rotulos`) ou textos do cabeçalho.
7. **Gere:** `PY VP render config.json saida/nome.mp4` (poucos minutos para um vídeo de 2 min; usa vários núcleos).
8. **Entregue** o MP4 e diga o que o vídeo assume: período, agregação, preços de referência e índice usado, o que foi excluído das barras (e se entra no total), períodos interpolados ou deixados de fora, e o que não foi possível verificar.

## Aparência

- Bandeiras: `"bandeiras": true` reconhece nomes de países em português, inglês e espanhol (nomes do Comex Stat incluídos).
- Outras categorias: um emoji por categoria em `icones`, ou logotipos/imagens fornecidos pelo usuário (caminho do arquivo). Sem ícones também funciona. Emojis coloridos dependem da fonte do sistema (presente no macOS).
- Mapa ao fundo (`mapa`) só faz sentido quando as categorias são países.
- Até 16 barras por padrão (máximo 20); com poucas categorias as barras ficam mais altas automaticamente.
- Cores são atribuídas sozinhas; fixe em `cores` quando houver cor convencional (partidos, marcas).

## Quando a configuração não basta

Para juntar arquivos, converter códigos em nomes, agrupar categorias ou tratar formatos incomuns, prepare antes um CSV longo (`periodo;categoria;valor`) com um script à parte e aponte o `config.json` para ele. Altere os scripts da skill só para recursos visuais novos, numa cópia na pasta do usuário.

Bandeiras (flag-icons, MIT), mapa (world-atlas, ISC) e fonte Roboto Condensed (SIL OFL) acompanham a skill, com as licenças em `assets/`. O índice CPI-U incluído vai até novembro de 2026; atualize com `scripts/atualizar_indice.py`.
