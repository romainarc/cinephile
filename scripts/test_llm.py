"""Test rapide : vérifie que la clé et le modèle fonctionnent."""
from cinephile.llm import chat

result = chat([
    {"role": "system", "content": "Tu es un assistant cinéma. Réponds en une phrase."},
    {"role": "user", "content": "Qui a réalisé le film Inception ?"},
])

print("Réponse :", result["content"])
print(f"Tokens : {result['total_tokens']}  |  Latence : {result['latency_s']} s")