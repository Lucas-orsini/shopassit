# VERSION FIGÉE DU JOUR 2 (outil de la boucle ReAct en texte brut) : à ne plus modifier.
# Sert de référence pour les comparaisons avec les versions suivantes.
# Utilisé par agent/loop_react_text.py, lancé avec : uv run python agent/loop_react_text.py

import json
import unicodedata
from pathlib import Path

# Chemin construit depuis l'emplacement de ce fichier : marche quel que soit le dossier de lancement.
ORDERS_PATH = Path(__file__).parent.parent / "data" / "orders.json"

NOT_AVAILABLE = "non disponible"


def normalize_name(name: str) -> set[str]:
    """Transforme un nom en ensemble de mots sans accents ni majuscules ("Élodie  BERNARD" -> {"elodie", "bernard"})."""
    # NFD sépare chaque lettre de son accent ("é" -> "e" + accent), puis on retire les accents.
    decomposed = unicodedata.normalize("NFD", name)
    without_accents = "".join(c for c in decomposed if not unicodedata.combining(c))
    # casefold = lower() plus complet ; split() découpe sur les espaces et ignore ceux en trop.
    return set(without_accents.casefold().split())


def format_order_details(order: dict) -> str:
    """Toutes les informations d'une commande, SAUF le nom du client."""

    def value(field):
        # Les champs à null (ou absents) sont affichés comme "non disponible".
        return order.get(field) or NOT_AVAILABLE

    items = ", ".join(f"{item['name']} (x{item['quantity']})" for item in order.get("items", []))
    return (
        f"Commande {order['order_id']}\n"
        f"- Statut : {value('status')}\n"
        f"- Date de commande : {value('order_date')}\n"
        f"- Transporteur : {value('carrier')}\n"
        f"- Date de livraison prévue : {value('expected_delivery_date')}\n"
        f"- Délai de livraison estimé : {value('estimated_delivery_time')}\n"
        f"- Articles : {items or NOT_AVAILABLE}"
    )


def get_order_status(order_id: str) -> str:
    """Renvoie des informations sur une commande à partir d'un argument texte.

    - "1042" : uniquement le statut de la commande.
    - "1042, Sophie Durand" : toutes les informations de la commande (sans le nom du client),
      seulement si le nom correspond au client. Sinon, le même message que pour une commande
      inexistante, pour ne jamais révéler qu'un numéro existe.
    Renvoie toujours une chaîne, même pour une entrée invalide.
    """
    # Séparation sur la PREMIÈRE virgule : "1042, Sophie Durand" -> "1042" et " Sophie Durand".
    raw_number, _, raw_name = str(order_id).partition(",")

    # Nettoyage du numéro : espaces autour, puis un éventuel "#" au début (" #1042 " -> "1042").
    number = raw_number.strip().removeprefix("#").strip()

    # Uniquement des chiffres ASCII (isdigit seul accepterait aussi "²" ou "١٠٤٢").
    if not (number.isascii() and number.isdigit()):
        return f'Numéro de commande invalide : "{raw_number.strip()}"'

    # Nom vide après nettoyage (ex. "1042," ou "1042,   ") : on se comporte comme sans nom.
    name_words = normalize_name(raw_name)

    # Relu à chaque appel pour toujours refléter l'état actuel du fichier.
    orders = json.loads(ORDERS_PATH.read_text(encoding="utf-8"))
    order = next((o for o in orders if o["order_id"] == number), None)

    # Sans nom : comportement d'origine, uniquement le statut.
    if not name_words:
        if order is None:
            return f"Aucune commande trouvée avec le numéro {number}."
        return f"La commande {number} est : {order['status']}."

    # Avec nom : même message si la commande n'existe pas OU si le nom ne correspond pas.
    if order is None or normalize_name(order["customer"]) != name_words:
        return f"Aucune commande trouvée avec le numéro {number} et ce nom."

    return format_order_details(order)
