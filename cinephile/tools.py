"""Outils de l'agent (niveau 2).

Chaque outil = une fonction Python + un schéma JSON (pour que le LLM sache l'appeler)
+ un EFFET : "read" (lecture, sans risque) ou "write" (modifie quelque chose -> confirmation).

Règle importante : un outil ne lève jamais d'exception vers l'agent. En cas de problème,
il renvoie {"error": "..."} : l'agent transmet cette erreur au LLM, qui peut corriger sa demande.
"""
import json

from cinephile import config, tmdb
from cinephile.retriever import get_retriever

WATCHLIST_PATH = config.DATA_DIR / "watchlist.json"


# ------------------------------------------------------------ Liste « à voir »
class Watchlist:
    """La liste « à voir », stockée dans un fichier JSON (liste d'identifiants TMDB).

    Le chemin est un paramètre : l'évaluation utilise un fichier temporaire par test,
    pour partir d'un état initial connu et vérifier l'état final par du code.
    """

    def __init__(self, path=WATCHLIST_PATH):
        self.path = path

    def load(self):
        if not self.path.exists():
            return []
        return json.loads(self.path.read_text(encoding="utf-8"))

    def save(self, ids):
        self.path.write_text(json.dumps(ids), encoding="utf-8")


def movie_summary(tmdb_id):
    """Fiche courte d'un film (titre, année), ou None s'il n'existe pas sur TMDB."""
    try:
        m = tmdb.get(f"/movie/{tmdb_id}")
    except Exception:
        return None
    return {"tmdb_id": m["id"], "title": m["title"], "year": (m.get("release_date") or "")[:4]}


# ------------------------------------------------------------ Outils de lecture
CORPUS_K = 3                # passages renvoyés à l'agent (le bon est presque toujours 1er : MRR = 0,97)
PASSAGE_CHARS = 800         # longueur max d'un passage, coupé proprement (pas au milieu du JSON)


def search_corpus(query):
    """RAG : les passages Wikipédia les plus proches de la question."""
    results = get_retriever().search(query, k=CORPUS_K)
    return [{"source": r["chunk_id"], "title": r["title"], "url": r["url"],
             "text": r["text"][:PASSAGE_CHARS]} for r in results]


def search_movies(query, year=None):
    """Recherche un film par son titre sur TMDB (5 résultats max)."""
    params = {"query": query}
    if year:
        params["year"] = year
    results = tmdb.get("/search/movie", **params)["results"][:5]
    # Pas de résumé : inutile pour identifier un film, et coûteux en tokens (option B)
    return [{"tmdb_id": m["id"], "title": m["title"], "year": (m.get("release_date") or "")[:4],
             "vote_average": m.get("vote_average")} for m in results]


def discover_movies(genre=None, year_min=None, year_max=None, min_rating=None):
    """Films filtrés par genre, période et note minimale (triés par popularité)."""
    params = {"sort_by": "popularity.desc", "vote_count.gte": 200}
    if genre:
        genres = {g["name"].lower(): g["id"] for g in tmdb.get("/genre/movie/list")["genres"]}
        if genre.lower() not in genres:
            return {"error": f"Genre inconnu : {genre}. Genres possibles : {sorted(genres)}"}
        params["with_genres"] = genres[genre.lower()]
    if year_min:
        params["primary_release_date.gte"] = f"{year_min}-01-01"
    if year_max:
        params["primary_release_date.lte"] = f"{year_max}-12-31"
    if min_rating:
        params["vote_average.gte"] = min_rating
    results = tmdb.get("/discover/movie", **params)["results"][:5]
    return [{"tmdb_id": m["id"], "title": m["title"], "year": (m.get("release_date") or "")[:4],
             "vote_average": m.get("vote_average")} for m in results]


def get_watchlist(watchlist):
    """Contenu actuel de la liste « à voir »."""
    return [movie_summary(i) or {"tmdb_id": i} for i in watchlist.load()]


# ------------------------------------------------------------ Outil d'écriture
def update_watchlist(watchlist, action, tmdb_id):
    """Ajoute ou retire un film. Les RÈGLES MÉTIER sont vérifiées ici, par du code,
    et non laissées au jugement du LLM."""
    ids = watchlist.load()
    if action not in ("add", "remove"):
        return {"error": "action doit valoir 'add' ou 'remove'"}
    movie = movie_summary(tmdb_id)
    if movie is None:                                   # règle 1 : le film doit exister
        return {"error": f"Aucun film avec l'identifiant TMDB {tmdb_id}"}
    if action == "add":
        if tmdb_id in ids:                              # règle 2 : pas de doublon
            return {"status": "inchangé", "message": f"{movie['title']} est déjà dans la liste"}
        ids.append(tmdb_id)
    else:
        if tmdb_id not in ids:                          # règle 3 : on ne retire que ce qui existe
            return {"error": f"{movie['title']} n'est pas dans la liste"}
        ids.remove(tmdb_id)
    watchlist.save(ids)
    return {"status": "ok", "action": action, "movie": movie, "watchlist": ids}


# ------------------------------------------------------------ Registre des outils
# "effect" : read = exécuté directement ; write = l'agent doit d'abord obtenir la confirmation
TOOLS = {
    "search_corpus": {
        "function": search_corpus, "effect": "read",
        "description": "Cherche dans les articles Wikipédia des films (synopsis, distribution, "
                       "production...). À utiliser pour les questions sur le contenu d'un film.",
        "parameters": {"query": {"type": "string", "description": "La question ou les mots-clés"}},
        "required": ["query"],
    },
    "search_movies": {
        "function": search_movies, "effect": "read",
        "description": "Cherche un film par son titre sur TMDB et renvoie son identifiant tmdb_id.",
        "parameters": {"query": {"type": "string", "description": "Titre du film"},
                       "year": {"type": ["integer", "null"], "description": "Année de sortie (optionnel)"}},
        "required": ["query"],
    },
    "discover_movies": {
        "function": discover_movies, "effect": "read",
        "description": "Trouve des films par genre, période et note minimale (recommandations).",
        "parameters": {"genre": {"type": ["string", "null"], "description": "Genre en français, ex : Science-Fiction"},
                       "year_min": {"type": ["integer", "null"]}, "year_max": {"type": ["integer", "null"]},
                       "min_rating": {"type": ["number", "null"], "description": "Note minimale sur 10"}},
        "required": [],
    },
    "get_watchlist": {
        "function": get_watchlist, "effect": "read", "needs_watchlist": True,
        "description": "Affiche le contenu actuel de la liste « à voir » de l'utilisateur.",
        "parameters": {}, "required": [],
    },
    "update_watchlist": {
        "function": update_watchlist, "effect": "write", "needs_watchlist": True,
        "description": "Ajoute ou retire un film de la liste « à voir ». Utilise d'abord "
                       "search_movies pour obtenir le tmdb_id exact.",
        "parameters": {"action": {"type": "string", "enum": ["add", "remove"]},
                       "tmdb_id": {"type": "integer", "description": "Identifiant TMDB du film"}},
        "required": ["action", "tmdb_id"],
    },
}


def tool_schemas():
    """Les outils au format attendu par l'API (function calling)."""
    return [{"type": "function",
             "function": {"name": name, "description": t["description"],
                          "parameters": {"type": "object", "properties": t["parameters"],
                                         "required": t["required"]}}}
            for name, t in TOOLS.items()]


def run_tool(name, arguments, watchlist):
    """Exécute un outil et renvoie toujours un résultat (jamais d'exception)."""
    if name not in TOOLS:
        return {"error": f"Outil inconnu : {name}"}
    tool = TOOLS[name]
    arguments = {k: v for k, v in arguments.items() if k}   # ignore les clés vides (ex : {"": ""})
    try:
        if tool.get("needs_watchlist"):
            return tool["function"](watchlist, **arguments)
        return tool["function"](**arguments)
    except TypeError as e:                       # arguments manquants ou en trop
        return {"error": f"Arguments invalides pour {name} : {e}"}
    except Exception as e:                       # TMDB indisponible, etc.
        return {"error": f"{type(e).__name__} : {e}"}
