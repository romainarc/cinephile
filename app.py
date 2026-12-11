"""Interface Streamlit de Cinéphile.

Lancement :  streamlit run app.py

Onglets :
  - Chat       : poser une question au niveau choisi (réponse, sources, coûts, trace)
  - Mode duel  : la même question posée aux niveaux 0, 1 et 2 côte à côte
  - Ma liste   : la liste « à voir », avec les affiches
  - Résultats  : le tableau d'évaluation produit par eval.py
"""
import html
import json
import time

import pandas as pd
import plotly.express as px
import streamlit as st

from cinephile import config, tmdb
from cinephile.levels import LEVELS
from cinephile.retriever import get_retriever
from cinephile.tools import Watchlist

st.set_page_config(page_title="Cinéphile", page_icon="🎬", layout="wide")

LEVEL_NAMES = {0: "Niveau 0 · LLM seul", 1: "Niveau 1 · RAG", 2: "Niveau 2 · Agent", 3: "Niveau 3 · Extension"}
STATUS = {"answer": ("Réponse", "#1f9d55"), "abstain": ("Abstention", "#d97706"),
          "clarify": ("Question de précision", "#2563eb"), "refuse": ("Refus", "#dc2626")}
POSTER_URL = "https://image.tmdb.org/t/p/w342"
MODELS = ["openai/gpt-oss-20b", "openai/gpt-oss-120b"]
RED = "#E50914"

# ------------------------------------------------------------------ Style
st.markdown(f"""
<style>
.block-container {{padding-top: 2rem; max-width: 1200px;}}
/* Onglets : plus grands, sans icônes */
.stTabs [data-baseweb="tab"] p {{font-size: 1.2rem; font-weight: 600;}}
.stTabs [data-baseweb="tab-list"] {{gap: 2rem;}}
/* Question de l'utilisateur */
.question {{background: rgba(229, 9, 20, .10); border: 1px solid rgba(229, 9, 20, .25);
           border-radius: 14px; padding: .75rem 1.1rem; margin: 1.6rem 0 .8rem auto;
           width: fit-content; max-width: 75%; font-size: 1.05rem;}}
/* Réponse */
.level-tag {{font-size: .78rem; letter-spacing: .04em; text-transform: uppercase; opacity: .6;}}
.status {{display: inline-block; padding: .15rem .65rem; border-radius: 999px; font-size: .8rem;
         font-weight: 600; color: white; margin: .35rem 0 .5rem;}}
.answer {{font-size: 1.08rem; line-height: 1.6; margin-bottom: .4rem;}}
.sources a {{font-size: .9rem; margin-right: 1.2rem;}}
.costs {{font-size: .82rem; opacity: .6; margin-top: .4rem;}}
/* Affiches */
.films {{display: flex; flex-wrap: wrap; gap: 1.1rem; margin: .8rem 0;}}
.film {{width: 130px;}}
.film img {{width: 100%; border-radius: 10px; box-shadow: 0 6px 18px rgba(0,0,0,.35);
           transition: transform .2s;}}
.film img:hover {{transform: scale(1.04);}}
.film .title {{font-weight: 600; font-size: .9rem; margin-top: .45rem; line-height: 1.2;}}
.film .meta {{font-size: .78rem; opacity: .6;}}
.films.big .film {{width: 170px;}}
/* Trace */
.step {{font-family: monospace; font-size: .8rem; opacity: .85; margin: .15rem 0;}}
/* Confirmation */
.confirm {{border: 1px solid #d97706; background: rgba(217, 119, 6, .10); border-radius: 12px;
          padding: .8rem 1.1rem; margin: .6rem 0;}}
h1, h2, h3 {{letter-spacing: -.01em;}}
</style>""", unsafe_allow_html=True)


# ------------------------------------------------------------------ Chargements (une seule fois)
@st.cache_resource(show_spinner="Chargement du moteur de recherche…")
def load_retriever():
    return get_retriever()


@st.cache_data(show_spinner=False)
def movie_details(tmdb_id):
    """Fiche d'un film (affiche, titre, année, note), via le cache disque de tmdb.py."""
    try:
        m = tmdb.get(f"/movie/{tmdb_id}")
    except Exception:
        return None
    return {"tmdb_id": m["id"], "title": m["title"], "year": (m.get("release_date") or "")[:4],
            "vote": m.get("vote_average"), "poster": m.get("poster_path")}


load_retriever()


# ------------------------------------------------------------------ Confirmation des actions
class NeedConfirmation(Exception):
    """Levée quand l'agent veut agir : on interrompt l'exécution pour demander à l'utilisateur."""

    def __init__(self, action):
        self.action = action


def action_key(action):
    return json.dumps({"tool": action["tool"], "arguments": action["arguments"]}, sort_keys=True)


def ui_confirm(action):
    """Fonction de confirmation passée à l'agent : réponse connue si l'utilisateur a déjà
    tranché, sinon on interrompt tout pour afficher les boutons Confirmer / Annuler."""
    key = action_key(action)
    if key in st.session_state.approved:
        return True
    if key in st.session_state.denied:
        return False
    raise NeedConfirmation(action)


# ------------------------------------------------------------------ Affichage
def film_ids(result):
    """Films cités en source (« tmdb:27205 » ou « 27205-3 »), sans doublon."""
    ids = []
    for s in map(str, result.get("sources", [])):
        raw = s.split(":", 1)[1] if s.startswith("tmdb:") else s.split("-")[0]
        if raw.isdigit() and int(raw) not in ids:
            ids.append(int(raw))
    return ids


def films_html(ids, big=False, with_vote=True):
    cards = []
    for tmdb_id in ids:
        film = movie_details(tmdb_id)
        if not film:
            continue
        img = f"<img src='{POSTER_URL}{film['poster']}'>" if film["poster"] else ""
        meta = film["year"] + (f" · ★ {film['vote']:.1f}" if with_vote and film["vote"] else "")
        cards.append(f"<div class='film'>{img}<div class='title'>{html.escape(film['title'])}</div>"
                     f"<div class='meta'>{meta}</div></div>")
    return f"<div class='films{' big' if big else ''}'>{''.join(cards)}</div>" if cards else ""


def sources_html(result):
    """Un seul lien par film, même si plusieurs passages ont été cités."""
    links, seen = [], set()
    for src in result.get("sources_detail", []):
        if src["url"] not in seen:
            seen.add(src["url"])
            links.append(f"<a href='{src['url']}' target='_blank'>{html.escape(src['title'])} — Wikipédia</a>")
    for s in map(str, result.get("sources", [])):
        if s.startswith("tmdb:") and s not in seen:
            seen.add(s)
            film = movie_details(int(s[5:])) or {"title": s}
            links.append(f"<a href='https://www.themoviedb.org/movie/{s[5:]}' target='_blank'>"
                         f"{html.escape(film['title'])} — TMDB</a>")
    return f"<div class='sources'>Source : {''.join(links)}</div>" if links else ""


def show_result(result, level=None):
    label, color = STATUS.get(result["status"], (result["status"], "#6b7280"))
    tag = f"<div class='level-tag'>{LEVEL_NAMES.get(level, '')}</div>" if level is not None else ""
    calls = result["llm_calls"]
    st.markdown(
        f"{tag}<span class='status' style='background:{color}'>{label}</span>"
        f"<div class='answer'>{html.escape(result['answer'])}</div>"
        f"{sources_html(result)}{films_html(film_ids(result)[:4])}"
        f"<div class='costs'>{result['total_tokens']:,} tokens · {result['latency_s']:.2f} s · "
        f"{calls} appel{'s' if calls > 1 else ''} au LLM</div>".replace(",", " "),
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
            else:
                line = f"Incident · {step.get('message') or step.get('reason') or step}"
            st.markdown(f"<div class='step'>{html.escape(line)}</div>", unsafe_allow_html=True)


def log_trace(level, question, result):
    """Trace de chaque exécution de l'interface (exigée par le sujet), en JSONL."""
    config.TRACES_DIR.mkdir(exist_ok=True)
    with (config.TRACES_DIR / "app_traces.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": time.time(), "level": level, "model": config.LLM_MODEL,
                            "question": question, "status": result["status"],
                            "total_tokens": result["total_tokens"], "latency_s": result["latency_s"],
                            "steps": result["steps"]}, ensure_ascii=False, default=str) + "\n")


# ------------------------------------------------------------------ État de la session
for key, default in {"history": [], "approved": set(), "denied": set(), "pending": None}.items():
    st.session_state.setdefault(key, default)

# ------------------------------------------------------------------ Barre latérale
with st.sidebar:
    st.markdown("# 🎬 Cinéphile")
    st.caption("Un assistant cinéma qui lit, agit et se mesure.")
    level = st.radio("Niveau", sorted(LEVELS), format_func=lambda n: LEVEL_NAMES.get(n, str(n)),
                     index=len(LEVELS) - 1)
    model = st.selectbox("Modèle", MODELS,
                         index=MODELS.index(config.LLM_MODEL) if config.LLM_MODEL in MODELS else 0,
                         help="gpt-oss-20b pour tester ; gpt-oss-120b est le modèle de l'évaluation officielle.")
    config.LLM_MODEL = model           # llm.py relit cette valeur à chaque appel
    if st.button("Effacer la conversation", width="stretch"):
        st.session_state.history = []
        st.rerun()
    st.divider()
    st.caption("Données et images : TMDB. Ce produit utilise l'API TMDB sans être approuvé "
               "ni certifié par TMDB. Résumés : Wikipédia (CC BY-SA).")

tab_chat, tab_duel, tab_list, tab_results = st.tabs(["Chat", "Mode duel", "Ma liste", "Résultats"])

# ------------------------------------------------------------------ Onglet Chat
with tab_chat:
    if not st.session_state.history and not st.session_state.pending:
        st.markdown("### Que veux-tu savoir ?")
        st.caption("Exemples : « Qui a composé la musique d'Interstellar ? » · "
                   "« Ajoute Parasite à ma liste » · « Un bon film de science-fiction des années 2010 ? »")

    for turn in st.session_state.history:
        st.markdown(f"<div class='question'>{html.escape(turn['question'])}</div>", unsafe_allow_html=True)
        show_result(turn["result"], turn["level"])

    def run(question, lvl):
        try:
            result = LEVELS[lvl](question, confirm=ui_confirm)
        except NeedConfirmation as need:
            st.session_state.pending = {"question": question, "level": lvl, "action": need.action}
            return
        st.session_state.pending = None
        st.session_state.approved, st.session_state.denied = set(), set()
        st.session_state.history.append({"question": question, "level": lvl, "result": result})
        log_trace(lvl, question, result)

    pending = st.session_state.pending
    if pending:
        st.markdown(f"<div class='question'>{html.escape(pending['question'])}</div>", unsafe_allow_html=True)
        tmdb_id = pending["action"]["arguments"].get("tmdb_id")
        film = movie_details(tmdb_id) if tmdb_id else None
        verb = "Ajouter" if pending["action"]["arguments"].get("action") == "add" else "Retirer"
        what = f"« {film['title']} » ({film['year']})" if film else f"le film {tmdb_id}"
        where = "à" if verb == "Ajouter" else "de"
        st.markdown(f"<div class='confirm'><b>Confirmation requise</b> — {verb} {html.escape(what)} "
                    f"{where} ta liste « à voir » ?</div>{films_html([tmdb_id] if film else [])}",
                    unsafe_allow_html=True)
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
                             disabled=pending is not None)
    if question:
        st.session_state.approved, st.session_state.denied = set(), set()
        with st.spinner("Réflexion…"):
            run(question, level)
        st.rerun()

# ------------------------------------------------------------------ Onglet Mode duel
with tab_duel:
    st.markdown("### La même question, trois niveaux")
    st.caption("En mode duel, l'agent n'exécute aucune action sur ta liste : "
               "toute action est refusée automatiquement.")
    duel_q = st.text_input("Question", placeholder="Qui a composé la musique d'Interstellar ?",
                           label_visibility="collapsed")
    if st.button("Lancer le duel", type="primary") and duel_q:
        cols = st.columns(3, gap="large")
        for col, lvl in zip(cols, [0, 1, 2]):
            with col:
                with st.spinner("…"):
                    result = LEVELS[lvl](duel_q, confirm=lambda action: False)
                log_trace(lvl, duel_q, result)
                show_result(result, lvl)

# ------------------------------------------------------------------ Onglet Ma liste
with tab_list:
    ids = Watchlist().load()
    st.markdown(f"### Ma liste « à voir » · {len(ids)} film{'s' if len(ids) > 1 else ''}")
    if not ids:
        st.info("Ta liste est vide. Demande à l'agent (niveau 2) : « Ajoute Inception à ma liste ».")
    else:
        st.markdown(films_html(ids, big=True, with_vote=False), unsafe_allow_html=True)

# ------------------------------------------------------------------ Onglet Résultats
with tab_results:
    st.markdown("### Résultats de l'évaluation")
    summary_path = config.RESULTS_DIR / "summary.json"
    if not summary_path.exists():
        st.info("Aucun résultat : lance d'abord `python eval.py`.")
    else:
        df = pd.DataFrame(json.loads(summary_path.read_text(encoding="utf-8")))
        df["Niveau"] = df["level"].map(LEVEL_NAMES)
        rates = {"recall@5": "Recall@5", "exactitude": "Exactitude", "source_citée": "Sources citées",
                 "abstention": "Abstention", "ambiguës": "Demandes ambiguës",
                 "succès_tâches": "Succès des tâches", "pass^3": "pass^3"}
        table = pd.DataFrame({"Niveau": df["Niveau"]})
        for col, name in rates.items():
            table[name] = df[col].map(lambda v: "—" if pd.isna(v) else f"{v * 100:.0f} %")
        table["Tokens / requête"] = df["tokens_moyens"].map(lambda v: f"{v:,.0f}".replace(",", " "))
        table["Latence"] = df["latence_moyenne_s"].map(lambda v: f"{v:.2f} s")
        table["Cas"] = df["cas"]
        st.dataframe(table.set_index("Niveau"), width="stretch")
        st.caption("Modèle évalué : openai/gpt-oss-120b (Groq) · "
                   "« — » : métrique non applicable à ce niveau.")

        palette = [RED, "#F5A3A8", "#8B0A12", "#9CA3AF"]
        quality = df.rename(columns=rates).melt(id_vars="Niveau", value_vars=list(rates.values()),
                                                var_name="Métrique", value_name="Score").dropna()
        c1, c2 = st.columns(2, gap="large")
        fig = px.bar(quality, x="Métrique", y="Score", color="Niveau", barmode="group",
                     range_y=[0, 1], color_discrete_sequence=palette, title="Qualité par niveau")
        fig.update_layout(legend_title_text="", yaxis_tickformat=".0%", xaxis_title="", yaxis_title="")
        c1.plotly_chart(fig, width="stretch")
        fig = px.bar(df, x="Niveau", y="tokens_moyens", text="tokens_moyens",
                     color_discrete_sequence=[RED], title="Coût : tokens moyens par requête")
        fig.update_layout(xaxis_title="", yaxis_title="")
        c2.plotly_chart(fig, width="stretch")
