"""Niveau 1 : RAG. On cherche les passages utiles dans le corpus Wikipédia,
puis le LLM répond UNIQUEMENT à partir de ces passages, en citant ses sources.
S'ils ne contiennent pas la réponse, il doit s'abstenir."""
import time

from cinephile.levels.common import RESPONSE_FORMAT, llm_step, make_result, parse_answer
from cinephile.llm import chat
from cinephile.retriever import get_retriever

TOP_K = 5

SYSTEM_PROMPT = f"""Tu es Cinéphile, un assistant spécialisé dans le cinéma.
Tu réponds UNIQUEMENT à partir des passages fournis, jamais de mémoire.

Règles :
- Chaque information de ta réponse doit venir d'un passage : cite l'identifiant
  de chaque passage utilisé (ex : "27205-3") dans "sources".
- Si les passages ne contiennent pas la réponse, abstiens-toi (statut "abstain"),
  même si tu crois connaître la réponse.
- Si la demande est ambiguë (plusieurs films possibles, film non précisé),
  pose une question de précision (statut "clarify").
- Si la demande n'a rien à voir avec le cinéma, refuse poliment (statut "refuse").
- Tu ne peux PAS consulter ni modifier la liste « à voir » de l'utilisateur :
  si on te le demande, explique-le avec le statut "refuse".

{RESPONSE_FORMAT}"""


def format_passages(passages):
    """Présente les passages au LLM, chacun précédé de son identifiant."""
    return "\n\n".join(f"[{p['chunk_id']}] {p['text']}" for p in passages)


def answer(question, **kwargs):
    # 1. Recherche des passages (le « R » de RAG)
    retriever = get_retriever()          # chargement (une seule fois), hors chronomètre
    start = time.perf_counter()
    passages = retriever.search(question, k=TOP_K)
    retrieval_step = {
        "type": "retrieval",
        "query": question,
        "results": [p["chunk_id"] for p in passages],
        "latency_s": round(time.perf_counter() - start, 3),
    }

    # 2. Génération de la réponse à partir des passages (le « G »)
    user_message = f"Passages :\n\n{format_passages(passages)}\n\nQuestion : {question}"
    result = chat([
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_message},
    ])
    parsed = parse_answer(result["content"])

    # 3. Vérification des citations par le code : on ne garde que les sources
    #    qui font vraiment partie des passages fournis (fidélité aux sources)
    by_id = {p["chunk_id"]: p for p in passages}
    cited = [str(s) for s in parsed["sources"]]
    parsed["sources"] = [s for s in cited if s in by_id]
    parsed["invalid_sources"] = [s for s in cited if s not in by_id]
    parsed["sources_detail"] = [{"id": s, "title": by_id[s]["title"], "url": by_id[s]["url"]}
                                for s in parsed["sources"]]
    parsed["retrieved"] = [p["tmdb_id"] for p in passages]   # pour le Recall@5 dans eval.py

    return make_result(1, parsed, [retrieval_step, llm_step(result)])
