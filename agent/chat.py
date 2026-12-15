import os
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
client = OpenAI(base_url="https://openrouter.ai/api/v1", api_key=os.environ["OPENROUTER_API_KEY"])
MODEL = os.environ["LLM_MODEL"]

# Chemin construit depuis l'emplacement de chat.py : marche quel que soit le dossier de lancement.
SYSTEM_PROMPT_PATH = Path(__file__).parent / "prompts" / "system.md"


def main():
    print("ShopAssist — tape 'quit' pour sortir.")
    # Historique de la conversation : créé une seule fois, il persiste entre les tours.
    # Le prompt système est toujours le premier message de l'historique.
    system_prompt = SYSTEM_PROMPT_PATH.read_text(encoding="utf-8")
    messages = [{"role": "system", "content": system_prompt}]
    # Cumul des tokens consommés depuis le début de la conversation.
    total_conversation_tokens = 0
    while True:
        user_input = input("\nVous : ").strip()
        if user_input.lower() == "quit":
            break
        if not user_input:
            continue

        # On ajoute le message du client, puis on envoie TOUT l'historique au modèle.
        messages.append({"role": "user", "content": user_input})
        print(f"[DEBUG] rôles envoyés : {[m['role'] for m in messages]}")
        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
        )
        reply = response.choices[0].message.content

        # On garde la réponse dans l'historique pour que le modèle s'en souvienne au tour suivant.
        messages.append({"role": "assistant", "content": reply})
        print(f"\nShopAssist : {reply}")

        # Consommation de tokens de cet appel (usage peut manquer selon le fournisseur).
        usage = response.usage
        if usage is None:
            print("[TOKENS] usage non disponible")
        else:
            total_conversation_tokens += usage.total_tokens
            print(
                f"[TOKENS] entrée: {usage.prompt_tokens} | sortie: {usage.completion_tokens} "
                f"| total appel: {usage.total_tokens} | cumul conversation: {total_conversation_tokens}"
            )


if __name__ == "__main__":
    main()