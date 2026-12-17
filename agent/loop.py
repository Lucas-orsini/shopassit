"""Boucle d'agent : tool calling NATIF de l'API (paramètre tools), sans regex ni format texte."""

import json
import os
import re

from dotenv import load_dotenv
from openai import OpenAI

# Lancé via "uv run python agent/chat.py", le dossier agent/ est dans sys.path :
# le paquet agent/tools/ s'importe donc directement sous le nom "tools".
from tools import get_tool_schemas, run_tool

load_dotenv()
client = OpenAI(base_url="https://openrouter.ai/api/v1", api_key=os.environ["OPENROUTER_API_KEY"])
MODEL = os.environ["LLM_MODEL"]

# Log lisible : SHOPASSIST_LOG=0 le désactive ; "1" ou variable absente l'active.
LOG_ENABLED = os.environ.get("SHOPASSIST_LOG", "1").strip() != "0"

# Nombre maximal d'appels au modèle pour UNE question du client.
MAX_STEPS = 8

# Schémas des outils, calculés une seule fois : ils sont envoyés tels quels à chaque appel.
TOOL_SCHEMAS = get_tool_schemas()

# Longueur maximale d'un résultat d'outil dans le log (le modèle, lui, reçoit toujours tout).
LOG_MAX_CHARS = 200

# Numéro de ticket dans le résultat de create_ticket (ex. « Ticket TCK-0003 créé … »).
TICKET_ID_RE = re.compile(r"TCK-\d+")

# Cumul des tokens depuis le début de la conversation, tous appels confondus.
total_conversation_tokens = 0


def log(text=""):
    """Affiche une ligne de log, seulement si le log est activé."""
    if LOG_ENABLED:
        print(text)


def shorten(text):
    """Met un texte sur une seule ligne et le coupe s'il est trop long (affichage uniquement)."""
    one_line = text.replace("\r\n", "\n").replace("\n", " | ")
    if len(one_line) <= LOG_MAX_CHARS:
        return one_line
    hidden = len(one_line) - LOG_MAX_CHARS
    return f"{one_line[:LOG_MAX_CHARS]}… (+{hidden} caractères)"


def log_tool(name, arguments, result):
    """Affiche un appel d'outil : nom, arguments, puis résultat tronqué."""
    log(f"   Outil   : {name}")
    log(f"   Args    : {arguments}")
    log(f"   Résultat: {shorten(result)}")


def call_model(messages, step):
    """Envoie tout l'historique et les schémas d'outils au modèle, affiche l'en-tête du tour et renvoie son message."""
    global total_conversation_tokens

    roles = [m["role"] for m in messages]  # rôles ENVOYÉS, relevés avant l'appel
    # parallel_tool_calls n'est pas désactivé : le modèle peut demander plusieurs outils d'un coup.
    response = client.chat.completions.create(
        model=MODEL,
        messages=messages,
        tools=TOOL_SCHEMAS,
    )

    # Consommation de tokens de cet appel (usage peut manquer selon le fournisseur).
    usage = response.usage
    if usage is None:
        log(f"── Tour {step} ── (tokens non disponibles)")
    else:
        total_conversation_tokens += usage.total_tokens
        log(f"── Tour {step} ── ({usage.prompt_tokens} tokens d'entrée, {usage.completion_tokens} de sortie)")
    log(f"   Rôles   : {roles}")

    return response.choices[0].message


def last_user_message(messages):
    """Renvoie le texte du dernier message du client (rôle user) de l'historique."""
    for message in reversed(messages):
        if message["role"] == "user":
            return message["content"]
    return ""


def escalate(messages):
    """Limite atteinte : le CODE ouvre lui-même un ticket de secours et renvoie la réponse au client."""
    arguments = json.dumps(
        {
            "subject": "Demande non traitée par l'assistant",
            "description": (
                f"L'assistant n'a pas pu traiter la demande du client en {MAX_STEPS} étapes. "
                f"Dernier message du client : « {last_user_message(messages)} »"
            ),
            "priority": "normale",
        },
        ensure_ascii=False,
    )
    result = run_tool("create_ticket", arguments)  # ne lève jamais d'exception
    log_tool("create_ticket", arguments, result)

    # On ne donne au client qu'un numéro qui vient vraiment du résultat de l'outil.
    match = TICKET_ID_RE.search(result)
    if match:
        return (
            "Je n'ai pas pu traiter votre demande. Je l'ai transmise à un conseiller : "
            f"votre ticket est {match.group()}. L'équipe reviendra vers vous."
        )
    return (
        "Je n'ai pas pu traiter votre demande et je n'ai pas réussi à la transmettre automatiquement. "
        "Pouvez-vous la reformuler ou réessayer plus tard ?"
    )


def run_agent(messages):
    """Traite UNE question du client (déjà dans messages) et renvoie le texte à lui afficher."""
    for step in range(1, MAX_STEPS + 1):
        message = call_model(messages, step)
        content = (message.content or "").strip()

        # a. Le modèle demande un ou plusieurs outils.
        if message.tool_calls:
            if content:
                # La phrase d'explication demandée par le prompt système (jamais montrée au client).
                log(f"   Raison  : {content}")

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

            # Chaque outil est exécuté dans l'ordre ; son résultat COMPLET est rattaché à l'appel par tool_call_id.
            for call in message.tool_calls:
                name, arguments = call.function.name, call.function.arguments
                result = run_tool(name, arguments)  # ne lève jamais d'exception
                log_tool(name, arguments, result)
                messages.append({"role": "tool", "tool_call_id": call.id, "content": result})
            continue

        # b. Pas d'outil, mais du texte : c'est la réponse au client.
        if content:
            log("   Réponse finale")
            messages.append({"role": "assistant", "content": content})
            log(f"[Cumul conversation : {total_conversation_tokens} tokens]")
            return content

        # c. Ni outil ni texte : on ne garde rien et on recommence (cela consomme un tour).
        log("   Réponse vide")

    # d. Plus d'appels disponibles : ticket de secours créé par le code, puis réponse au client.
    log(f"── Limite de {MAX_STEPS} tours atteinte ──")
    answer = escalate(messages)
    messages.append({"role": "assistant", "content": answer})
    log(f"[Cumul conversation : {total_conversation_tokens} tokens]")
    return answer
