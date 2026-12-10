"""Pose une question à un niveau, depuis le terminal.

Exemple : python -m scripts.ask --level 0 "Qui a réalisé Inception ?"
"""
import argparse
import json

from cinephile.levels import LEVELS

parser = argparse.ArgumentParser()
parser.add_argument("question")
parser.add_argument("--level", type=int, default=0, choices=sorted(LEVELS))
args = parser.parse_args()

result = LEVELS[args.level](args.question)
print(f"[{result['status']}] {result['answer']}")
for src in result.get("sources_detail", []):
    print(f"  Source [{src['id']}] {src['title']} - {src['url']}")
if result.get("invalid_sources"):
    print("⚠️  Sources citées mais absentes des passages :", result["invalid_sources"])
print(f"Tokens : {result['total_tokens']} | Latence : {result['latency_s']} s | Appels LLM : {result['llm_calls']}")
if result["format_error"]:
    print("⚠️  Le LLM n'a pas respecté le format JSON")
print("\nTrace :", json.dumps(result["steps"], ensure_ascii=False))
