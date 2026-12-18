"""Testes da busca na norma (src/norm_search.py).

Sem modelo: o modelo e o reranker são falsos. Rodar da raiz do projeto:
python -m pytest tests
"""

import numpy as np
import pandas as pd

from src.norm_search import (
    QUERY_PREFIX,
    RERANK_TOP,
    TOP_K,
    build_chroma,
    load_index,
    rerank_chunks,
    save_index,
    search_by_hand,
    search_chroma,
    search_norm,
)

# Embeddings e busca à mão


def test_busca_a_mao_ordena_pela_nota():
    vectors = np.array([[1.0, 0.0], [0.0, 1.0], [0.7, 0.7]])
    chunks = pd.DataFrame({"secao_id": ["a", "b", "c"]})
    top = search_by_hand(np.array([1.0, 0.0]), vectors, chunks, k=2)
    assert list(top["secao_id"]) == ["a", "c"]


# Índice gravado


def trechos_pequenos():
    """Três trechos com as etiquetas que o Chroma guarda, e um vetor de 3 números cada."""
    chunks = pd.DataFrame(
        {
            "trecho_id": ["t1", "t2", "t3"],
            "texto": ["matriz", "reservas", "poço"],
            "secao_id": ["II.A.5.d.viii", "II.A.5.d.ix(B)", "II.A.3.a"],
            "secoes": ["II.A.5.d.viii", "II.A.5.d.ix(B)", "II.A.3.a"],
            "fonte": ["Handbook Update 18"] * 3,
            "vigencia": ["2026-11-10"] * 3,
            "pagina": [384, 385, 215],
        }
    )
    vectors = np.array([[1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=np.float32)
    return chunks, vectors


def test_parquet_do_indice_volta_igual(tmp_path):
    chunks, vectors = trechos_pequenos()
    save_index(chunks, vectors, tmp_path / "indice.parquet")
    lidos, vetores_lidos = load_index(tmp_path / "indice.parquet")
    pd.testing.assert_frame_equal(lidos, chunks)
    assert np.array_equal(vetores_lidos, vectors)


# Chroma


def trechos_aleatorios(quantidade):
    """Trechos falsos em número suficiente para o Chroma gravar o mapa em disco."""
    ids = []
    for numero in range(quantidade):
        ids.append("t" + str(numero))
    chunks = pd.DataFrame(
        {
            "trecho_id": ids,
            "texto": ids,
            "secao_id": ids,
            "secoes": ids,
            "fonte": ["Handbook Update 18"] * quantidade,
            "vigencia": ["2026-11-10"] * quantidade,
            "pagina": [1] * quantidade,
        }
    )
    vectors = np.random.default_rng(0).random((quantidade, 3)).astype(np.float32)
    return chunks, vectors


def test_recriar_o_chroma_em_outra_execucao_deixa_uma_pasta_de_mapa(tmp_path):
    from chromadb.api.client import SharedSystemClient

    chunks, vectors = trechos_aleatorios(300)
    build_chroma(chunks, vectors, tmp_path / "chroma")
    # Esquece o Chroma aberto, como acontece quando o notebook roda de novo.
    SharedSystemClient.clear_system_cache()
    colecao = build_chroma(chunks, vectors, tmp_path / "chroma")
    pastas = []
    for item in (tmp_path / "chroma").iterdir():
        if item.is_dir():
            pastas.append(item.name)
    assert len(pastas) == 1
    resultado = search_chroma(colecao, vectors[5], k=1)
    assert list(resultado["trecho_id"]) == ["t5"]


# Reranking


class RerankerFalso:
    """Dá como nota o tamanho do trecho, para o teste saber a ordem esperada."""

    def predict(self, pairs, show_progress_bar=False):
        scores = []
        for _, text in pairs:
            scores.append(len(text))
        return scores


def test_rerank_ordena_pela_nota_do_reranker():
    chunks = pd.DataFrame(
        {"trecho_id": ["t1", "t2", "t3"], "texto": ["ab", "abcd", "a"]}
    )
    result = rerank_chunks(RerankerFalso(), "pergunta", chunks)
    assert list(result["trecho_id"]) == ["t2", "t1", "t3"]
    assert list(result["nota_reranker"]) == [4, 2, 1]


# Busca oficial


class ModeloFalso:
    """Guarda o texto que recebeu e devolve sempre o mesmo vetor."""

    def __init__(self):
        self.textos = []

    def encode(self, texts, normalize_embeddings=True, show_progress_bar=False):
        self.textos.extend(texts)
        return np.array([[1, 0, 0]], dtype=np.float32)


class RerankerQueAnota(RerankerFalso):
    """Mesma nota do RerankerFalso, guardando os pares que recebeu."""

    def __init__(self):
        self.pares = []

    def predict(self, pairs, show_progress_bar=False):
        self.pares.extend(pairs)
        return super().predict(pairs, show_progress_bar)


def test_busca_oficial_usa_prefixo_le_vinte_e_entrega_cinco(tmp_path):
    chunks, vectors = trechos_aleatorios(30)
    colecao = build_chroma(chunks, vectors, tmp_path / "chroma")
    modelo = ModeloFalso()
    reranker = RerankerQueAnota()

    resultado = search_norm("pergunta curta", colecao, modelo, reranker)

    # A pergunta vira vetor com o prefixo do bge.
    assert modelo.textos == [QUERY_PREFIX + "pergunta curta"]
    # O reranker relê RERANK_TOP trechos, com a pergunta sem o prefixo.
    assert len(reranker.pares) == RERANK_TOP
    for pergunta, _ in reranker.pares:
        assert pergunta == "pergunta curta"
    # Saem TOP_K trechos, na ordem da nota do reranker.
    assert len(resultado) == TOP_K
    notas = list(resultado["nota_reranker"])
    assert notas == sorted(notas, reverse=True)
