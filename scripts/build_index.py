"""Construit l'index du RAG : découpe le corpus en passages et calcule leurs embeddings"""

import time
from cinephile.retriever import build_index

start = time.perf_counter()
n_docs, n_chunks = build_index()
print(f"{n_docs} documents -> {n_chunks} passages indexés en {time.perf_counter() - start:.0f} s")
