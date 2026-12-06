"""Mesure la qualité de la recherche (Recall@5 et MRR) sur les questions in_corpus.
Compare 3 méthodes : BM25 (mots-clés), dense (embeddings) et hybride (fusion des deux).
Ces chiffres justifient le choix de la méthode dans le rapport"""

import json
from cinephile import config
from cinephile.retriever import get_retriever

K = 5
MODES = ["bm25", "dense", "hybrid"]

def main():
    with config.TESTS_PATH.open(encoding="utf-8") as f:
        tests = [json.loads(line) for line in f]
    tests = [t for t in tests if t["type"] == "in_corpus"]
    retriever = get_retriever()

    summary, failures = {}, {}
    for mode in MODES:
        hits, reciprocal_ranks, failures[mode] = 0, 0.0, []
        for t in tests:
            results = retriever.search(t["question"], k=K, mode=mode)
            found_ids = [r["tmdb_id"] for r in results]
            # rang du premier passage qui vient du bon film (None si absent du top 5)
            rank = next((r for r, tid in enumerate(found_ids, 1) if tid in t["gold_sources"]), None)
            if rank:
                hits += 1
                reciprocal_ranks += 1 / rank
            else:
                failures[mode].append({"id": t["id"], "question": t["question"],
                                       "found": [r["title"] for r in results]})
        summary[mode] = {"recall@5": round(hits / len(tests), 3),
                         "mrr": round(reciprocal_ranks / len(tests), 3)}
        print(f"{mode:<7} Recall@{K} = {summary[mode]['recall@5']:.2f}   MRR = {summary[mode]['mrr']:.2f}")

    out = config.RESULTS_DIR / "retrieval.json"
    out.write_text(json.dumps({"summary": summary, "failures": failures},
                              ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nDétail (dont les échecs) enregistré dans {out}")
    for f in failures["hybrid"]:
        print(f"  Échec hybride {f['id']} : {f['question']}  ->  {f['found']}")

if __name__ == "__main__":
    main()
