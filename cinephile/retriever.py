"""Moteur de recherche du RAG : découpage, embeddings (dense), BM25 et fusion hybride."""
import json
import re
import unicodedata
from functools import lru_cache

import numpy as np
from rank_bm25 import BM25Okapi

from cinephile import config

INDEX_DIR = config.DATA_DIR / "index"
CHUNKS_PATH = INDEX_DIR / "chunks.jsonl"
EMB_PATH = INDEX_DIR / "embeddings.npy"

EMBED_MODEL = "intfloat/multilingual-e5-small"  # petit modèle multilingue, tourne sur CPU
CHUNK_CHARS = 1000                              # taille cible d'un passage (~200 mots)
HEADING = re.compile(r"^=+\s*(.+?)\s*=+$")      # titres de section Wikipédia : == Synopsis ==
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")     # fin de phrase


# ---------------------------------------------------------------- Découpage
def load_documents():
    """Charge les 348 articles de data/corpus/."""
    paths = sorted((config.DATA_DIR / "corpus").glob("*.json"))
    return [json.loads(p.read_text(encoding="utf-8")) for p in paths]


def chunk_document(doc):
    """Découpe un article en passages de ~CHUNK_CHARS caractères, section par section.

    Chaque passage commence par « Titre (année) — Section » : ainsi, un passage
    isolé garde son contexte (sinon « Il incarne le Joker » ne dit pas de quel film il s'agit).
    """
    header = f"{doc['title']} ({doc['year']})"
    chunks, section, buffer = [], "Introduction", ""

    def flush():
        nonlocal buffer
        if buffer.strip():
            chunks.append({
                "chunk_id": f"{doc['tmdb_id']}-{len(chunks)}",
                "tmdb_id": doc["tmdb_id"],
                "title": doc["title"],
                "section": section,
                "url": doc["url"],
                "text": f"{header} — {section}\n{buffer.strip()}",
            })
        buffer = ""

    for line in doc["text"].splitlines():
        line = line.strip()
        if not line:
            continue
        heading = HEADING.match(line)
        if heading:                      # nouvelle section : on ferme le passage en cours
            flush()
            section = heading.group(1)
            continue
        # Un paragraphe trop long est découpé en phrases, pour respecter la taille cible
        pieces = SENTENCE_END.split(line) if len(line) > CHUNK_CHARS else [line]
        for piece in pieces:
            if len(buffer) + len(piece) > CHUNK_CHARS:
                flush()
            buffer += piece + " "
        buffer += "\n"
    flush()
    return chunks


# ---------------------------------------------------------------- Embeddings
@lru_cache(maxsize=1)
def get_model():
    """Charge le modèle d'embeddings une seule fois (c'est lent : quelques secondes)."""
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(EMBED_MODEL)


def embed(texts, kind):
    """Transforme des textes en vecteurs. Les modèles e5 attendent un préfixe
    « query: » pour les questions et « passage: » pour les documents."""
    prefix = "query: " if kind == "query" else "passage: "
    return get_model().encode(
        [prefix + t for t in texts],
        normalize_embeddings=True,          # vecteurs de longueur 1 -> produit scalaire = cosinus
        batch_size=32,
        show_progress_bar=(kind == "passage"),
    )


def build_index():
    """Découpe tout le corpus, calcule les embeddings et les enregistre dans data/index/."""
    docs = load_documents()
    chunks = [c for doc in docs for c in chunk_document(doc)]
    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    with CHUNKS_PATH.open("w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    vectors = embed([c["text"] for c in chunks], "passage")
    np.save(EMB_PATH, np.asarray(vectors, dtype=np.float32))
    return len(docs), len(chunks)


# ---------------------------------------------------------------- Recherche
def tokenize(text):
    """Découpage en mots pour BM25 : minuscules, sans accents, lettres et chiffres."""
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.findall(r"[a-z0-9]+", text)


def reciprocal_rank_fusion(rankings, k=60):
    """Fusionne plusieurs classements : chaque passage marque 1/(k + rang) dans chacun.
    Un passage bien classé par les DEUX méthodes remonte en tête."""
    scores = {}
    for ranking in rankings:
        for rank, idx in enumerate(ranking, start=1):
            scores[idx] = scores.get(idx, 0.0) + 1.0 / (k + rank)
    return sorted(scores, key=scores.get, reverse=True)


class Retriever:
    def __init__(self):
        with CHUNKS_PATH.open(encoding="utf-8") as f:
            self.chunks = [json.loads(line) for line in f]
        self.vectors = np.load(EMB_PATH)
        self._bm25 = None
        get_model()  # charge le modèle d'embeddings dès le départ, une seule fois

    @property
    def bm25(self):
        """Index BM25, construit seulement si on s'en sert (modes bm25 ou hybrid)."""
        if self._bm25 is None:
            self._bm25 = BM25Okapi([tokenize(c["text"]) for c in self.chunks])
        return self._bm25

    def dense_ranking(self, query):
        """Recherche par le sens : similarité cosinus entre la question et chaque passage."""
        scores = self.vectors @ embed([query], "query")[0]
        return list(np.argsort(-scores))

    def bm25_ranking(self, query):
        """Recherche par mots-clés : efficace sur les noms propres (Nolan, Montmartre...)."""
        scores = self.bm25.get_scores(tokenize(query))
        return list(np.argsort(-scores))

    def search(self, query, k=5, mode="dense"):
        """Renvoie les k meilleurs passages. mode = "dense", "bm25" ou "hybrid"."""
        if mode == "dense":
            order = self.dense_ranking(query)
        elif mode == "bm25":
            order = self.bm25_ranking(query)
        else:
            order = reciprocal_rank_fusion(
                [self.dense_ranking(query)[:50], self.bm25_ranking(query)[:50]]
            )
        return [{**self.chunks[i], "rank": r} for r, i in enumerate(order[:k], start=1)]


@lru_cache(maxsize=1)
def get_retriever():
    """Un seul Retriever pour tout le programme (le charger prend quelques secondes)."""
    return Retriever()
