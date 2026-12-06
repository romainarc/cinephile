"""Teste les outils de l'agent sans LLM, en les appelant directement"""

import json
import tempfile
from pathlib import Path
from cinephile.tools import Watchlist, run_tool, tool_schemas

def show(title, result):
    print(f"\n=== {title}")
    print(json.dumps(result, ensure_ascii=False, indent=1)[:600])

# Liste temporaire : on ne touche pas à la vraie liste de l'utilisateur
watchlist = Watchlist(Path(tempfile.mkdtemp()) / "watchlist.json")

print(f"{len(tool_schemas())} outils déclarés")
show("search_movies('Inception')", run_tool("search_movies", {"query": "Inception"}, watchlist))
show("discover_movies(SF, 2010-2019, note >= 8)",
     run_tool("discover_movies", {"genre": "Science-Fiction", "year_min": 2010,"year_max": 2019, "min_rating": 8}, watchlist))
show("search_corpus('réalisateur de Whiplash')",[r["title"] for r in run_tool("search_corpus", {"query": "réalisateur de Whiplash"}, watchlist)])
show("add Inception", run_tool("update_watchlist", {"action": "add", "tmdb_id": 27205}, watchlist))
show("add Inception (doublon)", run_tool("update_watchlist", {"action": "add", "tmdb_id": 27205}, watchlist))
show("remove Titanic (absent)", run_tool("update_watchlist", {"action": "remove", "tmdb_id": 597}, watchlist))
show("add film inexistant", run_tool("update_watchlist", {"action": "add", "tmdb_id": 999999999}, watchlist))
show("argument manquant", run_tool("update_watchlist", {"action": "add"}, watchlist))
show("get_watchlist", run_tool("get_watchlist", {}, watchlist))
