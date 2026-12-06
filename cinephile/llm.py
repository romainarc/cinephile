"""Client LLM , le seul endroit du projet qui appelle l'API d'OpenAI"""

import time

from openai import OpenAI

from cinephile import config

if not config.OPENAI_API_KEY:
    raise RuntimeError("OPENAI_API_KEY est vide : vérifie ton fichier .env")

# Le client est créé une seule fois, puis réutilisé pour tous les appels
_client = OpenAI(api_key=config.OPENAI_API_KEY)


def chat(messages, tools=None):
    """Envoie une conversation au LLM
    messages : liste de dicts {"role": "system"|"user"|"assistant", "content": "..."}
    tools    : (plus tard, pour l'agent) la liste des outils que le LLM peut appeler
    Renvoie la réponse ET ses coûts (tokens, latence), pour l'évaluation.
    """
    kwargs = {"model": config.LLM_MODEL, "messages": messages}
    if tools:
        kwargs["tools"] = tools

    start = time.perf_counter()                      # chrono : début
    response = _client.chat.completions.create(**kwargs)
    latency = time.perf_counter() - start            # chrono : fin

    message = response.choices[0].message
    usage = response.usage
    return {
        "content": message.content or "",
        "tool_calls": message.tool_calls or [],      # servira au niveau 2
        "prompt_tokens": usage.prompt_tokens,        # tokens envoyés
        "completion_tokens": usage.completion_tokens,  # tokens générés
        "total_tokens": usage.total_tokens,
        "latency_s": round(latency, 3),
    }