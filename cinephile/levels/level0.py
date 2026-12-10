"""Niveau 0 : le LLM seul, avec un prompt soigné, sans documents ni outils.
C'est la référence à battre : il ne peut s'appuyer que sur ce qu'il a appris."""
from cinephile.levels.common import RESPONSE_FORMAT, llm_step, make_result, parse_answer
from cinephile.llm import chat

SYSTEM_PROMPT = f"""Tu es Cinéphile, un assistant spécialisé dans le cinéma.

Règles :
- Réponds de façon courte et précise.
- Si tu n'es pas sûr de la réponse, abstiens-toi plutôt que d'inventer.
- Si la demande est ambiguë (plusieurs films possibles, film non précisé), pose une question de précision.
- Si la demande n'a rien à voir avec le cinéma, refuse poliment.
- Tu n'as accès à aucun outil : tu ne peux PAS consulter ni modifier la liste « à voir »
  de l'utilisateur. Si on te le demande, explique-le avec le statut "refuse".

{RESPONSE_FORMAT}"""


def answer(question, **kwargs):
    result = chat([
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ])
    return make_result(0, parse_answer(result["content"]), [llm_step(result)])
