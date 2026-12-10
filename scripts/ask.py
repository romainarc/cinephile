"""Pose une question à un niveau, depuis le terminal.

Exemple : python -m scripts.ask --level 2 "Ajoute Inception à ma liste"
"""
import argparse
import json

from cinephile.levels import LEVELS

parser = argparse.ArgumentParser()
parser.add_argument("question")
parser.add_argument("--level", type=int, default=0, choices=sorted(LEVELS))
args = parser.parse_args()

def confirm(action):
    """Demande la confirmation dans le terminal avant toute action irréversible."""
    reply = input(f"\n>>> {action['description']} : confirmer ? (o/n) ")
    return reply.strip().lower().startswith("o")


result = LEVELS[args.level](args.question, confirm=confirm)
print(f"[{result['status']}] {result['answer']}")
for src in result.get("sources_detail", []):
    print(f"  Source [{src['id']}] {src['title']} - {src['url']}")
if result.get("invalid_sources"):
    print("⚠️  Sources citées mais absentes des passages :", result["invalid_sources"])
print(f"Tokens : {result['total_tokens']} | Latence : {result['latency_s']} s | Appels LLM : {result['llm_calls']}")
if result["format_error"]:
    print("⚠️  Le LLM n'a pas respecté le format JSON")
print("\nTrace :")
for step in result["steps"]:
    print("  ", json.dumps(step, ensure_ascii=False))
