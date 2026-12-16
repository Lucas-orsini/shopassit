"""Boucle d'agent du jour 3 : tool calling NATIF de l'API (paramètre tools), sans regex ni format texte."""

import os

from dotenv import load_dotenv
from openai import OpenAI

# Lancé via "uv run python agent/chat.py", le dossier agent/ est dans sys.path :
# le paquet agent/tools/ s'importe donc directement sous le nom "tools".
from tools import get_tool_schemas, run_tool

load_dotenv()
client = OpenAI(base_url="https://openrouter.ai/api/v1", api_key=os.environ["OPENROUTER_API_KEY"])
MODEL = os.environ["LLM_MODEL"]

# Nombre maximal d'appels au modèle pour UNE question du client.
MAX_STEPS = 5

# Schémas des outils, calculés une seule fois : ils sont envoyés tels quels à chaque appel.
TOOL_SCHEMAS = get_tool_schemas()

# Identique au jour 2, volontairement, pour pouvoir comparer les deux versions.
FALLBACK_ANSWER = "Je n'ai pas pu traiter votre demande. Elle va être transmise à notre service client."

# Cumul des tokens depuis le début de la conversation, tous appels confondus.
total_conversation_tokens = 0


def call_model(messages):
    """Envoie tout l'historique et les schémas d'outils au modèle, affiche les tokens et renvoie son message."""
    global total_conversation_tokens

    print(f"[DEBUG] rôles envoyés : {[m['role'] for m in messages]}")
    # parallel_tool_calls n'est pas désactivé : le modèle peut demander plusieurs outils d'un coup.
    response = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        tools=TOOL_SCHEMAS,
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

    return response.choices[0].message


def run_agent(messages):
    """Traite UNE question du client (déjà dans messages) et renvoie le texte à lui afficher."""
    for _ in range(MAX_STEPS):
        message = call_model(messages)
        content = (message.content or "").strip()

        # a. Le modèle demande un ou plusieurs outils.
        if message.tool_calls:
            if content:
                # La phrase d'explication demandée par le prompt système (jamais montrée au client).
                print(f"[DEBUG] Raison : {content}")

            # On garde le message assistant AVEC ses tool_calls, en dict simple (sérialisable en JSON).
            # Sans lui, les messages "tool" qui suivent seraient refusés par l'API.
            messages.append({
                "role": "assistant",
                "content": content or None,  # None plutôt que "" : certains fournisseurs refusent un texte vide
                "tool_calls": [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {"name": call.function.name, "arguments": call.function.arguments},
                    }
                    for call in message.tool_calls
                ],
            })

            # Chaque outil est exécuté dans l'ordre ; son résultat est rattaché à l'appel par tool_call_id.
            for call in message.tool_calls:
                name, arguments = call.function.name, call.function.arguments
                print(f"[DEBUG] Outil : {name}({arguments})")
                result = run_tool(name, arguments)  # ne lève jamais d'exception
                print(f"[DEBUG] Résultat : {result}")
                messages.append({"role": "tool", "tool_call_id": call.id, "content": result})
            continue

        # b. Pas d'outil, mais du texte : c'est la réponse au client.
        if content:
            messages.append({"role": "assistant", "content": content})
            return content

        # c. Ni outil ni texte : on ne garde rien et on recommence (cela consomme un tour).
        print("[DEBUG] Réponse vide")

    # d. Plus d'appels disponibles : réponse de repli et escalade vers le service client.
    messages.append({"role": "assistant", "content": FALLBACK_ANSWER})
    print(f"[DEBUG] Limite de {MAX_STEPS} tours atteinte")
    return FALLBACK_ANSWER
