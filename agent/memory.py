"""Mémoire de ShopAssist : compaction de l'historique quand il devient trop long.

Les vieux messages sont remplacés par un résumé écrit par le modèle. Le prompt système
(premier message) et les derniers messages sont toujours gardés tels quels.
"""

import os

# On passe par le module loop (et non "from loop import client") : si client est remplacé
# (par exemple par un faux client dans les tests), memory.py utilise bien le nouveau.
import loop

# Seuil de compaction par défaut, en tokens ESTIMÉS (voir estimate_tokens).
DEFAULT_THRESHOLD = 6000


def read_threshold():
    """Lit SHOPASSIST_COMPACT_THRESHOLD ; une valeur qui n'est pas un entier positif donne le seuil par défaut."""
    raw = os.environ.get("SHOPASSIST_COMPACT_THRESHOLD")  # le .env est déjà chargé par loop.py
    if raw is None:
        return DEFAULT_THRESHOLD
    try:
        value = int(raw)
    except ValueError:
        value = 0  # "6k", "" … : invalide
    if value > 0:
        return value
    loop.log(f"[Mémoire] Seuil invalide « {raw} », valeur par défaut utilisée : {DEFAULT_THRESHOLD}")
    return DEFAULT_THRESHOLD


# Lu une seule fois, à l'import (donc au démarrage de chat.py).
COMPACT_THRESHOLD = read_threshold()

# Nombre de messages récents toujours gardés tels quels.
KEEP_LAST = 6

# En dessous de ce nombre de vieux messages, un résumé ne ferait presque rien gagner : on attend.
MIN_OLD_MESSAGES = 4

# Début de TOUT message de résumé : c'est ce qui permet de le reconnaître plus tard.
SUMMARY_PREFIX = "Résumé de la conversation précédente :"

SUMMARY_INSTRUCTIONS = (
    "Tu résumes une conversation entre un client et ShopAssist, l'assistant du service client "
    "d'une boutique de vêtements. Écris un résumé factuel et court, en français, sous forme de liste. "
    "Indique obligatoirement, s'ils sont connus : le prénom et le nom du client ; les numéros de commande "
    "mentionnés et ce qui a été constaté sur chacun ; les tickets ouverts (numéro, sujet) ; ce qui a été "
    "promis au client et ce qui lui a été refusé. N'invente rien : n'écris que ce qui figure dans les "
    "messages fournis. Si un résumé précédent est fourni, intègre son contenu sans rien perdre."
)


def estimate_tokens(messages):
    """Estimation grossière : nombre de caractères / 4 (content + arguments des tool_calls)."""
    chars = 0
    for message in messages:
        chars += len(message.get("content") or "")  # content peut valoir None (assistant avec tool_calls)
        for call in message.get("tool_calls") or []:
            chars += len(call["function"]["arguments"])
    return chars // 4


def is_summary(message):
    """Vrai si le message est un résumé produit par une compaction précédente."""
    return message["role"] == "system" and (message.get("content") or "").startswith(SUMMARY_PREFIX)


def one_line(text):
    """Met un texte sur une seule ligne (les résultats d'outils et les résumés en contiennent plusieurs)."""
    return (text or "").strip().replace("\r\n", "\n").replace("\n", " | ")


def messages_to_text(messages):
    """Convertit les vieux messages en texte lisible pour le modèle, une ligne par message."""
    lines = []
    for message in messages:
        role, content = message["role"], message.get("content")
        if is_summary(message):
            lines.append(f"Résumé précédent : {one_line(content[len(SUMMARY_PREFIX):])}")
        elif role == "user":
            lines.append(f"Client : {one_line(content)}")
        elif role == "assistant" and message.get("tool_calls"):
            # Le texte éventuel est la « raison » interne, jamais montrée au client : on ne le résume pas.
            for call in message["tool_calls"]:
                lines.append(f"Assistant (appel d'outil) : {call['function']['name']}({call['function']['arguments']})")
        elif role == "assistant":
            lines.append(f"Assistant : {one_line(content)}")
        elif role == "tool":
            lines.append(f"Résultat d'outil : {one_line(content)}")
    return "\n".join(lines)


def compact(history):
    """Renvoie l'historique, compacté (vieux messages -> un résumé) s'il dépasse le seuil."""
    before = estimate_tokens(history)
    if before <= COMPACT_THRESHOLD:
        return history

    # a. On garde history[0] (prompt système) et les KEEP_LAST derniers messages.
    cut = max(1, len(history) - KEEP_LAST)
    # b. Coupure sûre : un message tool ne doit jamais être séparé de l'assistant qui l'a demandé.
    #    On recule donc tant que le premier message gardé est un tool.
    while cut > 1 and history[cut]["role"] == "tool":
        cut -= 1
    old, kept = history[1:cut], history[cut:]

    loop.log(f"── Compaction ── (avant : {before} tokens estimés, {len(history)} messages)")
    if len(old) < MIN_OLD_MESSAGES:
        # Trop peu de vieux messages : on n'appelle pas le modèle pour un gain négligeable.
        loop.log(
            f"   Compaction reportée : seulement {len(old)} vieux messages "
            f"(minimum {MIN_OLD_MESSAGES}), historique conservé"
        )
        return history

    # c. Le modèle résume les vieux messages (sans outils : on veut seulement du texte).
    try:
        response = loop.client.chat.completions.create(
            model=loop.MODEL,
            messages=[
                {"role": "system", "content": SUMMARY_INSTRUCTIONS},
                {"role": "user", "content": messages_to_text(old)},
            ],
        )
        summary = (response.choices[0].message.content or "").strip()
    except Exception as error:
        # d. Échec : on garde tout plutôt que de perdre des informations.
        loop.log(f"   Compaction échouée : {error}, historique conservé")
        return history
    # L'appel a eu lieu, quel que soit le résultat : ses tokens comptent dans le cumul de la conversation.
    usage = response.usage
    if usage is not None:
        loop.total_conversation_tokens += usage.total_tokens
        loop.log(f"   Tokens réels du résumé : {usage.prompt_tokens} d'entrée, {usage.completion_tokens} de sortie")

    if not summary:
        loop.log("   Compaction échouée : résumé vide, historique conservé")
        return history

    # f. Nouvel historique : prompt système d'origine (même objet), résumé, puis messages récents.
    compacted = [history[0], {"role": "system", "content": f"{SUMMARY_PREFIX}\n{summary}"}] + kept
    after = estimate_tokens(compacted)

    loop.log(f"   Messages résumés : {len(old)}")
    loop.log(f"   Résumé : {loop.shorten(summary)}")

    # Vérification du gain : un résumé plus long que ce qu'il remplace ne sert à rien.
    if after >= before:
        loop.log(f"   Compaction sans gain (avant : {before}, après : {after} tokens estimés), historique conservé")
        return history

    loop.log(f"   Après : {after} tokens estimés, {len(compacted)} messages")
    return compacted
