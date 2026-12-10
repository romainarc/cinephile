"""Client LLM : le seul endroit du projet qui appelle l'API du modèle de langage."""
import time

from openai import OpenAI

from cinephile import config

if not config.OPENAI_API_KEY:
    raise RuntimeError("OPENAI_API_KEY est vide : vérifie ton fichier .env")

# base_url vide -> API OpenAI (gpt-6-luna) ; sinon une API compatible (Groq...)
_client = OpenAI(api_key=config.OPENAI_API_KEY, base_url=config.LLM_BASE_URL or None)


def chat(messages, tools=None):
    """Envoie une conversation au LLM et renvoie la réponse ET ses coûts.

    messages : liste de dicts {"role": "system"|"user"|"assistant"|"tool", "content": "..."}
    tools    : (niveau 2) la liste des outils que le LLM peut appeler
    """
    kwargs = {"model": config.LLM_MODEL, "messages": messages}
    if tools:
        kwargs["tools"] = tools

    start = time.perf_counter()
    response = _client.chat.completions.create(**kwargs)
    latency = time.perf_counter() - start

    message = response.choices[0].message
    usage = response.usage
    return {
        "content": message.content or "",
        "tool_calls": message.tool_calls or [],
        "message": message,                          # message complet (utile à l'agent)
        "prompt_tokens": usage.prompt_tokens,
        "completion_tokens": usage.completion_tokens,
        "total_tokens": usage.total_tokens,
        "latency_s": round(latency, 3),
    }
