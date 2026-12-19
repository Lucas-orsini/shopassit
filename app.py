"""Interface web de ShopAssist (Gradio).

Aucune logique d'agent ici : chaque message passe par compact() puis run_agent(), exactement
comme dans agent/chat.py. Ce fichier ne fait que gérer les sessions et l'affichage.

Lancement : uv run python app.py   (puis ouvrir http://127.0.0.1:7860)
"""

import json
import sys
import traceback
from pathlib import Path

import gradio as gr

# Le dossier agent/ est mis en tête de sys.path : loop, memory et le paquet tools s'importent
# alors comme lorsque l'on lance agent/chat.py.
AGENT_DIR = Path(__file__).parent / "agent"
sys.path.insert(0, str(AGENT_DIR))

from loop import run_agent  # noqa: E402
from memory import compact  # noqa: E402

SYSTEM_PROMPT = (AGENT_DIR / "prompts" / "system.md").read_text(encoding="utf-8")

ERROR_MESSAGE = "Une erreur technique est survenue, veuillez réessayer."

# Historique de l'AGENT, côté serveur : identifiant de session Gradio -> liste de messages.
# L'historique affiché par Gradio n'est jamais envoyé à l'agent.
sessions = {}


def get_session_messages(session_id):
    """Renvoie l'historique de la session, en le créant (prompt système seul) si besoin."""
    if session_id not in sessions:
        sessions[session_id] = [{"role": "system", "content": SYSTEM_PROMPT}]
    return sessions[session_id]


def format_tool_call(arguments, result):
    """Contenu d'un bloc repliable : arguments JSON indentés, puis résultat de l'outil."""
    try:
        pretty_args = json.dumps(json.loads(arguments), indent=2, ensure_ascii=False)
    except (json.JSONDecodeError, TypeError):
        pretty_args = str(arguments)  # arguments mal formés par le modèle : affichés tels quels
    return f"**Arguments**\n```json\n{pretty_args}\n```\n**Résultat**\n```text\n{result}\n```"


def tool_blocks(new_messages):
    """AFFICHAGE UNIQUEMENT : un bloc repliable par appel d'outil fait pendant cette question."""
    # Résultats des outils, retrouvés par leur tool_call_id.
    results = {m["tool_call_id"]: m["content"] for m in new_messages if m["role"] == "tool"}
    blocks = []
    for message in new_messages:
        if message["role"] != "assistant" or not message.get("tool_calls"):
            continue
        # La phrase « Raison » (message["content"]) n'est volontairement pas affichée.
        for call in message["tool_calls"]:
            result = results.get(call["id"], "(résultat introuvable)")
            blocks.append(gr.ChatMessage(
                role="assistant",
                content=format_tool_call(call["function"]["arguments"], result),
                metadata={"title": f"🔧 {call['function']['name']}"},
            ))
    return blocks


def respond(message, history, request: gr.Request):
    """Appelée par gr.ChatInterface pour chaque message du client. `history` ne sert qu'à l'affichage."""
    session_id = request.session_hash
    try:
        # Même enchaînement que agent/chat.py.
        messages = get_session_messages(session_id)
        messages.append({"role": "user", "content": message})
        messages = compact(messages)  # peut renvoyer une NOUVELLE liste
        sessions[session_id] = messages
        start = len(messages)
        answer = run_agent(messages)  # ajoute ses messages à la liste
    except Exception:
        # L'interface ne plante pas : message simple au client, erreur complète dans le terminal.
        traceback.print_exc()
        return [gr.ChatMessage(role="assistant", content=ERROR_MESSAGE)]

    display = tool_blocks(messages[start:])
    display.append(gr.ChatMessage(role="assistant", content=answer))
    return display


def reset_session(request: gr.Request):
    """Bouton « Effacer » : oublie l'historique de l'agent pour CETTE session seulement.

    L'entrée sera recréée (prompt système seul) au prochain message, par get_session_messages.
    """
    sessions.pop(request.session_hash, None)


demo = gr.ChatInterface(
    fn=respond,
    title="ShopAssist",
    description="Assistant du service client – boutique de vêtements",
    analytics_enabled=False,  # pas de statistiques d'usage envoyées à Gradio
    # Seuls respond() et « Effacer » peuvent modifier la conversation :
    editable=False,  # pas d'édition des messages déjà envoyés (déjà la valeur par défaut, rendu explicite)
    stop_btn=False,  # « Stop » masquerait la réponse alors que l'agent la termine et la garde en mémoire
)

# « Effacer » vide l'affichage (géré par Gradio) ET, ici, la mémoire de l'agent de la session.
with demo:
    demo.chatbot.clear(reset_session, inputs=None, outputs=None)

# « Recommencer » (retry) et « Annuler » (undo) : ChatInterface les branche toujours, et Gradio
# affiche leurs boutons dès que ces attributs valent True (attributs internes de gradio 6.34,
# aucun paramètre public ne permet de les retirer). On les masque.
demo.chatbot._retryable = False
demo.chatbot._undoable = False


if __name__ == "__main__":
    # En local uniquement : pas de lien public.
    demo.launch(server_name="127.0.0.1", share=False)
