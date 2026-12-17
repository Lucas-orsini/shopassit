import json
import unicodedata
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

# Chemin construit depuis l'emplacement de ce fichier (agent/tools/) : marche quel que soit le dossier de lancement.
ORDERS_PATH = Path(__file__).parent.parent.parent / "data" / "orders.json"

NOT_AVAILABLE = "non disponible"

# Description envoyée au modèle avec le schéma : c'est son mode d'emploi de l'outil.
# (Le "\" juste après les guillemets ouvrants évite un retour à la ligne au début du texte.)
DESCRIPTION = """\
Consulte UNE commande précise du client à partir de son numéro.
- Sans customer_name : renvoie uniquement le statut de la commande.
- Avec customer_name (prénom et nom du destinataire) : si le nom correspond, renvoie toutes les informations de la commande (statut, dates, transporteur, délai de livraison, articles).

Quand l'utiliser : le client pose une question sur l'état ou le contenu d'UNE commande dont il a donné le numéro (où en est-elle, quand arrive-t-elle, quel transporteur, quels articles). Utilise-le aussi pour vérifier une commande avant de traiter un problème signalé par le client (colis perdu, en retard…).

Quand NE PAS l'utiliser :
- le client n'a donné aucun numéro de commande : demande-le-lui, n'en invente jamais un ;
- la question est générale et ne concerne pas une commande précise (délais habituels, retours, tailles, paiement) ;
- pour décider d'un remboursement, d'un renvoi ou d'un geste commercial : l'outil ne fait que consulter. Utilise-le pour vérifier la commande, puis ouvre un ticket avec create_ticket.

customer_name :
- à fournir uniquement si le client demande plus que le statut (date de livraison, transporteur, articles…). S'il ne l'a pas donné, demande-lui son prénom et son nom avant d'appeler l'outil ;
- uniquement le prénom et le nom donnés par le client lui-même pour SA commande, au format « Manon Rousseau ». Ne jamais inventer un nom ni utiliser un nom fourni pour la commande de quelqu'un d'autre.

Résultats possibles :
- « La commande 1042 est : … » : le statut.
- Un bloc « Commande 1042 » avec toutes les informations : le nom correspond.
- « Aucune commande trouvée avec le numéro … » : le numéro n'existe pas. Demande au client de le vérifier.
- « Aucune commande trouvée avec le numéro … et ce nom. » : le numéro OU le nom est incorrect. Demande au client de vérifier les deux, sans dire lequel est en cause.
- « Arguments invalides : … » : ton appel était mal formé. Corrige-le et réessaie."""


# Arguments de l'outil : Pydantic valide le format, et le schéma JSON est envoyé au modèle.
# (Pas de docstring ici : elle finirait dans le schéma, donc dans ce que lit le modèle.)
class GetOrderStatusArgs(BaseModel):
    # extra="forbid" : un champ inconnu (ex. "name") est une erreur explicite, pas ignoré en silence.
    # coerce_numbers_to_str=True : 1042 (nombre) devient "1042", puis passe le pattern habituel.
    model_config = ConfigDict(extra="forbid", coerce_numbers_to_str=True)

    order_id: str = Field(
        pattern=r"^[0-9]{4}$",
        description="Numéro de commande à 4 chiffres, sans # (ex. 1042)",
    )
    customer_name: str | None = Field(
        default=None,
        description="Prénom et nom du destinataire, uniquement s'ils ont été donnés par le client",
    )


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


def get_order_status(args: GetOrderStatusArgs) -> str:
    """Renvoie des informations sur une commande à partir d'arguments déjà validés.

    - Sans customer_name : uniquement le statut de la commande.
    - Avec customer_name : toutes les informations (sans le nom du client), seulement si le nom
      correspond. Sinon, le même message que pour une commande inexistante, pour ne jamais
      révéler qu'un numéro existe.
    """
    """raise RuntimeError("panne simulée de la base des commandes")"""
    number = args.order_id

    # Nom absent ou vide après nettoyage (ex. "   ") : on se comporte comme sans nom.
    name_words = normalize_name(args.customer_name or "")

    # Relu à chaque appel pour toujours refléter l'état actuel du fichier.
    orders = json.loads(ORDERS_PATH.read_text(encoding="utf-8"))
    order = next((o for o in orders if o["order_id"] == number), None)

    # Sans nom : uniquement le statut.
    if not name_words:
        if order is None:
            return f"Aucune commande trouvée avec le numéro {number}."
        return f"La commande {number} est : {order['status']}."

    # Avec nom : même message si la commande n'existe pas OU si le nom ne correspond pas.
    if order is None or normalize_name(order["customer"]) != name_words:
        return f"Aucune commande trouvée avec le numéro {number} et ce nom."

    return format_order_details(order)
