"""Niveau 2 : agent outillé. Boucle écrite SANS framework (c'est le composant exigé par le sujet).

Principe (boucle « ReAct ») :
  1. on envoie la conversation + la liste des outils au LLM ;
  2. s'il demande un outil, le CODE l'exécute (après confirmation si l'outil écrit)
     et renvoie le résultat au LLM ;
  3. on recommence, jusqu'à ce que le LLM donne sa réponse finale
     ou qu'une limite (étapes, tokens) soit atteinte.
"""
import json
import time
from pathlib import Path

from openai import BadRequestError

from cinephile.levels.common import RESPONSE_FORMAT, llm_step, make_result, parse_answer
from cinephile.llm import chat
from cinephile.retriever import get_retriever
from cinephile.tools import TOOLS, Watchlist, run_tool, tool_schemas

MAX_STEPS = 8              # nombre maximal d'appels au LLM (boucle bornée)
MAX_TOKENS = 30000         # budget total de tokens pour une demande
MAX_TOOL_CHARS = 4000      # garde-fou : les outils renvoient déjà des résultats courts

SYSTEM_PROMPT = f"""Tu es Cinéphile, un assistant cinéma qui peut utiliser des outils.

Outils :
- search_corpus : articles Wikipédia des films (synopsis, distribution...). Pour toute
  question sur le contenu d'un film, utilise-le et cite les identifiants des passages
  (ex : "27205-3") dans "sources".
- search_movies : trouve un film sur TMDB et son tmdb_id. Utilise-le TOUJOURS avant de
  modifier la liste, pour obtenir le bon tmdb_id.
- discover_movies : recommandations par genre, période, note.
- get_watchlist / update_watchlist : lire / modifier la liste « à voir ».

Règles :
- Pour une tâche en plusieurs étapes, réalise TOUTES les étapes demandées.
- La confirmation de l'utilisateur est demandée automatiquement par le système quand tu
  appelles update_watchlist : appelle simplement l'outil. Si l'action est refusée, ne
  réessaie pas et indique-le dans ta réponse.
- Ambiguïté : si UN SEUL résultat correspond clairement à la demande (titre unique, ou année
  ou indice fourni par l'utilisateur qui désigne un seul film), agis directement, sans demander.
  Ne choisis JAMAIS toi-même entre plusieurs films qui portent le même titre.
  Ne pose une question de précision (statut "clarify") que si plusieurs films correspondent
  aussi bien l'un que l'autre (ex : « King Kong » ou « Les Misérables » sans année) ou si le film n'est pas précisé.
- Pour RETIRER un film, appelle d'abord get_watchlist : si un seul film de la liste correspond
  au titre demandé, c'est celui-là, retire-le sans demander de précision.
- N'affirme JAMAIS avoir ajouté ou retiré un film si tu n'as pas appelé update_watchlist et reçu
  "status": "ok" pour ce film.
- Si un outil renvoie une erreur, corrige ta demande (ex : cherche le bon tmdb_id).
- Si l'information est introuvable, abstiens-toi. Si la demande n'a rien à voir avec le
  cinéma, refuse poliment.

Quand tu as terminé, donne ta réponse finale dans un message texte normal.
N'appelle JAMAIS d'outil nommé « json » : le JSON de réponse s'écrit directement dans ton message.
{RESPONSE_FORMAT}
Pour les informations venant de TMDB, cite la source sous la forme "tmdb:<tmdb_id>"."""


def describe_action(arguments):
    """Phrase lisible par l'utilisateur, pour lui demander confirmation."""
    verb = "Ajouter" if arguments.get("action") == "add" else "Retirer"
    return f"{verb} le film tmdb_id={arguments.get('tmdb_id')} {'à' if verb == 'Ajouter' else 'de'} la liste « à voir »"


def answer(question, watchlist_path=None, confirm=None, tools_registry=None,
           system_prompt=None, level=2, search_before_abstain=False, **kwargs):
    """confirm(action) -> bool : fonction appelée avant toute action irréversible.
    Par défaut, AUCUNE action n'est exécutée sans confirmation (refus).
    tools_registry, system_prompt, level, search_before_abstain : utilisés par le niveau 3
    pour réutiliser cette boucle (le niveau 2 garde exactement son comportement)."""
    registry = TOOLS if tools_registry is None else tools_registry
    prompt = SYSTEM_PROMPT if system_prompt is None else system_prompt
    watchlist = Watchlist(Path(watchlist_path)) if watchlist_path else Watchlist()
    confirm = confirm or (lambda action: False)
    get_retriever()                                       # chargement (une seule fois), hors chronomètre

    messages = [{"role": "system", "content": prompt},
                {"role": "user", "content": question}]
    steps, seen_sources, retrieved = [], set(), []
    corpus_links = {}                                     # source -> (titre, url) pour l'affichage
    tokens_used = 0
    parsed = None                                         # réponse finale (None tant qu'on n'a pas fini)

    for _ in range(MAX_STEPS):
        if tokens_used > MAX_TOKENS:
            break
        try:
            result = chat(messages, tools=tool_schemas(registry))
        except BadRequestError as e:
            # Le modèle tente parfois d'appeler un outil qui n'existe pas (ex : « json ») :
            # l'API refuse alors la requête. Au lieu de planter, on renvoie l'erreur au
            # modèle pour qu'il se corrige (l'essai compte dans la limite d'étapes).
            steps.append({"type": "error", "message": str(e)[:200]})
            messages.append({"role": "user", "content":
                "Erreur : tu as essayé d'appeler un outil qui n'existe pas. Outils disponibles : "
                + ", ".join(registry) + ". Si tu as terminé, réponds directement par un message "
                "texte contenant l'objet JSON demandé, sans appeler d'outil."})
            continue
        steps.append(llm_step(result))
        tokens_used += result["total_tokens"]

        if not result["tool_calls"]:                      # réponse finale
            parsed = parse_answer(result["content"])
            # Garde-fou du niveau 3 : interdit de s'abstenir sans avoir cherché.
            # Le modèle s'abstenait parfois directement, sans appeler aucun outil.
            searched = any(st["type"] == "tool" for st in steps)
            if search_before_abstain and parsed["status"] == "abstain" and not searched:
                steps.append({"type": "guard", "message": "abstention sans recherche refusée"})
                messages.append({"role": "assistant", "content": result["content"] or ""})
                messages.append({"role": "user", "content":
                    "Tu n'as consulté aucun outil. Avant de t'abstenir, cherche la réponse avec "
                    "search_corpus, puis web_search ou google_search si nécessaire."})
                search_before_abstain = False             # un seul rappel
                parsed = None
                continue
            break

        # Le LLM demande un ou plusieurs outils : on garde sa demande dans la conversation
        messages.append({"role": "assistant", "content": result["content"],
                         "tool_calls": [{"id": tc.id, "type": "function",
                                         "function": {"name": tc.function.name,
                                                      "arguments": tc.function.arguments}}
                                        for tc in result["tool_calls"]]})

        for tc in result["tool_calls"]:
            name = tc.function.name
            confirmed = None                              # None = outil de lecture, pas de confirmation
            wait = 0.0                                    # temps passé à attendre la réponse de l'utilisateur
            start = time.perf_counter()
            try:
                arguments = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                arguments, output = {}, {"error": "Arguments JSON invalides"}
            else:
                effect = registry.get(name, {}).get("effect")
                if effect == "write":                     # action irréversible -> confirmation
                    wait_start = time.perf_counter()
                    confirmed = bool(confirm({"tool": name, "arguments": arguments,
                                              "description": describe_action(arguments)}))
                    wait = time.perf_counter() - wait_start   # exclu de la latence mesurée
                    output = (run_tool(name, arguments, watchlist) if confirmed else
                              {"status": "annulé", "message": "L'utilisateur a refusé cette action."})
                else:
                    output = run_tool(name, arguments, watchlist)

            # Sources que le LLM aura le droit de citer
            if name == "search_corpus" and isinstance(output, list):
                seen_sources.update(o["source"] for o in output)
                corpus_links.update({o["source"]: (o["title"], o["url"], "Wikipédia") for o in output})
                retrieved += [int(o["source"].split("-")[0]) for o in output]
            if name in ("web_search", "google_search") and isinstance(output, list):
                seen_sources.update(o["source"] for o in output)
                corpus_links.update({o["source"]: (o["title"], o["url"], "Web") for o in output})
            if isinstance(output, list):
                seen_sources.update(f"tmdb:{o['tmdb_id']}" for o in output if "tmdb_id" in o)
            elif isinstance(output, dict) and isinstance(output.get("movie"), dict):
                seen_sources.add(f"tmdb:{output['movie']['tmdb_id']}")

            steps.append({"type": "tool", "name": name, "arguments": arguments,
                          "effect": registry.get(name, {}).get("effect"),
                          "confirmed": confirmed,
                          "result": json.dumps(output, ensure_ascii=False)[:300],
                          "latency_s": round(time.perf_counter() - start - wait, 3),
                          "user_wait_s": round(wait, 1)})
            messages.append({"role": "tool", "tool_call_id": tc.id,
                             "content": json.dumps(output, ensure_ascii=False)[:MAX_TOOL_CHARS]})

    if parsed is None:                                    # limite atteinte sans réponse finale
        parsed = {"status": "abstain", "format_error": False, "sources": [],
                  "answer": "Je n'ai pas pu terminer la demande dans la limite d'étapes autorisée."}
        steps.append({"type": "stop", "reason": "limite d'étapes ou de tokens atteinte"})

    # Vérification des citations par le code (fidélité aux sources)
    cited = [str(s) for s in parsed["sources"]]
    parsed["sources"] = [s for s in cited if s in seen_sources]
    parsed["invalid_sources"] = [s for s in cited if s not in seen_sources]
    parsed["retrieved"] = retrieved
    parsed["sources_detail"] = [{"id": s, "title": corpus_links[s][0], "url": corpus_links[s][1],
                                 "kind": corpus_links[s][2]} for s in parsed["sources"] if s in corpus_links]
    return make_result(level, parsed, steps)
