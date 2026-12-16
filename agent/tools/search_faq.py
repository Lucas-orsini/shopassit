import re
import unicodedata
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

# Chemin construit depuis l'emplacement de ce fichier (agent/tools/) : marche quel que soit le dossier de lancement.
FAQ_PATH = Path(__file__).parent.parent.parent / "data" / "faq.md"

NO_RESULT = (
    "Aucune réponse trouvée dans la FAQ pour cette question. "
    "Il est possible d'ouvrir un ticket pour transmettre la question à l'équipe."
)

# Ligne de mots-clés d'une section : "Mots-clés : livraison, délai, frais de port".
KEYWORDS_LINE_RE = re.compile(r"^Mots-clés\s*:\s*(.*)$")

# Description envoyée au modèle avec le schéma : c'est son mode d'emploi de l'outil.
# (Le "\" juste après les guillemets ouvrants évite un retour à la ligne au début du texte.)
DESCRIPTION = """\
Cherche dans la FAQ de la boutique les règles GÉNÉRALES sur quatre thèmes : livraison (délais, prix, pays livrés), retours (délai, conditions, remboursement), tailles (conseils, échanges), paiement (moyens de paiement, paiement en 3 fois).

Quand l'utiliser : le client pose une question générale sur le fonctionnement de la boutique, qui ne dépend pas d'une commande précise (ex. « combien coûte la livraison express ? », « comment retourner un article ? », « puis-je payer en plusieurs fois ? »).

Quand NE PAS l'utiliser :
- pour connaître l'état, la date de livraison ou le contenu d'UNE commande précise : utilise get_order_status. Les délais de la FAQ sont généraux ; pour une commande précise, le délai renvoyé par get_order_status fait foi ;
- pour une question sans rapport avec la boutique.

question : reformule la question du client en incluant le nom du thème concerné (livraison, retour, taille ou paiement), par exemple « délais de livraison express ». La recherche se fait par mots-clés : sans le bon mot, elle peut ne rien trouver.

Résultats possibles :
- Une ou plusieurs sections de la FAQ : réponds au client uniquement à partir de leur contenu, sans rien ajouter ni inventer.
- « Aucune réponse trouvée dans la FAQ… » : la FAQ ne couvre pas cette question. Ne devine pas la réponse ; indique au client qu'il est possible d'ouvrir un ticket pour transmettre sa question à l'équipe."""


# Arguments de l'outil : Pydantic valide le format, et le schéma JSON est envoyé au modèle.
# (Pas de docstring ici : elle finirait dans le schéma, donc dans ce que lit le modèle.)
class SearchFaqArgs(BaseModel):
    # extra="forbid" : un champ inconnu est une erreur explicite, pas ignoré en silence.
    model_config = ConfigDict(extra="forbid")

    question: str = Field(
        min_length=1,
        description="Question du client reformulée, incluant le thème concerné (livraison, retour, taille ou paiement)",
    )


def normalize_text(text: str) -> str:
    """Minuscules, sans accents, espaces multiples réduits à un seul ("Délais  de LIVRAISON" -> "delais de livraison")."""
    # NFD sépare chaque lettre de son accent ("é" -> "e" + accent), puis on retire les accents.
    decomposed = unicodedata.normalize("NFD", text.casefold())
    without_accents = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(without_accents.split())


def parse_sections(markdown: str) -> list[dict]:
    """Découpe la FAQ sur les titres "## " : pour chaque section, son texte (sans la ligne Mots-clés) et ses mots-clés."""
    sections = []
    for line in markdown.splitlines():
        if line.startswith("## "):
            # Nouvelle section : on garde le titre dans le texte renvoyé.
            sections.append({"lines": [line], "keywords": []})
        elif sections:  # tout ce qui précède le premier "## " (titre "# FAQ…") est ignoré
            keywords_line = KEYWORDS_LINE_RE.match(line)
            if keywords_line:
                # Mots-clés séparés par des virgules, normalisés comme la question.
                raw_keywords = keywords_line.group(1).split(",")
                sections[-1]["keywords"] = [normalize_text(k) for k in raw_keywords if k.strip()]
            else:
                sections[-1]["lines"].append(line)

    # Texte de chaque section, sans lignes vides au début ni à la fin.
    return [
        {"text": "\n".join(section["lines"]).strip(), "keywords": section["keywords"]}
        for section in sections
    ]


def contains_keyword(question: str, keyword: str) -> bool:
    """Vrai si le mot-clé apparaît en MOT ENTIER dans la question ("pays" ne trouve pas "paysage")."""
    # (?<!\w) et (?!\w) : pas de lettre ou chiffre juste avant ni juste après.
    # Un mot-clé de plusieurs mots ("frais de port") est cherché comme une expression entière.
    pattern = rf"(?<!\w){re.escape(keyword)}(?!\w)"
    return re.search(pattern, question) is not None


def search_faq(args: SearchFaqArgs) -> str:
    """Renvoie les sections de la FAQ dont au moins un mot-clé apparaît dans la question (ordre du fichier)."""
    # Relu à chaque appel pour toujours refléter l'état actuel du fichier.
    sections = parse_sections(FAQ_PATH.read_text(encoding="utf-8"))
    question = normalize_text(args.question)

    matches = [
        section["text"]
        for section in sections
        if any(contains_keyword(question, keyword) for keyword in section["keywords"])
    ]

    if not matches:
        return NO_RESULT
    return "\n\n".join(matches)
