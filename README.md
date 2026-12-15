# ShopAssist

Agent de support client pour une boutique en ligne fictive, construit pas à pas pour apprendre à concevoir un agent IA.

**Objectif de la semaine 1 :** un agent codé à la main qui répond à un client, va chercher l'état d'une commande et ouvre un ticket quand il ne sait pas faire.

## Stack

- Python 3.11, géré avec [uv](https://docs.astral.sh/uv/)
- [OpenRouter](https://openrouter.ai) pour l'accès au modèle (API compatible OpenAI)
- `openai`, `pydantic`, `python-dotenv`, `pytest`
- Modèle : `openai/gpt-6-luna` (slug figé, pas d'alias `latest`, pour que les mesures de la semaine 3 soient comparables)

## Installation

```bash
git clone <url-du-repo>
cd shopassist
uv sync
cp .env.example .env   # puis remplir OPENROUTER_API_KEY et LLM_MODEL
uv run python hello.py
```

## Variables d'environnement

| Variable | Rôle |
|---|---|
| `OPENROUTER_API_KEY` | Clé API OpenRouter (limite de crédits fixée sur le compte) |
| `LLM_MODEL` | Slug exact du modèle utilisé |

Le fichier `.env` n'est jamais commité. `.env.example` liste les variables attendues.

---

## Journal

### Étape 0 – Setup

**Essayé**
- Création du compte OpenRouter, génération d'une clé API et limite de crédits.
- Clone du repo et initialisation de l'environnement avec uv (Python 3.11, openai, pydantic, python-dotenv, pytest en dépendance de dev).
- Configuration de `.env`, `.env.example` et `.gitignore`.
- Script `hello.py` qui envoie « Bonjour » au modèle via OpenRouter.

**Cassé**
- `zsh: command not found: uv` : uv n'était pas installé sur la machine, il a fallu l'installer avant de pouvoir créer l'environnement.
- Confusion sur le `.gitignore` : celui que je regardais (contenant `*`) était dans `.venv/`, créé par uv. Il n'y avait pas de `.gitignore` à la racine, donc `.env` n'était pas protégé.
- Doute sur le slug du modèle : « openai » s'affichait comme un lien sur OpenRouter, mais il fait bien partie de l'identifiant (`openai/gpt-6-luna`).

**Retenu**
- Toujours vérifier qu'un secret est ignoré **avant** de le créer : `git check-ignore -v .env`.
- `.venv/.gitignore` protège seulement l'environnement virtuel ; le projet a besoin de son propre `.gitignore` à la racine.
- OpenRouter expose une API compatible OpenAI : il suffit de changer `base_url` dans le SDK `openai`.
- `os.environ["..."]` plutôt que `os.getenv` : le script plante tout de suite et clairement si une variable manque.
- Le modèle n'a pas de mémoire : tout le contexte passe par la liste `messages` envoyée à chaque appel. L'agent sera une boucle qui fait grandir cette liste.

**Résultat :** `uv run python hello.py` → « Bonjour ! Comment puis-je vous aider ? » ✅

### Jour 1 – Le modèle, sans outils

#### Étape 1 – Chatbot en ligne de commande (sans historique)

**Essayé**
- Création de `agent/chat.py` : une boucle `while True` qui lit le message de l'utilisateur, l'envoie au modèle et affiche la réponse, jusqu'à ce que l'utilisateur tape `quit`.
- Chaque appel n'envoie que le dernier message : `messages=[{"role": "user", "content": user_input}]`.
- Test de mémoire : « Je m'appelle Lucas », puis « Comment je m'appelle ? ».

**Cassé**
- Le modèle a bien répondu « Enchanté, Lucas ! » au premier message.
- Mais à « Comment je m'appelle ? », il a répondu : « Je ne sais pas encore : tu ne m'as pas dit ton nom. »
- Le chatbot n'a aucune mémoire d'un message à l'autre.

**Retenu**
- Le modèle est **sans état (stateless)** : chaque appel à l'API est indépendant.
- Il ne voit que ce qu'on lui envoie dans `messages`. Au deuxième appel, il n'a reçu que la question, sans le message où je donnais mon nom.
- La mémoire n'est pas dans le modèle : c'est **à l'application de la gérer**, en conservant et renvoyant l'historique.

#### Étape 2 – Chatbot en ligne de commande (avec historique)

**Résultat**
- Avec l'historique complet : il se souvient de mon prénom et de sa propre réponse.
- Sans les messages `assistant` (après relance du script) : « Je ne vois pas de réponse précédente dans cette conversation. »
- Premier test faussé : j'avais commenté la ligne sans relancer le script, l'ancienne version tournait encore.

**Retenu**
- Le modèle ne se souvient que de ce qu'on lui renvoie, y compris ses propres réponses.
- Python charge le code au lancement : après une modification, il faut relancer.
- Pour déboguer, on regarde ce qu'on envoie au modèle (print des rôles), pas seulement ce qu'il répond.

#### Étape 3 – Prompt système

**Essayé**
- Rédaction du prompt système de ShopAssist dans `agent/prompts/system.md`, à partir de mes cas d'usage :
  - **Boutique :** vêtements en ligne, tout type de vêtements.
  - **Rôle :** support client, uniquement pour les questions liées aux commandes (suivi, délais de livraison, colis endommagés ou perdus, demandes de remboursement ou de réduction).
  - **Ton :** toujours respectueux et professionnel, vouvoiement, sans jamais mettre en doute la parole du client.
  - **Interdits :** ne rembourse pas, ne promet aucun remboursement ni dédommagement (même au conditionnel), n'envoie pas de nouveau colis, ne prend aucune décision, n'invente aucune information sur une commande, ne traite aucun sujet hors du support de la boutique.
  - **Escalade :** si le client insiste, il explique qu'il ne peut pas décider et que la demande sera transmise au service client.
- Chargement du fichier dans `agent/chat.py` : lu en UTF-8, avec un chemin construit depuis l'emplacement du script (`Path(__file__).parent`), puis placé comme premier message de l'historique avec le rôle `system`.

**Retenu**
- Le prompt système est simplement le premier message de la liste `messages`, avec le rôle `system`, et il est renvoyé à chaque appel comme le reste de l'historique.
- Le mettre dans un fichier à part permet de le modifier sans toucher au code.
- Les règles doivent être explicites : « ne promets pas de remboursement » laisse passer « vous devriez être remboursé ». D'où le « même au conditionnel ».

#### Étape 4 – Commande #1042 sans outils

**Essayé**
- Question : « Bonjour, je voudrais savoir où en est ma commande #1042 »

**Réponse du modèle**
> Bonjour, je n'ai pas accès au statut de la commande #1042 depuis cette conversation. Si vous avez reçu un lien ou un numéro de suivi, envoyez-le-moi et je pourrai vous aider à vérifier les informations disponibles.

**Cassé**
- Il n'invente pas de statut, grâce à la règle « Tu n'inventes jamais d'information sur une commande ».
- Mais il propose de « vérifier les informations » si on lui donne un numéro de suivi, alors qu'il n'a aucun moyen de vérifier quoi que ce soit : il invente une **capacité** qu'il n'a pas.
- La ligne `[DEBUG]` était placée après l'ajout de la réponse : elle affichait l'historique du tour suivant, pas ce qui venait d'être envoyé.

**Retenu**
- Le prompt système peut limiter l'invention, mais il ne donne pas l'information : l'agent ne peut toujours pas répondre à la vraie question du client.
- Le modèle peut inventer une capacité, pas seulement une donnée.
- C'est le problème que les outils vont résoudre : donner à l'agent un vrai accès à l'état des commandes.
