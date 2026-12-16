"""Paquet des outils de ShopAssist (tool calling natif) : un outil par fichier, réunis dans TOOLS."""

import json

from pydantic import ValidationError

from .create_ticket import DESCRIPTION as CREATE_TICKET_DESCRIPTION
from .create_ticket import CreateTicketArgs, create_ticket
from .get_order_status import DESCRIPTION as GET_ORDER_STATUS_DESCRIPTION
from .get_order_status import GetOrderStatusArgs, get_order_status
from .search_faq import DESCRIPTION as SEARCH_FAQ_DESCRIPTION
from .search_faq import SearchFaqArgs, search_faq

# Registre des outils : nom vu par le modèle -> modèle d'arguments, fonction et description.
TOOLS = {
    "get_order_status": {
        "args_model": GetOrderStatusArgs,
        "function": get_order_status,
        "description": GET_ORDER_STATUS_DESCRIPTION,
    },
    "search_faq": {
        "args_model": SearchFaqArgs,
        "function": search_faq,
        "description": SEARCH_FAQ_DESCRIPTION,
    },
    "create_ticket": {
        "args_model": CreateTicketArgs,
        "function": create_ticket,
        "description": CREATE_TICKET_DESCRIPTION,
    },
}


def get_tool_schemas() -> list:
    """Liste des outils au format attendu par le paramètre tools de l'API (format OpenAI)."""
    return [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": tool["description"],
                # Le schéma JSON est généré à partir du modèle Pydantic.
                "parameters": tool["args_model"].model_json_schema(),
            },
        }
        for name, tool in TOOLS.items()
    ]


def format_validation_errors(error: ValidationError) -> str:
    """Résumé lisible des erreurs Pydantic : "order_id : String should match pattern ...; ..."."""
    parts = []
    for detail in error.errors():
        field = ".".join(str(part) for part in detail["loc"]) or "arguments"
        parts.append(f"{field} : {detail['msg']}")
    return "; ".join(parts)


def run_tool(name: str, arguments: str) -> str:
    """Exécute un outil à partir de son nom et de ses arguments JSON (texte renvoyé par le modèle).

    Renvoie TOUJOURS une chaîne : le résultat, ou un message d'erreur que le modèle pourra lire.
    """
    # 1. L'outil existe-t-il ?
    if name not in TOOLS:
        return f"Outil inconnu : {name}. Outils disponibles : {', '.join(TOOLS)}."
    tool = TOOLS[name]

    # 2. Le texte est-il du JSON valide ?
    try:
        data = json.loads(arguments)
    except (json.JSONDecodeError, TypeError) as error:
        return f"Arguments invalides (JSON mal formé) : {error}."

    # 3. Les arguments respectent-ils le modèle Pydantic (champs, types, format) ?
    try:
        args = tool["args_model"].model_validate(data)
    except ValidationError as error:
        return f"Arguments invalides : {format_validation_errors(error)}."

    # 4. Exécution : une erreur ne doit jamais faire planter la boucle.
    try:
        return tool["function"](args)
    except Exception as error:
        return f"Erreur lors de l'exécution de l'outil : {error}."
