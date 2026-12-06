"""Construction de la liste des films (data/movies.jsonl) depuis TMDB.
On prend les films les mieux notés et les plus populaires, et on force
l'inclusion des films utilisés dans nos cas de test"""

import json
from cinephile import config, tmdb

TOP_RATED_PAGES = 15  # 20 films par page -> ~300 films
POPULAR_PAGES = 5     # ~100 films récents et populaires

# Films indispensables aux tests : id TMDB -> titre attendu (pour vérification)
MUST_INCLUDE = {
    27205: "Inception", 157336: "Interstellar", 155: "The Dark Knight",
    496243: "Parasite", 550: "Fight Club", 680: "Pulp Fiction",
    13: "Forrest Gump", 603: "Matrix", 238: "Le Parrain",
    129: "Le Voyage de Chihiro", 244786: "Whiplash", 194: "Amélie Poulain",
    77338: "Intouchables", 313369: "La La Land", 98: "Gladiator",
    278: "Les Évadés", 424: "La Liste de Schindler", 807: "Seven",
    274: "Le Silence des agneaux", 105: "Retour vers le futur",
    165: "Retour vers le futur 2", 597: "Titanic", 475557: "Joker",
    354912: "Coco", 372058: "Your Name",
}

def to_record(movie, genre_names):
    """Ne garde que les champs utiles d'un film TMDB."""
    if "genre_ids" in movie:  # format des listes (top_rated, popular)
        genres = [genre_names.get(g) for g in movie["genre_ids"]]
    else:                     # format du détail d'un film (/movie/{id})
        genres = [g["name"] for g in movie.get("genres", [])]
    return {
        "tmdb_id": movie["id"],
        "title": movie["title"],
        "original_title": movie.get("original_title"),
        "year": (movie.get("release_date") or "")[:4],
        "genres": genres,
        "vote_average": movie.get("vote_average"),
        "overview": movie.get("overview"),
        "poster_path": movie.get("poster_path"),
    }

def main():
    genre_names = {g["id"]: g["name"] for g in tmdb.get("/genre/movie/list")["genres"]}
    movies = {}  # dict tmdb_id -> film : évite les doublons automatiquement

    for page in range(1, TOP_RATED_PAGES + 1):
        for m in tmdb.get("/movie/top_rated", page=page)["results"]:
            movies[m["id"]] = to_record(m, genre_names)

    for page in range(1, POPULAR_PAGES + 1):
        for m in tmdb.get("/movie/popular", page=page)["results"]:
            movies[m["id"]] = to_record(m, genre_names)

    for tmdb_id in MUST_INCLUDE:
        if tmdb_id not in movies:
            movies[tmdb_id] = to_record(tmdb.get(f"/movie/{tmdb_id}"), genre_names)

    out = config.DATA_DIR / "movies.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for m in movies.values():
            f.write(json.dumps(m, ensure_ascii=False) + "\n")  # 1 film = 1 ligne JSON

    print(f"{len(movies)} films enregistrés dans {out}\n")
    print("Vérification des films indispensables aux tests :")
    for tmdb_id, expected in MUST_INCLUDE.items():
        print(f"  {tmdb_id:>7}  attendu : {expected:<25} -> TMDB : {movies[tmdb_id]['title']}")

if __name__ == "__main__":
    main()