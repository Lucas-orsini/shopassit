"""Point d'entrée de ShopAssist (jour 3, tool calling natif).

Lancement : uv run python agent/chat.py
"""

from pathlib import Path

# Lancé avec "uv run python agent/chat.py", Python ajoute le dossier agent/ à sys.path :
# loop.py, qui est à côté de ce fichier, s'importe donc directement.
from loop import run_agent

# Chemin construit depuis l'emplacement de ce fichier : marche quel que soit le dossier de lancement.
SYSTEM_PROMPT_PATH = Path(__file__).parent / "prompts" / "system.md"


def main():
    print("ShopAssist — tape 'quit' pour sortir.")
    # Historique de la conversation : créé une seule fois, il persiste entre les questions.
    # Le prompt système est toujours le premier message.
    system_prompt = SYSTEM_PROMPT_PATH.read_text(encoding="utf-8")
    messages = [{"role": "system", "content": system_prompt}]

    while True:
        user_input = input("\nVous : ").strip()
        if user_input.lower() == "quit":
            break
        if not user_input:
            continue

        # On ajoute la question du client, puis l'agent travaille (outils compris) jusqu'à sa réponse.
        messages.append({"role": "user", "content": user_input})
        answer = run_agent(messages)
        print(f"\nShopAssist : {answer}")


if __name__ == "__main__":
    main()
