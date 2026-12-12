"""Niveau 3 : extension « recherche web ».

Le même agent que le niveau 2 (même boucle, mêmes règles), avec deux outils de plus :
  - web_search    (Tavily) : extraits de pages web, nettoyés pour les agents ;
  - google_search (Serper) : résultats de recherche Google.

Défaut mesuré au niveau 2 qu'elle vise : l'agent ne connaît que le corpus Wikipédia et TMDB,
il ne peut pas répondre aux questions d'actualité (prix récents, box-office, critiques).
Risque à mesurer : que le web dégrade l'abstention (information douteuse trouvée en ligne).
"""
from cinephile.levels import level2
from cinephile.tools import TOOLS, WEB_TOOLS

WEB_RULES = """
Outils de recherche web, à n'utiliser QUE si le corpus et TMDB ne suffisent pas
(actualité, prix et festivals récents, box-office, critiques) :
- web_search : recherche web (Tavily), renvoie des extraits de pages.
- google_search : résultats de recherche Google (Serper).
Tes connaissances s'arrêtent avant aujourd'hui : pour toute question sur un événement récent
(prix, festival, sortie, box-office de l'année en cours ou de l'année passée), appelle d'abord
web_search ou google_search au lieu de répondre de mémoire ou de t'abstenir.
Ne t'abstiens JAMAIS sans avoir d'abord cherché avec un outil.
Cite les URL utilisées dans "sources". N'utilise une information trouvée sur le web que si
les résultats la confirment clairement ; sinon, abstiens-toi.
"""

assert "\nRègles :" in level2.SYSTEM_PROMPT
SYSTEM_PROMPT = level2.SYSTEM_PROMPT.replace("\nRègles :", WEB_RULES + "\nRègles :", 1)


def answer(question, watchlist_path=None, confirm=None, **kwargs):
    return level2.answer(question, watchlist_path=watchlist_path, confirm=confirm,
                         tools_registry={**TOOLS, **WEB_TOOLS}, system_prompt=SYSTEM_PROMPT, level=3,
                         search_before_abstain=True)
