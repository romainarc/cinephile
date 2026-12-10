"""Configuration du projet qui lit les clés et les réglages dans le fichier .env."""
import os
from pathlib import Path

from dotenv import load_dotenv

# Dossier racine du projet (cinephile-genai/), calculé à partir de ce fichier
ROOT = Path(__file__).resolve().parent.parent

# Charge les variables du fichier .env dans l'environnement
load_dotenv(ROOT / ".env")

# Clés et modèle
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-6-luna")   # imposé par le prof
TMDB_API_KEY = os.getenv("TMDB_API_KEY")
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY")
SERPER_API_KEY = os.getenv("SERPER_API_KEY")

#Dossiers
DATA_DIR = ROOT / "data"
RESULTS_DIR = ROOT / "results"
TRACES_DIR = ROOT / "traces"
TESTS_PATH = DATA_DIR / "tests.jsonl"

LLM_BASE_URL = os.getenv("LLM_BASE_URL")  # vide = OpenAI ; sinon API compatible (Mistral...)
