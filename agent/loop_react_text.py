# VERSION FIGÉE DU JOUR 2 (boucle ReAct en texte brut) : à ne plus modifier.
# Sert de référence pour les comparaisons avec les versions suivantes.
# Lancement : uv run python agent/loop_react_text.py

import os
import re
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI

# Lancé avec "uv run python agent/loop_react_text.py", Python ajoute le dossier agent/ à sys.path :
# tools_react_text.py, qui est à côté de ce fichier, s'importe donc directement.
from tools_react_text import get_order_status

load_dotenv()
client = OpenAI(base_url="https://openrouter.ai/api/v1", api_key=os.environ["OPENROUTER_API_KEY"])
MODEL = os.environ["LLM_MODEL"]

# Chemin construit depuis l'emplacement de ce fichier : marche quel que soit le dossier de lancement.
SYSTEM_PROMPT_PATH = Path(__file__).parent / "prompts" / "system_react_text.md"

# Registre des outils : le nom écrit par le modèle -> la fonction Python à appeler.
TOOLS = {"get_order_status": get_order_status}

# Nombre maximal d'appels au modèle pour UNE question du client.
MAX_STEPS = 5

# Une ligne entière de la forme "Action: nom_outil[argument]" (re.MULTILINE : ^ et $ = début/fin de ligne).
ACTION_RE = re.compile(r"^[ \t]*Action:[ \t]*(\w+)\[(.*)\][ \t]*$", re.MULTILINE)

FINAL_ANSWER = "Final Answer:"
FALLBACK_ANSWER = "Je n'ai pas pu traiter votre demande. Elle va être transmise à notre service client."
FORMAT_ERROR = "Observation: Format invalide. Réponds avec Thought: puis Action: ou Final Answer:."

# Cumul des tokens depuis le début de la conversation, tous appels confondus.
total_conversation_tokens = 0


def call_model(messages):
    """Envoie tout l'historique au modèle, affiche les tokens et renvoie le texte produit."""
    global total_conversation_tokens

    print(f"[DEBUG] rôles envoyés : {[m['role'] for m in messages]}")
    response = client.chat.completions.create(
        model=MODEL,
        messages=messages,
    )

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

    # content peut être None (réponse vide) : on le remplace par "" pour ne pas planter plus loin.
    return response.choices[0].message.content or ""


def run_tool(name, argument):
    """Exécute un outil du registre et renvoie toujours une chaîne (le résultat ou un message d'erreur)."""
    if name not in TOOLS:
        return f"Outil inconnu : {name}. Outils disponibles : {', '.join(TOOLS)}"
    try:
        return TOOLS[name](argument)
    except Exception as error:
        return f"Erreur lors de l'exécution de l'outil : {error}"


def run_agent(messages):
    """Traite UNE question du client (déjà dans messages) avec la boucle ReAct et renvoie la réponse finale."""
    for _ in range(MAX_STEPS):
        reply = call_model(messages)
        print(f"[DEBUG] Modèle : {reply}")

        # 1. Une Action ? Elle est prioritaire sur tout le reste.
        action = ACTION_RE.search(reply)
        if action:
            # On coupe juste après la ligne Action : une éventuelle Observation inventée
            # ou un Final Answer écrit trop tôt par le modèle sont jetés.
            messages.append({"role": "assistant", "content": reply[: action.end()]})

            tool_name, argument = action.group(1), action.group(2)
            observation = f"Observation: {run_tool(tool_name, argument)}"

            # L'Observation revient au modèle comme un message "user" (pas de tool calling).
            messages.append({"role": "user", "content": observation})
            print(f"[DEBUG] {observation}")
            continue

        # 2. Pas d'Action, mais un Final Answer : on a fini.
        if FINAL_ANSWER in reply:
            # L'historique garde tout (Thought + Final Answer), le client ne voit que la réponse.
            messages.append({"role": "assistant", "content": reply})
            return reply.split(FINAL_ANSWER, 1)[1].strip()

        # 3. Ni l'un ni l'autre : on rappelle le format au modèle et on recommence.
        messages.append({"role": "assistant", "content": reply})
        messages.append({"role": "user", "content": FORMAT_ERROR})
        print(f"[DEBUG] {FORMAT_ERROR}")

    # 4. Plus d'appels disponibles : réponse de repli et escalade vers le service client.
    messages.append({"role": "assistant", "content": f"{FINAL_ANSWER} {FALLBACK_ANSWER}"})
    print(f"[DEBUG] Limite de {MAX_STEPS} tours atteinte")
    return FALLBACK_ANSWER


def main():
    print("ShopAssist — tape 'quit' pour sortir.")
    # Historique de la conversation : créé une seule fois, il persiste entre les tours.
    # Le prompt système est toujours le premier message de l'historique.
    system_prompt = SYSTEM_PROMPT_PATH.read_text(encoding="utf-8")
    messages = [{"role": "system", "content": system_prompt}]
    while True:
        user_input = input("\nVous : ").strip()
        if user_input.lower() == "quit":
            break
        if not user_input:
            continue

        # On ajoute la question du client, puis l'agent travaille jusqu'à un Final Answer.
        messages.append({"role": "user", "content": user_input})
        answer = run_agent(messages)
        print(f"\nShopAssist : {answer}")


if __name__ == "__main__":
    main()
