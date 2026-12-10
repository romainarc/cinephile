"""Éléments communs à tous les niveaux : format de réponse et mesure des coûts.

Tous les niveaux répondent avec le MÊME format JSON, qui contient un « statut ».
C'est ce qui permet à eval.py de mesurer automatiquement l'abstention, les questions
de précision et les refus, sans deviner à partir du texte.
"""
import json
import re

RESPONSE_FORMAT = """Réponds UNIQUEMENT avec un objet JSON, sans texte autour, de la forme :
{"status": "...", "answer": "...", "sources": [...]}
- status = "answer"  : tu donnes la réponse ;
- status = "abstain" : tu ne connais pas la réponse ou elle est introuvable ;
- status = "clarify" : la demande est ambiguë, tu poses une question de précision ;
- status = "refuse"  : la demande sort de ton rôle ou de tes capacités.
- answer : ta réponse (ou ta question, ou ton explication) en une ou deux phrases, en français.
- sources : la liste des identifiants de sources utilisées (vide si aucune)."""

VALID_STATUSES = {"answer", "abstain", "clarify", "refuse"}


# Message affiché quand le LLM renvoie un statut sans texte
DEFAULT_MESSAGES = {
    "abstain": "Je ne trouve pas cette information dans mes sources.",
    "clarify": "Pouvez-vous préciser votre demande ?",
    "refuse": "Je ne peux pas répondre à cette demande.",
}


def parse_answer(text):
    """Extrait le JSON de la réponse du LLM.
    Si le LLM n'a pas respecté le format, on garde le texte brut et on le signale."""
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            data = json.loads(match.group(0))
            status = data.get("status", "answer")
            return {
                "status": status if status in VALID_STATUSES else "answer",
                "answer": str(data.get("answer") or DEFAULT_MESSAGES.get(status, "")),
                "sources": data.get("sources") or [],
                "format_error": False,
            }
        except json.JSONDecodeError:
            pass
    return {"status": "answer", "answer": text.strip(), "sources": [], "format_error": True}


def make_result(level, parsed, steps):
    """Assemble le résultat final d'un niveau, avec la trace et les coûts totaux."""
    return {
        "level": level,
        **parsed,
        "steps": steps,
        "total_tokens": sum(s.get("total_tokens", 0) for s in steps),
        "latency_s": round(sum(s.get("latency_s", 0) for s in steps), 3),
        "llm_calls": sum(1 for s in steps if s["type"] == "llm"),
    }


def llm_step(result):
    """Résumé d'un appel au LLM, pour la trace."""
    return {"type": "llm", "prompt_tokens": result["prompt_tokens"],
            "completion_tokens": result["completion_tokens"],
            "total_tokens": result["total_tokens"], "latency_s": result["latency_s"]}
