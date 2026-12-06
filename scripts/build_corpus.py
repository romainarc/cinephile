"""Récupération de l'article Wikipédia de chaque film (data/corpus/<id>.json)
1. Wikidata relie l'identifiant TMDB d'un film à son article Wikipédia
   (propriété P4947 = « identifiant TMDB d'un film »).
2. L'API de Wikipédia renvoie ensuite le texte brut de l'article.
"""

import json
import time
from urllib.parse import unquote
import requests
from cinephile import config
from scripts.build_movies import MUST_INCLUDE

# Wikimedia demande que chaque programme s'identifie avec un User-Agent explicite
HEADERS = {"User-Agent": "CinephileGenAI/0.1 (projet etudiant; https://github.com/romainarc/cinephile)"}
WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"
CORPUS_DIR = config.DATA_DIR / "corpus"
CORPUS_DIR.mkdir(parents=True, exist_ok=True)

MAX_CHARS = 20000  # on tronque les articles très longs : le début (synopsis, distribution) suffit
# Sections de fin d'article inutiles pour répondre aux questions : on coupe à partir de là
END_SECTIONS = ["== Notes et références ==", "== Références ==", "== Voir aussi ==",
                "== Liens externes ==", "== References ==", "== See also ==", "== External links =="]

def load_movies():
    with (config.DATA_DIR / "movies.jsonl").open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]

def find_wikipedia_titles(tmdb_ids):
    """Renvoie {tmdb_id: (langue, titre de l'article)}, en privilégiant le français."""
    found = {}
    for i in range(0, len(tmdb_ids), 100):  # Wikidata accepte 100 identifiants par requête
        values = " ".join(f'"{t}"' for t in tmdb_ids[i:i + 100])
        query = f"""
        SELECT ?tmdb ?article ?lang WHERE {{
          VALUES ?tmdb {{ {values} }}
          ?item wdt:P4947 ?tmdb .
          ?article schema:about ?item ; schema:inLanguage ?lang ; schema:isPartOf ?site .
          FILTER(?site IN (<https://fr.wikipedia.org/>, <https://en.wikipedia.org/>))
        }}"""
        r = requests.get(WIKIDATA_SPARQL, params={"query": query, "format": "json"},
                         headers=HEADERS, timeout=60)
        r.raise_for_status()
        for row in r.json()["results"]["bindings"]:
            tmdb_id = int(row["tmdb"]["value"])
            lang = row["lang"]["value"]
            title = unquote(row["article"]["value"].split("/wiki/")[1]).replace("_", " ")
            if tmdb_id not in found or lang == "fr":  # le français l'emporte sur l'anglais
                found[tmdb_id] = (lang, title)
        time.sleep(1)
    return found

def fetch_article(lang, title):
    """Texte brut d'un article, avec ses titres de section (ex : == Synopsis ==)."""
    r = requests.get(
        f"https://{lang}.wikipedia.org/w/api.php",
        params={"action": "query", "prop": "extracts", "explaintext": 1,
                "exsectionformat": "wiki", "redirects": 1, "titles": title, "format": "json"},
        headers=HEADERS, timeout=30,
    )
    r.raise_for_status()
    page = next(iter(r.json()["query"]["pages"].values()))
    text = page.get("extract", "")
    for marker in END_SECTIONS:
        if marker in text:
            text = text[: text.index(marker)]
    return text[:MAX_CHARS].strip()

def main():
    movies = load_movies()
    print(f"{len(movies)} films à traiter. Recherche des articles sur Wikidata...")
    titles = find_wikipedia_titles([m["tmdb_id"] for m in movies])
    print(f"{len(titles)} articles trouvés.\n")

    saved = 0
    for i, movie in enumerate(movies, 1):
        tmdb_id = movie["tmdb_id"]
        out = CORPUS_DIR / f"{tmdb_id}.json"
        if out.exists():          # déjà téléchargé : on peut relancer le script sans tout refaire
            saved += 1
            continue
        if tmdb_id not in titles:
            continue
        lang, wiki_title = titles[tmdb_id]
        text = fetch_article(lang, wiki_title)
        if len(text) < 500:       # article vide ou trop court : inutile pour le RAG
            continue
        doc = {
            "tmdb_id": tmdb_id, "title": movie["title"], "year": movie["year"],
            "lang": lang, "wiki_title": wiki_title,
            "url": f"https://{lang}.wikipedia.org/wiki/{wiki_title.replace(' ', '_')}",
            "text": text,
        }
        out.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
        saved += 1
        if i % 25 == 0:
            print(f"  {i}/{len(movies)} films traités...")
        time.sleep(0.2)

    print(f"\n{saved} documents dans {CORPUS_DIR}")
    missing = [name for tid, name in MUST_INCLUDE.items() if not (CORPUS_DIR / f"{tid}.json").exists()]
    print("Films de test sans article :", missing or "aucun")

if __name__ == "__main__":
    main()