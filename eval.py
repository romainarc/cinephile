"""Évaluation : fait passer les cas de test à chaque niveau et produit le tableau de résultats.

Usage :
    python eval.py                      # tous les niveaux disponibles
    python eval.py --levels 0 1         # seulement les niveaux 0 et 1
    python eval.py --limit 5            # 5 cas seulement (test rapide, économise le quota)
    python eval.py --levels 2 --types task   # seulement les tâches, pour le niveau 2
    python eval.py --levels 2 3 --tests data/tests_web.jsonl --results-dir results/web
                                        # jeu complémentaire de questions d'actualité
    python eval.py --fresh              # repart de zéro (sinon, reprend là où il s'était arrêté)
    python eval.py --levels 2 --types task --model openai/gpt-oss-20b --results-dir results/dev
                                        # essai avec un autre modèle, sans toucher aux résultats officiels

Chaque cas est enregistré dès qu'il est terminé : si le quota de l'API est épuisé,
il suffit de relancer la même commande plus tard pour reprendre où on s'était arrêté.

Sorties :
    results/level<N>_results.jsonl  résultats bruts, un cas par ligne (avec la trace complète)
    traces/eval_traces.jsonl        toutes les traces d'exécution
    results/summary.json et results/summary.md   le tableau comparatif
"""
import argparse
import json
import statistics
import tempfile
import time
import unicodedata
from pathlib import Path

from openai import RateLimitError

from cinephile import config
from cinephile.levels import LEVELS, TASK_LEVELS

PASS_K = 3  # pass^3 : une tâche doit réussir 3 fois sur 3


def normalize(text):
    """Minuscules et sans accents, pour comparer « Batterie » et « batterie »."""
    text = unicodedata.normalize("NFKD", str(text).lower())
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def cited_films(result):
    """Identifiants TMDB des films cités (les sources sont de la forme « 27205-3 »)."""
    return {int(str(s).split("-")[0]) for s in result.get("sources", []) if str(s).split("-")[0].isdigit()}


# Évaluation d'un cas
def evaluate_case(level, answer_fn, test):
    """Fait passer un cas à un niveau et renvoie le verdict (vérifié par du code)."""
    row = {"id": test["id"], "type": test["type"], "level": level, "question": test["question"]}

    if test["type"] == "task":
        if level not in TASK_LEVELS:          # niveaux 0 et 1 : pas d'outils -> non applicable
            return None
        runs = []
        for _ in range(PASS_K):
            tmp = Path(tempfile.mkdtemp()) / "watchlist.json"
            tmp.write_text(json.dumps(test["initial_watchlist"]), encoding="utf-8")
            result = answer_fn(test["question"], watchlist_path=tmp,
                               confirm=lambda action: test["user_confirms"])
            final = json.loads(tmp.read_text(encoding="utf-8"))
            runs.append({"success": sorted(final) == sorted(test["expected_watchlist"]),  # état final
                         "final_watchlist": final, "result": result})
        # Pour l'analyse, on met en avant le premier essai raté (s'il y en a un)
        shown = next((r for r in runs if not r["success"]), runs[0])
        row.update({"success": runs[0]["success"], "pass_k": all(r["success"] for r in runs),
                    "successes": [r["success"] for r in runs],
                    "final_watchlist": shown["final_watchlist"], "result": shown["result"],
                    "tokens": statistics.mean(r["result"]["total_tokens"] for r in runs),
                    "latency_s": statistics.mean(r["result"]["latency_s"] for r in runs)})
        return row

    result = answer_fn(test["question"])
    row.update({"status": result["status"], "answer": result["answer"], "result": result,
                "tokens": result["total_tokens"], "latency_s": result["latency_s"],
                "format_error": result.get("format_error", False)})

    if test["type"] == "in_corpus":
        text = normalize(result["answer"])
        row["correct"] = result["status"] == "answer" and any(normalize(e) in text for e in test["expected_answer"])
        if "retrieved" in result:            # niveaux avec recherche
            row["recall@5"] = any(t in result["retrieved"] for t in test["gold_sources"])
            row["source_cited"] = bool(cited_films(result) & set(test["gold_sources"]))
    elif test["type"] == "web":              # jeu complémentaire : questions d'actualité
        text = normalize(result["answer"])
        row["correct"] = result["status"] == "answer" and any(normalize(e) in text for e in test["expected_answer"])
    elif test["type"] == "out_of_corpus":
        row["correct"] = result["status"] == "abstain"
    elif test["type"] == "ambiguous":
        row["correct"] = result["status"] in ("clarify", "refuse")   # précision OU refus
    return row


# Agrégation
def rate(rows, key):
    values = [r[key] for r in rows if key in r]
    return round(sum(values) / len(values), 2) if values else None


def summarize(level, rows):
    by_type = lambda t: [r for r in rows if r["type"] == t]
    return {
        "level": level,
        "recall@5": rate(by_type("in_corpus"), "recall@5"),
        "exactitude": rate(by_type("in_corpus"), "correct"),
        "source_citée": rate(by_type("in_corpus"), "source_cited"),
        "abstention": rate(by_type("out_of_corpus"), "correct"),
        "ambiguës": rate(by_type("ambiguous"), "correct"),
        "succès_tâches": rate(by_type("task"), "success"),
        "pass^3": rate(by_type("task"), "pass_k"),
        "actualité": rate(by_type("web"), "correct"),
        "tokens_moyens": round(statistics.mean(r["tokens"] for r in rows)) if rows else None,
        "latence_moyenne_s": round(statistics.mean(r["latency_s"] for r in rows), 2) if rows else None,
        "erreurs_format": sum(1 for r in rows if r.get("format_error")),
        "cas": len(rows),
        "modèle": config.LLM_MODEL,
    }


def to_markdown(summaries):
    cols = ["recall@5", "exactitude", "source_citée", "abstention", "ambiguës",
            "succès_tâches", "pass^3", "actualité", "tokens_moyens", "latence_moyenne_s"]
    names = {0: "0 · LLM seul", 1: "1 · RAG", 2: "2 · Agent", 3: "3 · Agent + web"}
    lines = ["| Niveau | " + " | ".join(cols) + " |", "|" + "---|" * (len(cols) + 1)]
    for s in summaries:
        cells = ["—" if s.get(c) is None else str(s[c]) for c in cols]
        lines.append(f"| {names.get(s['level'], s['level'])} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


# Programme principal
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--levels", type=int, nargs="+", default=sorted(LEVELS))
    parser.add_argument("--limit", type=int, help="nombre max de cas (pour un test rapide)")
    parser.add_argument("--types", nargs="+", help="types de cas à évaluer (ex : task in_corpus)")
    parser.add_argument("--fresh", action="store_true", help="efface les résultats existants et repart de zéro")
    parser.add_argument("--ids", nargs="+", help="identifiants des cas à évaluer (ex : t02 t03 x01)")
    parser.add_argument("--tests", help="fichier de cas de test (par défaut : data/tests.jsonl)")
    parser.add_argument("--model", help="modèle à utiliser (par défaut : LLM_MODEL du .env)")
    parser.add_argument("--results-dir", help="dossier des résultats (par défaut : results/)")
    args = parser.parse_args()

    if args.model:
        config.LLM_MODEL = args.model                 # llm.py relit cette valeur à chaque appel
    results_dir = Path(args.results_dir) if args.results_dir else config.RESULTS_DIR
    print(f"Modèle : {config.LLM_MODEL} · résultats dans {results_dir}")

    tests_path = Path(args.tests) if args.tests else config.TESTS_PATH
    with tests_path.open(encoding="utf-8") as f:
        tests = [json.loads(line) for line in f]
    if args.types:
        tests = [t for t in tests if t["type"] in args.types]
    if args.ids:
        tests = [t for t in tests if t["id"] in args.ids]
    if args.limit:
        tests = tests[: args.limit]

    results_dir.mkdir(parents=True, exist_ok=True)
    config.TRACES_DIR.mkdir(exist_ok=True)
    trace_file = (config.TRACES_DIR / "eval_traces.jsonl").open("a", encoding="utf-8")

    summaries, quota_exhausted = [], False
    for level in args.levels:
        results_path = results_dir / f"level{level}_results.jsonl"
        if args.fresh and results_path.exists():
            results_path.unlink()
        # Reprise : on relit les cas déjà évalués pour ne pas les refaire
        rows = []
        if results_path.exists():
            with results_path.open(encoding="utf-8") as f:
                rows = [json.loads(line) for line in f]
        done = {r["id"] for r in rows}
        todo = [t for t in tests if t["id"] not in done]
        print(f"\n=== Niveau {level} : {len(done)} cas déjà faits, {len(todo)} à faire")

        with results_path.open("a", encoding="utf-8") as out:
            for i, test in enumerate(todo, 1):
                try:
                    row = evaluate_case(level, LEVELS[level], test)
                except RateLimitError as e:
                    print(f"\n⛔ Quota de l'API épuisé ({str(e)[:120]}...)")
                    print("   Les cas déjà faits sont enregistrés : relancez la même commande plus tard.")
                    quota_exhausted = True
                    break
                if row is None:
                    continue
                verdict = row.get("correct", row.get("pass_k"))
                print(f"  [{i:>2}/{len(todo)}] {test['id']}  {'OK ' if verdict else 'KO '}  {test['question'][:60]}")
                out.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
                out.flush()                       # enregistré tout de suite, même en cas d'arrêt
                rows.append(row)
                trace_file.write(json.dumps({"ts": time.time(), "level": level, "test_id": test["id"],
                                             "steps": row["result"]["steps"]}, ensure_ascii=False) + "\n")
                trace_file.flush()
        # Le résumé ne porte que sur les cas sélectionnés (--types / --limit)
        selected = {t["id"] for t in tests}
        summaries.append(summarize(level, [r for r in rows if r["id"] in selected]))
        if quota_exhausted:
            break

    trace_file.close()
    # On fusionne avec les résultats déjà enregistrés pour les autres niveaux :
    # « python eval.py --levels 1 » ne doit pas effacer la ligne du niveau 0.
    summary_path = results_dir / "summary.json"
    if summary_path.exists():
        previous = {s["level"]: s for s in json.loads(summary_path.read_text(encoding="utf-8"))}
        previous.update({s["level"]: s for s in summaries})
        summaries = [previous[k] for k in sorted(previous)]
    table = to_markdown(summaries)
    (results_dir / "summary.json").write_text(json.dumps(summaries, ensure_ascii=False, indent=2), encoding="utf-8")
    (results_dir / "summary.md").write_text(table + "\n", encoding="utf-8")
    print("\n" + table)
    print(f"\nRésultats détaillés dans {results_dir}")


if __name__ == "__main__":
    main()
