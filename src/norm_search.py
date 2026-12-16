"""Busca na norma: embeddings, índice gravado, Chroma, reranker e a busca oficial.

É o arquivo que o agente usa a cada pedido. A configuração da busca oficial foi decidida
e medida no notebook 03 (seções 6 e 7) e fica nas constantes abaixo.
"""

import numpy as np
import pandas as pd

MODEL_NAME = "BAAI/bge-large-en-v1.5"
MAX_TOKENS = 512
# Frase que o autor do bge recomenda antes da pergunta (nunca antes dos trechos).
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

# Busca oficial decidida no notebook 03 (seções 6 e 7): o Chroma traz os RERANK_TOP
# trechos mais próximos, o reranker reordena e a busca devolve os TOP_K primeiros.
RERANKER_NAME = "BAAI/bge-reranker-base"
RERANK_TOP = 20
TOP_K = 5
SEARCH_EF = 200


# Embeddings e busca à mão


def load_model(model_name: str = MODEL_NAME):
    """Modelo de embedding local (baixa uma vez e fica no cache do Hugging Face)."""
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(model_name)


def embed_texts(texts: list[str], model) -> np.ndarray:
    """Vetores normalizados dos trechos (o cosseno vira multiplicar e somar)."""
    vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
    return np.asarray(vectors, dtype=np.float32)


def embed_query(question: str, model) -> np.ndarray:
    """Vetor normalizado da pergunta, com a frase recomendada pelo autor do modelo."""
    vector = model.encode([QUERY_PREFIX + question], normalize_embeddings=True)
    return np.asarray(vector[0], dtype=np.float32)


def search_by_hand(
    query_vector: np.ndarray, vectors: np.ndarray, chunks: pd.DataFrame, k: int = TOP_K
) -> pd.DataFrame:
    """Os k trechos mais parecidos com a pergunta: nota de cada um, ordena, pega k."""
    scores = []
    for chunk_vector in vectors:
        score = float(np.dot(query_vector, chunk_vector))
        scores.append(score)
    result = chunks.copy()
    result["nota"] = scores
    result = result.sort_values("nota", ascending=False).head(k)
    return result.reset_index(drop=True)


# Índice gravado


def save_index(chunks: pd.DataFrame, vectors: np.ndarray, path) -> pd.DataFrame:
    """Grava os trechos com etiquetas e o vetor de cada um num parquet."""
    table = chunks.reset_index(drop=True).copy()
    vector_lists = []
    for vector in vectors:
        vector_lists.append(vector.tolist())
    table["vetor"] = vector_lists
    table.to_parquet(path, index=False)
    return table


def load_index(path) -> tuple[pd.DataFrame, np.ndarray]:
    """Lê o parquet do índice e devolve os trechos e a matriz de vetores separados."""
    table = pd.read_parquet(path)
    vector_lists = []
    for vector in table["vetor"]:
        vector_lists.append(list(vector))
    vectors = np.array(vector_lists, dtype=np.float32)
    chunks = table.drop(columns=["vetor"])
    return chunks, vectors


# Chroma


def open_chroma_client(path):
    """Cliente do Chroma gravado em disco na pasta dada, sem telemetria."""
    import logging

    import chromadb
    from chromadb.config import Settings

    # O chromadb 0.5.3 tenta mandar telemetria mesmo desligada e imprime erro inofensivo.
    logging.getLogger("chromadb.telemetry.product.posthog").setLevel(logging.CRITICAL)
    settings = Settings(anonymized_telemetry=False)
    client = chromadb.PersistentClient(path=str(path), settings=settings)
    return client


def build_chroma(
    chunks: pd.DataFrame,
    vectors: np.ndarray,
    path,
    name: str = "handbook",
    search_ef: int | None = None,
):
    """Cria (ou recria) a coleção no Chroma com texto, vetor e etiquetas de cada trecho.

    search_ef é quantos candidatos o atalho de busca do Chroma (HNSW) examina; sem ele,
    vale o padrão do Chroma.
    """
    client = open_chroma_client(path)
    existing = []
    for collection in client.list_collections():
        existing.append(collection.name)
    if name in existing:
        client.delete_collection(name)
    settings_hnsw = {"hnsw:space": "cosine"}
    if search_ef is not None:
        settings_hnsw["hnsw:search_ef"] = search_ef
    collection = client.create_collection(name=name, metadata=settings_hnsw)

    metadatas = []
    for _, row in chunks.iterrows():
        metadatas.append(
            {
                "secao_id": row["secao_id"],
                "secoes": row["secoes"],
                "fonte": row["fonte"],
                "vigencia": row["vigencia"],
                "pagina": int(row["pagina"]),
            }
        )
    collection.add(
        ids=list(chunks["trecho_id"]),
        embeddings=vectors.tolist(),
        documents=list(chunks["texto"]),
        metadatas=metadatas,
    )
    remove_orphan_maps(path)
    return collection


def remove_orphan_maps(path) -> list[str]:
    """Apaga as pastas de mapa (HNSW) que o Chroma deixa para trás ao apagar uma coleção.

    O chromadb 0.5.3 apaga a coleção do banco, mas não a pasta do mapa dela. Fica só a
    pasta cujo nome está na tabela de segmentos do banco.
    """
    import shutil
    import sqlite3
    from pathlib import Path

    folder = Path(path)
    connection = sqlite3.connect(folder / "chroma.sqlite3")
    in_use = set()
    for row in connection.execute("SELECT id FROM segments"):
        in_use.add(row[0])
    connection.close()

    removed = []
    for item in sorted(folder.iterdir()):
        if item.is_dir() and item.name not in in_use:
            shutil.rmtree(item)
            removed.append(item.name)
    return removed


def load_chroma(path, name: str = "handbook"):
    """Abre a coleção já gravada no Chroma, sem recriar."""
    client = open_chroma_client(path)
    return client.get_collection(name)


def search_chroma(collection, query_vector: np.ndarray, k: int = TOP_K) -> pd.DataFrame:
    """Os k trechos que o Chroma devolve para a pergunta, com as etiquetas."""
    answer = collection.query(query_embeddings=[query_vector.tolist()], n_results=k)
    rows = []
    for position in range(len(answer["ids"][0])):
        metadata = answer["metadatas"][0][position]
        rows.append(
            {
                "trecho_id": answer["ids"][0][position],
                "secao_id": metadata["secao_id"],
                "secoes": metadata["secoes"],
                "texto": answer["documents"][0][position],
                "fonte": metadata["fonte"],
                "vigencia": metadata["vigencia"],
                "pagina": metadata["pagina"],
                "distancia": answer["distances"][0][position],
            }
        )
    return pd.DataFrame(rows)


# Reranking


def load_reranker(reranker_name: str = RERANKER_NAME):
    """Reranker da busca oficial, com o mesmo limite de texto usado no notebook 03."""
    from sentence_transformers import CrossEncoder

    reranker = CrossEncoder(reranker_name, max_length=MAX_TOKENS)
    return reranker


def rerank_chunks(reranker, question: str, chunks: pd.DataFrame) -> pd.DataFrame:
    """Reordena os trechos pela nota do reranker, que lê a pergunta junto com cada um."""
    pairs = []
    for text in chunks["texto"]:
        pairs.append([question, text])
    scores = reranker.predict(pairs, show_progress_bar=False)
    result = chunks.copy()
    result["nota_reranker"] = list(scores)
    result = result.sort_values("nota_reranker", ascending=False)
    return result.reset_index(drop=True)


# Busca oficial


def search_norm(question: str, collection, model, reranker) -> pd.DataFrame:
    """Busca oficial: o Chroma traz RERANK_TOP trechos, o reranker reordena, ficam TOP_K.

    O modelo, o reranker e a coleção são carregados uma vez fora e reaproveitados a
    cada pergunta.
    """
    query_vector = embed_query(question, model)
    candidates = search_chroma(collection, query_vector, k=RERANK_TOP)
    reordered = rerank_chunks(reranker, question, candidates)
    best = reordered.head(TOP_K)
    return best
