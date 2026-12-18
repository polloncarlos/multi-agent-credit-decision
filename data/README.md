# Dados

Os notebooks leem os arquivos desta pasta (os parquet, os PDFs do Handbook e os CSV da prova
da busca), então não é preciso baixar nenhum dado para rodá-los. Os CSV originais do HMDA e
da NSMO passam do limite de tamanho do GitHub e ficam fora do repositório.
Cada parquet guarda todas as linhas do CSV de origem, só com as colunas que o projeto usa.

## HMDA (Home Mortgage Disclosure Act)

- Arquivo: `raw/hmda/hmda_2025_fha.parquet` (2.062.934 pedidos, 19 colunas, 14,3 MB).
- Fonte: base pública da CFPB (Consumer Financial Protection Bureau), ano 2025, Estados
  Unidos inteiro, só pedidos FHA (Federal Housing Administration), pela API do HMDA Data
  Browser. Baixada em 29/09/2026.
- CSV original: `hmda_2025_fha.csv`, 768,2 MB, SHA-256
  `cc94236a94f960bbd8a5a5b0710500719252f18af550d0d38fe7c9d01a21e717`.
- Licença: a CFPB declara de domínio público a informação que produz. É proibido tentar
  identificar pessoas a partir do dado.

Para refazer a partir da fonte, rodar da raiz do projeto `python -m src.download_hmda` e
depois `python -m src.raw_parquet`. A CFPB pode revisar a base depois de publicada, e o
SHA-256 acima permite conferir se o CSV baixado é o mesmo usado aqui.

## NSMO (National Survey of Mortgage Originations)

- Arquivo: `raw/nsmo/nsmo_v70_1324_puf.parquet` (62.359 financiamentos, 19 colunas,
  0,9 MB).
- Fonte: Public Use File versão 70 da NSMO, publicado pela FHFA (Federal Housing Finance
  Agency) e pela CFPB em fhfa.gov/data/nsmo/puf. O download exige aceitar os termos de uso
  no site, por isso não há script para ele. Baixado em 29/09/2026.
- CSV original: `nsmo_v70_1324_puf.csv`, 167,3 MB, SHA-256
  `fc3a4038510c921bfdae53aeb3960767e331c38276c9bd226b0d8a0375e96cab`.
- Termos de uso: `raw/nsmo/nsmo_terms_of_service.pdf`. Os termos permitem redistribuir o
  dado desde que essa cópia vá junto, proíbem reidentificar pessoas e exigem o aviso abaixo.

O parquet é um recorte de colunas feito para este projeto e não é um arquivo oficial da
FHFA. Para refazê-lo, salvar o CSV e os termos em `raw/nsmo/` (ou na pasta indicada em
`LARGE_DATA_DIR` no `.env`) e rodar `python -m src.raw_parquet`.

> The opinions and analyses contained herein are solely of the users/authors of any data
> analyses or papers, and the FHFA cannot and does not attest to nor vouch for the quality,
> accuracy, or timeliness of the data, or analyses derived from these data after the data
> has been retrieved from FHFA.gov.

## HUD Handbook 4000.1

- Arquivos: `raw/handbook/40001-hsgh-Update-18.pdf` e o glossário da mesma versão,
  `raw/handbook/40001-hsgh-Update-18-Glossary.pdf`.
- Fonte: Update 18 do Handbook 4000.1 do HUD (Department of Housing and Urban
  Development), publicada em 12/08/2026 e baixada à mão do site do HUD.
- Licença: domínio público.

## Arquivos preparados (`processed/`)

Gerados pelos notebooks `02_data_preparation.ipynb` e `03_norm_index.ipynb` a partir dos
arquivos de `raw/`.

- `hmda_casos.parquet`: os 938.903 pedidos do HMDA que ficam na avaliação, com as
  marcações e a resposta esperada pela norma.
- `nsmo_casos.parquet`: os 718 financiamentos FHA da NSMO com DTI de 44% a 50%.
- `conjuntos_fixos.parquet`: os 44 casos separados para regressão de prompt, demo e
  checagem à parte (38 do HMDA e 6 da NSMO).
- `norma_trechos.parquet` (notebook 03): os 990 trechos do índice da norma, com as
  etiquetas e o vetor de cada um, de onde o Chroma é remontado.

## Prova da busca na norma (notebook 03)

- `perguntas_busca.csv`: as 80 perguntas da prova, escritas em dois lotes de 40 e
  revisadas contra o PDF. Cada uma vem em dois estilos (curta e descritiva), com a seção do
  Handbook que a responde (seções 6.1 e 6.2).
- `rerank_ajuste.csv`: em que posição a seção certa apareceu em cada configuração de
  reranking, nas 40 perguntas de ajuste (seção 6.6).
- `rerank_tempo.csv`: quantos segundos cada reranker leva para reordenar 20 trechos, na
  placa de vídeo e no processador (seção 6.6).
- `busca_finais.csv`: a rodada única nas 40 perguntas finais, com a posição da seção certa
  e os 5 trechos trazidos por cada versão da busca (seção 7.2). É dele que sai o 37 de 40.

Os três arquivos de resultado foram gravados por scripts rodados uma vez, fora do notebook,
para que ele não precise carregar os modelos de reranking a cada execução. O notebook só lê
esses arquivos.

## Aviso

Este projeto é de portfólio e não serve para decisão real de crédito.
