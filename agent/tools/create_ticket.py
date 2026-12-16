import json
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# Chemin construit depuis l'emplacement de ce fichier (agent/tools/) : marche quel que soit le dossier de lancement.
# Constante de module : les tests la remplacent par un fichier temporaire.
TICKETS_PATH = Path(__file__).parent.parent.parent / "data" / "tickets.json"

# Numéro de ticket : "TCK-" suivi de chiffres (TCK-0001, TCK-0002…).
TICKET_ID_RE = re.compile(r"^TCK-(\d+)$")

# Description envoyée au modèle avec le schéma : c'est son mode d'emploi de l'outil.
# (Le "\" juste après les guillemets ouvrants évite un retour à la ligne au début du texte.)
DESCRIPTION = """\
Ouvre un ticket pour transmettre une demande du client à l'équipe du service client (des humains). Renvoie le numéro du ticket créé.

Quand l'utiliser :
- le client signale un problème que tu ne peux pas résoudre toi-même : colis perdu, colis endommagé, article manquant ou erroné ;
- le client demande un remboursement, un renvoi, un geste commercial ou toute décision que tu n'as pas le droit de prendre ;
- la question du client n'est pas couverte par la FAQ et il souhaite une réponse ;
- le client demande explicitement à parler à un humain.
Si le problème concerne une commande précise, vérifie-la d'abord avec get_order_status, puis indique dans la description ce que tu as constaté (ex. « statut : perdue »).
Si la demande concerne une commande et que le client n'a pas donné son numéro, demande-le-lui avant d'ouvrir le ticket.

Quand NE PAS l'utiliser :
- pour un échange de taille : explique la procédure de la FAQ (search_faq), le client peut la suivre lui-même ;
- pour une question à laquelle get_order_status ou search_faq permettent de répondre ;
- pour une simple question de statut ou d'information ;
- plusieurs fois pour le même problème dans une même conversation : si un ticket a déjà été créé, redonne son numéro au client.

priority :
- haute : colis perdu, colis endommagé, demande de remboursement ou de dédommagement ;
- normale : retard de livraison, article manquant ou erroné, demande de renvoi ;
- basse : question non couverte par la FAQ, demande d'information.

description : résume factuellement la demande du client et ce que tu as vérifié. N'invente rien, n'ajoute aucune information que tu n'as pas reçue. Mets le prénom et le nom du client uniquement s'il les a donnés lui-même.

Après la création : donne le numéro du ticket au client et explique que sa demande a été transmise à l'équipe, qui reviendra vers lui. Ne promets AUCUNE issue (ni remboursement, ni renvoi, ni délai de réponse) : la décision appartient à l'équipe.

Résultats possibles :
- « Ticket TCK-0001 créé (priorité : haute). » : le ticket existe, communique son numéro au client.
- « Arguments invalides : … » : ton appel était mal formé. Corrige-le et réessaie."""


# Arguments de l'outil : Pydantic valide le format, et le schéma JSON est envoyé au modèle.
# (Pas de docstring ici : elle finirait dans le schéma, donc dans ce que lit le modèle.)
class CreateTicketArgs(BaseModel):
    # extra="forbid" : un champ inconnu est une erreur explicite, pas ignoré en silence.
    # coerce_numbers_to_str=True : un order_id envoyé comme nombre (1041) devient "1041".
    model_config = ConfigDict(extra="forbid", coerce_numbers_to_str=True)

    subject: str = Field(
        min_length=1,
        max_length=120,
        description="Résumé court du problème, ex. « Colis perdu – commande 1041 »",
    )
    description: str = Field(
        min_length=1,
        description=(
            "Détail du problème : ce que le client demande, ce qui a été vérifié avec les outils, "
            "et son prénom et nom s'il les a donnés"
        ),
    )
    priority: Literal["basse", "normale", "haute"] = Field(
        description="Niveau de priorité, selon les critères de la description de l'outil",
    )
    order_id: str | None = Field(
        default=None,
        pattern=r"^[0-9]{4}$",
        description="Numéro de commande concerné, s'il y en a un",
    )


def load_tickets(path: Path) -> list:
    """Liste des tickets existants. Fichier absent -> liste vide. Fichier corrompu -> exception (et on n'écrit rien)."""
    if not path.exists():
        return []
    try:
        tickets = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"le fichier des tickets est illisible (JSON invalide) : {error}") from error
    if not isinstance(tickets, list):
        raise ValueError("le fichier des tickets ne contient pas une liste")
    return tickets


def next_ticket_id(tickets: list) -> str:
    """Plus grand numéro existant + 1, sur 4 chiffres : [] -> "TCK-0001", [TCK-0007] -> "TCK-0008"."""
    numbers = [
        int(match.group(1))
        for ticket in tickets
        if isinstance(ticket, dict) and (match := TICKET_ID_RE.match(str(ticket.get("ticket_id", ""))))
    ]
    return f"TCK-{max(numbers, default=0) + 1:04d}"


def save_tickets_safely(path: Path, tickets: list) -> None:
    """Écrit d'abord un fichier temporaire dans le même dossier, puis le met à la place de l'ancien.

    os.replace est atomique : si quelque chose plante pendant l'écriture, l'ancien fichier reste intact.
    """
    fd, temp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as temp_file:
            json.dump(tickets, temp_file, indent=2, ensure_ascii=False)
            temp_file.write("\n")
        os.replace(temp_name, path)
    except BaseException:
        # En cas d'échec, on supprime le fichier temporaire ; le vrai fichier n'a pas été touché.
        Path(temp_name).unlink(missing_ok=True)
        raise


def create_ticket(args: CreateTicketArgs) -> str:
    """Ajoute un ticket "ouvert" dans le fichier des tickets et renvoie son numéro."""
    # TICKETS_PATH est relu ici (pas figé à l'import) pour que les tests puissent le remplacer.
    path = TICKETS_PATH
    tickets = load_tickets(path)

    ticket = {
        "ticket_id": next_ticket_id(tickets),
        # Date et heure locales, ISO 8601 à la seconde, avec le décalage horaire (ex. 2026-12-16T15:42:07+01:00).
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "status": "ouvert",
        "priority": args.priority,
        "subject": args.subject,
        "description": args.description,
        "order_id": args.order_id,
    }
    tickets.append(ticket)
    save_tickets_safely(path, tickets)

    return f"Ticket {ticket['ticket_id']} créé (priorité : {ticket['priority']})."
