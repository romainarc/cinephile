# Cinéphile — l'assistant cinéma qui lit, agit et se mesure

Projet IA Générative 2026 (ECE, ING5), parcours **Texte**, thème **Cinéphile**.

**Binôme :** Alexandre Celles et Romain Arcis

Un assistant cinéma construit en 4 niveaux, chacun évalué sur le même jeu de test :

| Niveau | Ce qu'il fait |
|---|---|
| 0 · LLM seul | Le modèle répond avec ses seules connaissances. |
| 1 · RAG | Il répond à partir de 348 articles Wikipédia de films, cite ses sources et s'abstient si la réponse n'y est pas. |
| 2 · Agent | Il utilise des outils : le corpus, TMDB (recherche, recommandations) et une liste « à voir » qu'il peut modifier, **après confirmation de l'utilisateur**. |
| 3 · Agent + web (extension) | Le même agent avec deux outils de recherche web : **Tavily** et **Serper** (Google), pour les questions d'actualité. |

## Résultats

Évaluation officielle du 13 décembre 2026 : `gpt-oss-120b` via OpenRouter, 42 cas (`results/summary.md`).

| Niveau | Recall@5 | Exactitude | Sources citées | Abstention | Ambiguës | Succès tâches | pass^3 | Tokens moyens | Latence moyenne (s) |
|---|---|---|---|---|---|---|---|---|---|
| 0 · LLM seul | – | 1.0 | – | 0.8 | 1.0 | – | – | 487 | 1.44 |
| 1 · RAG | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | – | – | 1 564 | 1.75 |
| 2 · Agent | 0.95 | 1.0 | 0.91 | 1.0 | 1.0 | 1.0 | 1.0 | 4 513 | 2.43 |
| 3 · Agent + web | 0.91 | 0.95 | 0.91 | 1.0 | 1.0 | 1.0 | 1.0 | 6 929 | 3.46 |

Sur les 5 questions d'actualité (`results/web/summary.md`), le RAG et l'agent sans web obtiennent 0/5, contre **5/5** pour l'agent avec recherche web.

## Installation

Python 3.12 recommandé.

```bash
git clone https://github.com/romainarc/cinephile.git
cd cinephile
python -m venv .venv
source .venv/Scripts/activate        # Windows (Git Bash) ; sous Linux/macOS : source .venv/bin/activate
pip install -r requirements.txt
```

Copier `.env.example` en `.env` et remplir les clés :

```
OPENAI_API_KEY=...                   # clé du fournisseur LLM (compatible API OpenAI)
LLM_BASE_URL=https://openrouter.ai/api/v1
LLM_MODEL=openai/gpt-oss-120b
TMDB_API_KEY=...                     # themoviedb.org (gratuit)
TAVILY_API_KEY=...                   # tavily.com (niveau 3)
SERPER_API_KEY=...                   # serper.dev (niveau 3)
```

Le fichier `.env` n'est jamais versionné (il est dans `.gitignore`).

## Reproduire les résultats

Une seule commande reproduit le tableau d'évaluation :

```bash
python eval.py
```

Elle évalue tous les niveaux sur les 42 cas de `data/tests.jsonl`, écrit le tableau dans
`results/summary.md` (et `summary.json`), le détail de chaque cas dans `results/levelN_results.jsonl`
et les traces de chaque exécution dans `traces/eval_traces.jsonl`.

Options utiles :

```bash
python eval.py --levels 2 3                     # seulement certains niveaux
python eval.py --ids t01 x01                    # seulement certains cas
python eval.py --fresh                          # repartir de zéro (sinon, reprend là où on s'est arrêté)
python eval.py --levels 1 2 3 --tests data/tests_web.jsonl --results-dir results/web
                                                # jeu complémentaire : questions d'actualité
```

L'évaluation est **reprenable** : chaque cas est enregistré dès qu'il est terminé. Si le quota
de l'API est épuisé, le script s'arrête proprement, et la même commande reprend plus tard.

## Lancer l'interface

```bash
streamlit run app.py
```

- **Chat** : choix du niveau et du modèle, sources cliquables, affiches des films, tokens,
  latence, détail de chaque étape de l'agent, carte de confirmation avant toute modification.
- **Mode duel** : la même question posée aux 4 niveaux côte à côte.
- **Ma liste** : la liste « à voir » gérée par l'agent.
- **Résultats** : le tableau et les graphiques de l'évaluation.

En ligne de commande : `PYTHONPATH=. python scripts/ask.py --level 3 "Qui a réalisé Inception ?"`

## Reconstruire les données (optionnel)

Les données sont déjà dans le dépôt. Pour les reconstruire :

```bash
PYTHONPATH=. python scripts/build_movies.py      # 368 films depuis TMDB -> data/movies.jsonl
PYTHONPATH=. python scripts/build_corpus.py      # articles Wikipédia -> data/corpus/ (348 documents)
PYTHONPATH=. python scripts/build_index.py       # découpage + embeddings -> data/index/ (~20 min sur CPU)
PYTHONPATH=. python scripts/eval_retrieval.py    # compare BM25, dense et hybride -> results/retrieval.json
```

## Structure

```
cinephile/
├── app.py                     interface Streamlit
├── eval.py                    évaluation complète (une commande)
├── README.md
├── requirements.txt
├── .env.example               clés à remplir (copier en .env)
│
├── cinephile/                 code de l'assistant
│   ├── config.py              lecture du .env
│   ├── llm.py                 client LLM, limites de débit
│   ├── tmdb.py                client TMDB, cache disque
│   ├── retriever.py           découpage, embeddings, BM25, dense
│   ├── tools.py               outils de l'agent et règles métier
│   └── levels/                les 4 niveaux
│       ├── __init__.py        registre des niveaux
│       ├── common.py          format de réponse commun
│       ├── level0.py          LLM seul
│       ├── level1.py          RAG
│       ├── level2.py          agent (boucle sans framework)
│       └── level3.py          extension : agent + Tavily + Serper
│
├── data/
│   ├── tests.jsonl            42 cas de test officiels
│   ├── tests_web.jsonl        5 questions d'actualité (niveau 3)
│   ├── movies.jsonl           368 films (TMDB)
│   ├── corpus/                348 articles Wikipédia
│   └── index/                 passages et embeddings
│
├── scripts/                   construction des données, tests, ask.py
├── results/                   résultats d'évaluation (summary.md)
└── traces/                    traces JSONL de chaque exécution
```

## Choix techniques

- **Modèle** : `gpt-oss-120b`, un modèle **ouvert**, conseillé par le sujet. Le même modèle est
  utilisé pour tous les niveaux. `gpt-oss-20b` sert seulement aux tests de développement.
- **Fournisseur** : la clé OpenAI fournie pour le cours a expiré pendant le projet
  (`401 expired_secret_key`). Le code accepte n'importe quel fournisseur compatible avec l'API
  OpenAI grâce à `LLM_BASE_URL`. Nous avons d'abord utilisé Groq (offre gratuite, limitée à
  200 000 tokens par jour), puis **OpenRouter** pour l'évaluation officielle, avec le même modèle.
- **Composant écrit sans framework** : la boucle de l'agent (`cinephile/levels/level2.py`),
  bornée à 8 appels au LLM et 30 000 tokens, avec confirmation obligatoire avant toute écriture.
- **Recherche** : recherche dense (multilingual-e5-small). Elle a été choisie après une
  comparaison mesurée avec BM25 et la recherche hybride (`results/retrieval.json`).
- **Garde-fous vérifiés par le code**, pas seulement par le prompt : les citations doivent venir
  des passages réellement consultés, les règles métier de la liste sont vérifiées, et le
  niveau 3 ne peut pas s'abstenir sans avoir cherché.

## Limites

- **Le modèle n'est pas déterministe** : deux exécutions des mêmes 42 cas ne réussissent pas toujours les mêmes questions. Le pass^3 mesure cette variation pour les tâches ; les autres cas ne sont joués qu'une fois.
- **Le jeu de test est petit** (42 cas) : un échec fait varier un score de 5 points. Les écarts entre 0.95 et 1.0 ne sont pas significatifs.
- **La notation par mots-clés** peut compter faux une bonne réponse formulée autrement.
- **L'agent peut reformuler la question** avant de chercher dans le corpus et perdre le titre du film : Recall@5 de 0.95 contre 1.0 pour le RAG.
- **Mémoire courte** : l'interface transmet les 3 derniers échanges, l'évaluation aucun (chaque cas est indépendant).
- **Confirmation dans l'interface** : Streamlit rejoue l'agent après le clic sur Confirmer, ce qui consomme des tokens en plus.
- **Le web n'est pas une source vérifiée** : le niveau 3 cite ses URL, mais leur fiabilité n'est pas contrôlée. Il coûte aussi 1,5 fois plus de tokens que l'agent sur les 42 cas.
- **Dépendance à des services externes** : TMDB, Tavily, Serper et le fournisseur du LLM. Les réponses de TMDB et du web sont mises en cache sur disque pour limiter les appels.

## Sources des données

Données et images : [TMDB](https://www.themoviedb.org/). Ce produit utilise l'API TMDB sans
être approuvé ni certifié par TMDB. Résumés : Wikipédia (CC BY-SA).
