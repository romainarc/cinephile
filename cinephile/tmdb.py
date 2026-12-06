"""Client minimal pour l'API TMDB"""

import hashlib
import json
import time

import requests

from cinephile import config

BASE_URL = "https://api.themoviedb.org/3"
CACHE_DIR = config.DATA_DIR / "cache" / "tmdb"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

def get(path, **params):
    """Appelle TMDB (ex : get("/movie/27205")) et renvoie le JSON de réponse."""
    if not config.TMDB_API_KEY:
        raise RuntimeError("TMDB_API_KEY est vide : vérifie ton fichier .env")

    params.setdefault("language", "fr-FR")  # résultats en français par défaut

    # Nom du fichier de cache = empreinte de la requête (sans la clé API)
    key = hashlib.md5(f"{path}?{sorted(params.items())}".encode()).hexdigest()
    cache_file = CACHE_DIR / f"{key}.json"
    if cache_file.exists():
        return json.loads(cache_file.read_text(encoding="utf-8"))

    response = requests.get(
        BASE_URL + path,
        params={**params, "api_key": config.TMDB_API_KEY},
        timeout=20,
    )
    response.raise_for_status()  # lève une erreur claire si TMDB répond 401, 404...
    data = response.json()

    cache_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    time.sleep(0.05)  # petite pause pour rester poli avec l'API
    return data