"""Point d'entrée de ShopAssist (jour 3, tool calling natif).

Lancement : uv run python agent/chat.py
"""

from pathlib import Path

# Lancé avec "uv run python agent/chat.py", Python ajoute le dossier agent/ à sys.path :
# loop.py et memory.py, qui sont à côté de ce fichier, s'importent donc directement.
from loop import log, run_agent
from memory import COMPACT_THRESHOLD, compact, estimate_tokens

# Chemin construit depuis l'emplacement de ce fichier : marche quel que soit le dossier de lancement.
SYSTEM_PROMPT_PATH = Path(__file__).parent / "prompts" / "system.md"


def main():
    print("ShopAssist — tape 'quit' pour sortir.")
    # Historique de la conversation : créé une seule fois, il persiste entre les questions.
    # Le prompt système est toujours le premier message.
    system_prompt = SYSTEM_PROMPT_PATH.read_text(encoding="utf-8")
    messages = [{"role": "system", "content": system_prompt}]
    # Repères pour choisir un seuil : le prompt système n'est jamais compacté.
    log(f"[Mémoire] Prompt système : ~{estimate_tokens(messages)} tokens estimés | seuil de compaction : {COMPACT_THRESHOLD}")

    while True:
        user_input = input("\nVous : ").strip()
        if user_input.lower() == "quit":
            break
        if not user_input:
            continue

        # On ajoute la question du client, puis l'agent travaille (outils compris) jusqu'à sa réponse.
        messages.append({"role": "user", "content": user_input})
        # Compaction éventuelle, uniquement ici : jamais au milieu d'un enchaînement d'outils.
        messages = compact(messages)
        answer = run_agent(messages)
        print(f"\nShopAssist : {answer}")


if __name__ == "__main__":
    main()
