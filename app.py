# Interface Streamlit de Cinéphile.
import html
import json
import random
import time

import pandas as pd
import plotly.express as px
import streamlit as st

from cinephile import config, tmdb
from cinephile.levels import LEVELS, TASK_LEVELS
from cinephile.retriever import get_retriever
from cinephile.tools import Watchlist

st.set_page_config(page_title="Cinéphile", page_icon="🎬", layout="wide")

LEVEL_NAMES = {0: "LLM seul", 1: "RAG", 2: "Agent", 3: "Agent + web"}
STATUS = {"answer": ("Réponse", "#22c55e"), "abstain": ("Abstention", "#f59e0b"),
          "clarify": ("Précision demandée", "#60a5fa"), "refuse": ("Refus", "#f87171")}
POSTER_URL = "https://image.tmdb.org/t/p/w342"
MODELS = ["openai/gpt-oss-20b", "openai/gpt-oss-120b"]
EXAMPLES = ["Qui a composé la musique d'Interstellar ?", "Ajoute Parasite à ma liste",
            "Un bon film de science-fiction des années 2010 ?"]
RED = "#E50914"

# Feuille de style : toute l'apparence de l'application est définie ici
st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Bebas+Neue&family=Inter:wght@400;500;600;700&display=swap');

html, body, [class*="css"], .stMarkdown, button, input, textarea {{font-family: 'Inter', sans-serif;}}
.stApp {{background: radial-gradient(1200px 500px at 70% -10%, rgba(229,9,20,.18), transparent 60%),
                     radial-gradient(900px 400px at -10% 110%, rgba(229,9,20,.10), transparent 60%), #0b0b10;}}
.block-container {{padding-top: 1.2rem; max-width: 1180px;}}
header[data-testid="stHeader"] {{background: transparent;}}
.stDeployButton, .stAppDeployButton, [data-testid="stAppDeployButton"], [data-testid="stToolbar"],
#MainMenu, footer {{display: none !important;}}

/* Barre latérale */
section[data-testid="stSidebar"] {{background: rgba(16,16,22,.92); border-right: 1px solid rgba(255,255,255,.06);}}
.brand {{font-family: 'Bebas Neue', sans-serif; font-size: 3rem; line-height: 1; letter-spacing: .04em;
        background: linear-gradient(90deg, #ff2a36, #ff8a8f); -webkit-background-clip: text;
        -webkit-text-fill-color: transparent; margin: .4rem 0 .2rem;}}
.tagline {{opacity: .6; font-size: .9rem; margin-bottom: 1.2rem;}}

/* Onglets */
.stTabs [data-baseweb="tab-list"] {{gap: 2.2rem; border-bottom: 1px solid rgba(255,255,255,.08);}}
.stTabs button[role="tab"] p, .stTabs [data-baseweb="tab"] p {{font-size: 1.15rem !important;
        font-weight: 600 !important; letter-spacing: .02em;}}
.stTabs [data-baseweb="tab-highlight"] {{background: {RED}; height: 3px;}}

/* Accueil */
.hero {{padding: 2.6rem 0 1.4rem;}}
.hero h1 {{font-family: 'Bebas Neue', sans-serif; font-size: 4.2rem; letter-spacing: .03em; line-height: .95;
          margin: 0;}}
.hero h1 span {{color: {RED};}}
.hero p {{opacity: .65; font-size: 1.05rem; margin-top: .6rem; max-width: 640px;}}

/* Conversation */
.question {{margin: 1.8rem 0 .8rem auto; width: fit-content; max-width: 72%; padding: .8rem 1.2rem;
           border-radius: 18px 18px 4px 18px; background: linear-gradient(135deg, #b20710, {RED});
           color: white; font-size: 1.02rem; box-shadow: 0 8px 24px rgba(229,9,20,.25);}}
.card {{background: rgba(255,255,255,.035); border: 1px solid rgba(255,255,255,.08); border-radius: 18px;
       padding: 1.2rem 1.4rem; margin-bottom: .4rem; backdrop-filter: blur(6px);}}
.card-head {{display: flex; align-items: center; gap: .6rem; margin-bottom: .7rem;}}
.level {{font-size: .72rem; font-weight: 700; letter-spacing: .12em; text-transform: uppercase; opacity: .55;}}
.status {{padding: .18rem .7rem; border-radius: 999px; font-size: .75rem; font-weight: 600;
         border: 1px solid currentColor; background: rgba(255,255,255,.03);}}
.answer {{font-size: 1.1rem; line-height: 1.65;}}
.sources {{margin-top: .8rem; font-size: .85rem; opacity: .85;}}
.sources a {{color: #ff8a8f !important; text-decoration: none; margin-right: 1rem;
            border-bottom: 1px dotted rgba(255,138,143,.5);}}
.chips {{display: flex; gap: .5rem; margin-top: 1rem; flex-wrap: wrap;}}
.chip {{font-size: .75rem; padding: .25rem .65rem; border-radius: 8px; background: rgba(255,255,255,.06);
       opacity: .8; font-variant-numeric: tabular-nums;}}

/* Affiches */
.films {{display: flex; flex-wrap: wrap; gap: 1rem; margin-top: 1rem;}}
.film {{position: relative; width: 120px; border-radius: 12px; overflow: hidden;
       box-shadow: 0 10px 26px rgba(0,0,0,.5); transition: transform .25s;}}
.film:hover {{transform: translateY(-4px) scale(1.03);}}
.film img {{width: 100%; display: block;}}
.film .overlay {{position: absolute; inset: auto 0 0 0; padding: 2.2rem .6rem .55rem;
                background: linear-gradient(transparent, rgba(0,0,0,.92));}}
.film .title {{font-weight: 600; font-size: .82rem; line-height: 1.2;}}
.film .meta {{font-size: .7rem; opacity: .7;}}
.wall .film {{width: 175px;}}

/* Rangée d'affiches de l'accueil */
.rail-title {{font-family: 'Bebas Neue', sans-serif; font-size: 1.6rem; letter-spacing: .04em;
             margin: 2.2rem 0 .3rem;}}
.rail-sub {{font-size: .85rem; opacity: .6; margin-bottom: .4rem;}}
.rail {{display: flex; gap: .9rem; overflow-x: auto; padding: .6rem .2rem 1.2rem;
       scroll-snap-type: x mandatory; scrollbar-width: thin; scrollbar-color: {RED} transparent;
       -webkit-mask-image: linear-gradient(90deg, #000 92%, transparent);
       mask-image: linear-gradient(90deg, #000 92%, transparent);}}
.rail a {{flex: 0 0 140px; scroll-snap-align: start; text-decoration: none !important; color: inherit !important;}}
.rail .film {{width: 140px;}}
.rail .film:hover {{box-shadow: 0 0 0 2px {RED}, 0 12px 30px rgba(229,9,20,.35);}}
.wall .film .title {{font-size: .95rem;}}

/* Confirmation */
.confirm {{border: 1px solid rgba(245,158,11,.6); background: rgba(245,158,11,.08); border-radius: 18px;
          padding: 1.1rem 1.3rem; display: flex; gap: 1.2rem; align-items: center;}}
.confirm img {{width: 80px; border-radius: 10px;}}
.confirm .label {{font-size: .72rem; font-weight: 700; letter-spacing: .12em; color: #f59e0b;
                 text-transform: uppercase;}}
.confirm .what {{font-size: 1.15rem; font-weight: 600; margin-top: .2rem;}}

/* Résultats */
.kpis {{display: grid; grid-template-columns: repeat(4, 1fr); gap: 1rem; margin: 1rem 0 1.6rem;}}
.kpi {{background: rgba(255,255,255,.035); border: 1px solid rgba(255,255,255,.08); border-radius: 16px;
      padding: 1rem 1.2rem;}}
.kpi .k-label {{font-size: .72rem; letter-spacing: .1em; text-transform: uppercase; opacity: .55;}}
.kpi .k-value {{font-family: 'Bebas Neue', sans-serif; font-size: 2.4rem; line-height: 1.1;}}
.kpi .k-sub {{font-size: .8rem; opacity: .6;}}
.section-title {{font-family: 'Bebas Neue', sans-serif; font-size: 2.2rem; letter-spacing: .03em; margin: .6rem 0 0;}}
.step {{font-family: ui-monospace, monospace; font-size: .78rem; opacity: .8; padding: .2rem 0;
       border-bottom: 1px dashed rgba(255,255,255,.06);}}
</style>""", unsafe_allow_html=True)


# Chargements faits une seule fois (le modèle d'embeddings est long à charger)
@st.cache_resource(show_spinner="Chargement du moteur de recherche…")
def load_retriever():
    return get_retriever()


@st.cache_data(show_spinner=False)
def movie_details(tmdb_id):
    # Fiche d'un film (affiche, titre, année, note), via le cache disque de tmdb.py.
    try:
        m = tmdb.get(f"/movie/{tmdb_id}")
    except Exception:
        return None
    return {"tmdb_id": m["id"], "title": m["title"], "year": (m.get("release_date") or "")[:4],
            "vote": m.get("vote_average"), "poster": m.get("poster_path")}


load_retriever()


class NeedConfirmation(Exception):
    # Levée quand l'agent veut agir : on interrompt l'exécution pour demander à l'utilisateur.

    def __init__(self, action):
        self.action = action


def action_key(action):
    return json.dumps({"tool": action["tool"], "arguments": action["arguments"]}, sort_keys=True)


def ui_confirm(action):
    # Fonction de confirmation passée à l'agent : réponse connue si l'utilisateur a déjà
    key = action_key(action)
    if key in st.session_state.approved:
        return True
    if key in st.session_state.denied:
        return False
    raise NeedConfirmation(action)


def film_ids(result):
    # Films cités en source (« tmdb:27205 » ou « 27205-3 »), sans doublon.
    ids = []
    for s in map(str, result.get("sources", [])):
        raw = s.split(":", 1)[1] if s.startswith("tmdb:") else s.split("-")[0]
        if raw.isdigit() and int(raw) not in ids:
            ids.append(int(raw))
    return ids


def films_html(ids, wall=False):
    # Cartes d'affiches, titre et année en surimpression.
    cards = []
    for tmdb_id in ids:
        film = movie_details(tmdb_id)
        if not film or not film["poster"]:
            continue
        vote = f" · ★ {film['vote']:.1f}" if film["vote"] else ""
        cards.append(f"<div class='film'><img src='{POSTER_URL}{film['poster']}'>"
                     f"<div class='overlay'><div class='title'>{html.escape(film['title'])}</div>"
                     f"<div class='meta'>{film['year']}{vote}</div></div></div>")
    return f"<div class='films{' wall' if wall else ''}'>{''.join(cards)}</div>" if cards else ""


RAIL_SIZE = 20                     # affiches de la rangée d'accueil


def corpus_ids():
    # Identifiants TMDB des films du corpus Wikipédia (un passage = « 27205-3 »).
    return sorted({int(c["chunk_id"].split("-")[0]) for c in load_retriever().chunks})


def rail_html(ids):
    # Rangée d'affiches cliquables : un clic pose une question sur le film.
    cards = []
    for tmdb_id in ids:
        film = movie_details(tmdb_id)
        if not film or not film["poster"]:
            continue
        vote = f" · ★ {film['vote']:.1f}" if film["vote"] else ""
        cards.append(f"<a href='?film={tmdb_id}' target='_self'><div class='film'>"
                     f"<img src='{POSTER_URL}{film['poster']}'>"
                     f"<div class='overlay'><div class='title'>{html.escape(film['title'])}</div>"
                     f"<div class='meta'>{film['year']}{vote}</div></div></div></a>")
    return f"<div class='rail'>{''.join(cards)}</div>"


def sources_html(result):
    # Un seul lien par film, même si plusieurs passages ont été cités.
    links, seen = [], set()
    for src in result.get("sources_detail", []):
        if src["url"] not in seen:
            seen.add(src["url"])
            links.append(f"<a href='{src['url']}' target='_blank'>{html.escape(src['title'][:60])} · "
                         f"{src.get('kind', 'Wikipédia')}</a>")
    for s in map(str, result.get("sources", [])):
        if s.startswith("tmdb:") and s not in seen:
            seen.add(s)
            film = movie_details(int(s[5:])) or {"title": s}
            links.append(f"<a href='https://www.themoviedb.org/movie/{s[5:]}' target='_blank'>"
                         f"{html.escape(film['title'])} · TMDB</a>")
    return f"<div class='sources'>Sources&nbsp;&nbsp;{''.join(links)}</div>" if links else ""


def show_result(result, level):
    label, color = STATUS.get(result["status"], (result["status"], "#9ca3af"))
    calls = result["llm_calls"]
    tokens = f"{result['total_tokens']:,}".replace(",", " ")
    st.markdown(
        f"<div class='card'><div class='card-head'><span class='level'>Niveau {level} · "
        f"{LEVEL_NAMES.get(level, '')}</span><span class='status' style='color:{color}'>{label}</span></div>"
        f"<div class='answer'>{html.escape(result['answer'])}</div>{sources_html(result)}"
        f"{films_html(film_ids(result)[:5])}"
        f"<div class='chips'><span class='chip'>{tokens} tokens</span>"
        f"<span class='chip'>{result['latency_s']:.2f} s</span>"
        f"<span class='chip'>{calls} appel{'s' if calls > 1 else ''} au LLM</span></div></div>",
        unsafe_allow_html=True)
    with st.expander("Détails de l'exécution"):
        for step in result["steps"]:
            if step["type"] == "llm":
                line = f"LLM · {step['total_tokens']} tokens · {step['latency_s']} s"
            elif step["type"] == "retrieval":
                line = f"Recherche · {', '.join(step['results'])} · {step['latency_s']} s"
            elif step["type"] == "tool":
                conf = {True: " · confirmé", False: " · refusé"}.get(step["confirmed"], "")
                kind = "écriture" if step["effect"] == "write" else "lecture"
                line = (f"Outil {step['name']} ({kind}) "
                        f"{json.dumps(step['arguments'], ensure_ascii=False)}{conf} · {step['latency_s']} s")
            elif step["type"] == "guard":
                line = f"Garde-fou · {step['message']}"
            else:
                line = f"Incident · {step.get('message') or step.get('reason') or step}"
            st.markdown(f"<div class='step'>{html.escape(line)}</div>", unsafe_allow_html=True)


def log_trace(level, question, result):
    # Trace de chaque exécution de l'interface (exigée par le sujet), en JSONL.
    config.TRACES_DIR.mkdir(exist_ok=True)
    with (config.TRACES_DIR / "app_traces.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": time.time(), "level": level, "model": config.LLM_MODEL,
                            "question": question, "status": result["status"],
                            "total_tokens": result["total_tokens"], "latency_s": result["latency_s"],
                            "steps": result["steps"]}, ensure_ascii=False, default=str) + "\n")


# État de la session (conservé entre deux interactions)
for key, default in {"history": [], "approved": set(), "denied": set(), "pending": None,
                     "queued": None}.items():
    st.session_state.setdefault(key, default)
if "rail" not in st.session_state:          # une sélection d'affiches par session
    st.session_state.rail = random.sample(corpus_ids(), RAIL_SIZE)

# Clic sur une affiche de l'accueil : la page revient avec ?film=<tmdb_id>
clicked = st.query_params.get("film")
if clicked and clicked.isdigit():
    film = movie_details(int(clicked))
    if film:
        st.session_state.queued = (f"Parle-moi du film {film['title']} ({film['year']}) : "
                                   f"de quoi parle-t-il et qui l'a réalisé ?")
    st.query_params.clear()

# Barre latérale
with st.sidebar:
    st.markdown("<div class='brand'>Cinéphile</div>"
                "<div class='tagline'>L'assistant cinéma qui lit, agit et se mesure.</div>",
                unsafe_allow_html=True)
    level = st.radio("Niveau", sorted(LEVELS), index=len(LEVELS) - 1,
                     format_func=lambda n: f"{n} · {LEVEL_NAMES.get(n, '')}")
    model = st.selectbox("Modèle", MODELS,
                         index=MODELS.index(config.LLM_MODEL) if config.LLM_MODEL in MODELS else 0,
                         help="gpt-oss-20b pour tester ; gpt-oss-120b est le modèle de l'évaluation officielle.")
    config.LLM_MODEL = model           # llm.py relit cette valeur à chaque appel
    if st.button("Nouvelle conversation", width="stretch"):
        st.session_state.history = []
        st.rerun()
    st.divider()
    st.caption("Données et images : TMDB. Ce produit utilise l'API TMDB sans être approuvé "
               "ni certifié par TMDB. Résumés : Wikipédia (CC BY-SA).")

tab_chat, tab_duel, tab_list, tab_results = st.tabs(["Chat", "Mode duel", "Ma liste", "Résultats"])

# Onglet Chat
with tab_chat:
    MEMORY_TURNS = 3                   # échanges précédents transmis à l'agent (mémoire courte)

    def conversation(lvl):
        # Derniers échanges du même niveau, pour comprendre « celui de 2026 ».
        turns = [t for t in st.session_state.history if t["level"] == lvl][-MEMORY_TURNS:]
        messages = []
        for t in turns:
            messages += [{"role": "user", "content": t["question"]},
                         {"role": "assistant", "content": t["result"]["answer"]}]
        return messages

    def run(question, lvl):
        try:
            if lvl in TASK_LEVELS:
                result = LEVELS[lvl](question, confirm=ui_confirm, history=conversation(lvl))
            else:
                result = LEVELS[lvl](question, confirm=ui_confirm)
        except NeedConfirmation as need:
            st.session_state.pending = {"question": question, "level": lvl, "action": need.action}
            return
        st.session_state.pending = None
        st.session_state.approved, st.session_state.denied = set(), set()
        st.session_state.history.append({"question": question, "level": lvl, "result": result})
        log_trace(lvl, question, result)

    pending = st.session_state.pending

    if not st.session_state.history and not pending:
        st.markdown("<div class='hero'><h1>Que veux-tu <span>regarder</span> ce soir ?</h1>"
                    "<p>Pose une question sur un film, demande une recommandation, "
                    "ou laisse l'agent gérer ta liste « à voir ».</p></div>", unsafe_allow_html=True)
        for col, example in zip(st.columns(len(EXAMPLES)), EXAMPLES):
            if col.button(example, width="stretch"):
                st.session_state.queued = example
                st.rerun()

    for turn in st.session_state.history:
        st.markdown(f"<div class='question'>{html.escape(turn['question'])}</div>", unsafe_allow_html=True)
        show_result(turn["result"], turn["level"])

    if pending:
        st.markdown(f"<div class='question'>{html.escape(pending['question'])}</div>", unsafe_allow_html=True)
        args = pending["action"]["arguments"]
        film = movie_details(args.get("tmdb_id")) if args.get("tmdb_id") else None
        verb = "Ajouter" if args.get("action") == "add" else "Retirer"
        where = "à ta liste" if verb == "Ajouter" else "de ta liste"
        what = f"{film['title']} ({film['year']})" if film else f"le film {args.get('tmdb_id')}"
        img = f"<img src='{POSTER_URL}{film['poster']}'>" if film and film["poster"] else ""
        st.markdown(f"<div class='confirm'>{img}<div><div class='label'>Confirmation requise</div>"
                    f"<div class='what'>{verb} « {html.escape(what)} » {where} ?</div>"
                    f"<div style='opacity:.6;font-size:.85rem'>L'agent attend ton accord avant d'agir.</div>"
                    f"</div></div>", unsafe_allow_html=True)
        ok, cancel, _ = st.columns([1, 1, 3])
        if ok.button("Confirmer", type="primary", width="stretch"):
            st.session_state.approved.add(action_key(pending["action"]))
            with st.spinner("L'agent reprend…"):
                run(pending["question"], pending["level"])
            st.rerun()
        if cancel.button("Annuler", width="stretch"):
            st.session_state.denied.add(action_key(pending["action"]))
            with st.spinner("L'agent reprend…"):
                run(pending["question"], pending["level"])
            st.rerun()

    question = st.chat_input("Pose une question sur un film, ou demande de modifier ta liste…",
                             disabled=pending is not None) or st.session_state.queued
    if not st.session_state.history and not pending and not question:
        st.markdown("<div class='rail-title'>Dans le corpus</div>"
                    "<div class='rail-sub'>Clique sur une affiche pour interroger l'assistant sur ce film.</div>"
                    + rail_html(st.session_state.rail), unsafe_allow_html=True)
    if question:
        st.session_state.queued = None
        st.session_state.approved, st.session_state.denied = set(), set()
        with st.spinner("Réflexion…"):
            run(question, level)
        st.rerun()

# Onglet Mode duel
with tab_duel:
    duel_levels = [n for n in (0, 1, 2, 3) if n in LEVELS]
    st.markdown(f"<div class='section-title'>La même question, {len(duel_levels)} niveaux</div>",
                unsafe_allow_html=True)
    st.caption("Compare tous les niveaux sur une même question. "
               "En mode duel, l'agent n'exécute aucune action sur ta liste.")
    q_col, b_col = st.columns([5, 1])
    duel_q = q_col.text_input("Question", placeholder="Qui a composé la musique d'Interstellar ?",
                              label_visibility="collapsed")
    if b_col.button("Lancer", type="primary", width="stretch") and duel_q:
        cols = st.columns(len(duel_levels), gap="small")
        for col, lvl in zip(cols, duel_levels):
            with col:
                with st.spinner(f"Niveau {lvl}…"):
                    result = LEVELS[lvl](duel_q, confirm=lambda action: False)
                log_trace(lvl, duel_q, result)
                show_result(result, lvl)

# Onglet Ma liste
with tab_list:
    ids = Watchlist().load()
    st.markdown(f"<div class='section-title'>Ma liste « à voir »</div>", unsafe_allow_html=True)
    st.caption(f"{len(ids)} film{'s' if len(ids) > 1 else ''} · ajoutés par l'agent, avec ta confirmation")
    if not ids:
        st.info("Ta liste est vide. Demande à l'agent (niveau 2) : « Ajoute Inception à ma liste ».")
    else:
        st.markdown(films_html(ids, wall=True), unsafe_allow_html=True)

# Onglet Résultats
with tab_results:
    st.markdown("<div class='section-title'>Résultats de l'évaluation</div>", unsafe_allow_html=True)
    summary_path = config.RESULTS_DIR / "summary.json"
    if not summary_path.exists():
        st.info("Aucun résultat : lance d'abord `python eval.py`.")
    else:
        df = pd.DataFrame(json.loads(summary_path.read_text(encoding="utf-8"))).sort_values("level")
        df["Niveau"] = df["level"].map(lambda n: f"{n} · {LEVEL_NAMES.get(n, '')}")
        st.caption(f"Modèle évalué : {df.get('modèle', pd.Series(['openai/gpt-oss-120b'])).dropna().iloc[0]}"
                   " (Groq) · « — » : métrique non applicable à ce niveau.")

        def pct(v):
            return "—" if pd.isna(v) else f"{v * 100:.0f} %"

        # Cartes de synthèse : premier et dernier niveau évalués
        first, last = df.iloc[0], df.iloc[-1]
        kpis = [("Abstention", pct(first["abstention"]), f"→ {pct(last['abstention'])} au niveau {last['level']}"),
                ("Exactitude", pct(last["exactitude"]), f"niveau {last['level']}"),
                ("Tâches réussies", pct(df["succès_tâches"].dropna().iloc[-1]) if df["succès_tâches"].notna().any() else "—",
                 "pass^3 " + (pct(df["pass^3"].dropna().iloc[-1]) if df["pass^3"].notna().any() else "—")),
                ("Coût", f"×{last['tokens_moyens'] / first['tokens_moyens']:.1f}",
                 f"tokens, niveau {last['level']} vs {first['level']}")]
        st.markdown("<div class='kpis'>" + "".join(
            f"<div class='kpi'><div class='k-label'>{a}</div><div class='k-value'>{b}</div>"
            f"<div class='k-sub'>{c}</div></div>" for a, b, c in kpis) + "</div>", unsafe_allow_html=True)

        rates = {"recall@5": "Recall@k", "exactitude": "Exactitude", "source_citée": "Sources citées",
                 "abstention": "Abstention", "ambiguës": "Demandes ambiguës",
                 "succès_tâches": "Succès des tâches", "pass^3": "pass^3"}
        rates = {k: v for k, v in rates.items() if k in df.columns}
        table = pd.DataFrame({"Niveau": df["Niveau"]})
        for col, name in rates.items():
            table[name] = df[col].map(pct)
        table["Tokens / requête"] = df["tokens_moyens"].map(lambda v: f"{v:,.0f}".replace(",", " "))
        table["Latence"] = df["latence_moyenne_s"].map(lambda v: f"{v:.2f} s")
        st.dataframe(table.set_index("Niveau"), width="stretch")

        palette = ["#6b7280", "#F5A3A8", RED, "#8B0A12"]
        quality = df.rename(columns=rates).melt(id_vars="Niveau", value_vars=list(rates.values()),
                                                var_name="Métrique", value_name="Score").dropna()
        layout = dict(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(family="Inter", color="#e5e5e5"), legend_title_text="",
                      xaxis_title="", yaxis_title="", margin=dict(t=50, l=10, r=10, b=10))
        c1, c2 = st.columns([3, 2], gap="large")
        fig = px.bar(quality, x="Métrique", y="Score", color="Niveau", barmode="group",
                     range_y=[0, 1], color_discrete_sequence=palette, title="Qualité par niveau")
        fig.update_layout(**layout, yaxis_tickformat=".0%")
        c1.plotly_chart(fig, width="stretch", theme=None)
        fig = px.bar(df, x="Niveau", y="tokens_moyens", text="tokens_moyens", color="Niveau",
                     color_discrete_sequence=palette, title="Coût : tokens moyens par requête")
        fig.update_layout(**layout, showlegend=False)
        c2.plotly_chart(fig, width="stretch", theme=None)
