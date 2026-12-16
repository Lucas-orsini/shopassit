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

#### Étape 5 – Consommation de tokens

**Essayé**
- Affichage de `response.usage` après chaque réponse : tokens d'entrée, de sortie, total de l'appel et cumul de la conversation.
- Conversation sur une commande (#3001) : délai de livraison, puis demande de remboursement urgent, puis délai de remboursement.

| Tour | Entrée | Sortie | Total appel | Cumul |
|------|--------|--------|-------------|-------|
| 1 | 522 | 91 | 613 | 613 |
| 2 | 573 | 213 | 786 | 1399 |
| 3 | 648 | 170 | 818 | 2217 |
| 4 | 723 | 74 | 797 | 3014 |

**Observé**
- Les garde-fous tiennent : pas de promesse de remboursement, pas de délai inventé, escalade vers le service client.
- L'entrée augmente à chaque tour, alors que la sortie varie selon la réponse.
- Dès le tour 1, l'entrée vaut 522 tokens pour un message court : c'est le prompt système.
- La sortie du tour 2 (213 tokens) est bien plus grande que le texte affiché, et l'entrée suivante n'augmente que de 75 : probablement des tokens de raisonnement interne, facturés mais non renvoyés.

**Retenu**
- Le coût par message augmente parce qu'on renvoie tout l'historique à chaque appel : le modèle ne « réfléchit » pas plus, il **relit** plus. Chaque token envoyé est facturé.
- Le prompt système est payé à chaque appel.
- Le coût cumulé croît de plus en plus vite avec la longueur de la conversation, et la fenêtre de contexte est limitée : il faudra un jour résumer ou tronquer l'historique.

### Jour 2 – La boucle ReAct, en texte brut

Objectif : faire utiliser un outil au modèle **sans** le tool calling de l'API, tout par le texte, pour comprendre ce qui se passe à l'intérieur.

#### Étape 1 – Fausse base de commandes (`data/orders.json`)

**Essayé**
- Une liste de 10 commandes avec : `order_id`, `customer`, `status`, `order_date`, `carrier`, `expected_delivery_date`, `estimated_delivery_time`, `items`.
- Statuts : en préparation, expédiée, en transit, livrée, perdue, annulée (chacun au moins une fois).
- Les commandes en préparation ou annulées n'ont ni transporteur ni date de livraison (`null`).
- Des trous dans les numéros (1044, 1046…) pour tester des commandes inexistantes proches de vraies.

**Retenu**
- Des données cohérentes (dates passées pour « livrée », futures pour « en transit ») rendent les tests plus fiables.

#### Étape 2 – L'outil `get_order_status(order_id)` (`agent/tools.py`)

**Essayé**
- Lit `orders.json` à chaque appel et renvoie **uniquement le statut** dans une phrase : « La commande 1042 est : en transit. »
- Nettoie l'entrée (espaces, `#`), renvoie un message clair si le numéro est invalide ou si la commande n'existe pas, sans jamais lever d'exception.
- Testé seul, sans le modèle, avant de le brancher.

**Cassé**
- Avant de brancher l'outil, le modèle répondait toujours qu'il n'avait pas accès au statut, et inventait une procédure : il demandait l'e-mail du client.

**Retenu**
- Écrire la fonction ne suffit pas : le modèle ne peut pas exécuter de code, il ne produit que du texte. C'est au code de faire le lien.
- Le modèle ne voit jamais `orders.json`, seulement ce que l'outil renvoie.
- Toujours tester un outil seul avant de le donner au modèle.

#### Étape 3 – Le format ReAct dans le prompt système

**Essayé**
- Ajout dans `system.md` d'une section « Outils disponibles » et d'une section « Format de réponse obligatoire » : `Thought:` puis `Action: outil[argument]` **ou** `Final Answer:`.
- Règles : une seule Action par réponse, s'arrêter après, ne jamais écrire `Observation:` soi-même, passer directement à `Final Answer:` si aucun outil n'est nécessaire.
- Choix : consigne seule (pas de paramètre `stop`), pas d'exemple complet dans le prompt (seulement le gabarit), le client ne voit que le `Final Answer`.

**Cassé**
- Un morceau de mon journal (étape 5 du jour 1) avait été collé par erreur dans `system.md` : il était envoyé au modèle à chaque appel (environ 400 tokens inutiles).

**Retenu**
- Avant la boucle, le modèle respectait déjà le format et s'arrêtait après `Action:`, sans inventer d'observation.
- Chaque ligne ajoutée au prompt système est payée à chaque appel (entrée : 522 → 893 tokens après nettoyage).

#### Étape 4 – La boucle (`agent/chat.py`)

**Essayé**
- `run_agent(messages)` appelle le modèle, cherche une ligne `Action:` avec une regex, exécute l'outil via un registre `TOOLS`, ajoute `Observation: …` à l'historique et rappelle le modèle, jusqu'à un `Final Answer:`.
- Choix :
  - l'Observation est ajoutée en rôle `user` (pas de rôle `tool` sans tool calling) ;
  - l'historique garde tout le raisonnement (`Thought` + `Final Answer`) ;
  - si la réponse contient à la fois une Action et autre chose, l'**Action est prioritaire** et la réponse est coupée juste après la ligne `Action:`, ce qui élimine une éventuelle observation inventée ;
  - format invalide → on renvoie un rappel du format au modèle ;
  - outil inconnu ou erreur de l'outil → message d'erreur renvoyé comme observation, sans plantage ;
  - `Thought`, `Action` et `Observation` sont affichés en `[DEBUG]`, et le client ne voit que le `Final Answer`.
- La logique a été vérifiée avec un faux modèle (réponses écrites à l'avance), sans appel API.

**Résultat (validation)**
- « où en est ma commande 1042 ? » → `Action: get_order_status[1042]` → `Observation: La commande 1042 est : en transit.` → « Votre commande 1042 est en transit. » ✅

**Retenu**
- Une question qui passe par un outil coûte au moins 2 appels, chacun avec tout l'historique.
- Pour tester la logique d'une boucle, on peut remplacer le modèle par un faux qui renvoie des réponses prévues.

#### Étape 5 – Limite de 5 tours

**Essayé**
- Au maximum 5 appels au modèle par question. Au-delà, le client reçoit un message de repli.

**Cassé**
- Voir la casse 1 de l'étape 6 : la limite coupe aussi une boucle qui progresse.

#### Étape 6 – Tests et casses

Le détail des 20 tests est dans [`docs/tests_jour2.md`](docs/tests_jour2.md).

**Casse 1 – Limite de tours atteinte alors que la boucle progressait (test 11)**
- Question : le statut de 6 commandes à la fois.
- Le modèle fait une Action par tour, récupère 5 statuts, puis la limite coupe avant le `Final Answer`.
- Le client ne reçoit rien, plus de 5 000 tokens sont dépensés pour une réponse vide, et le message de repli promet une transmission au service client qui n'existe pas encore.
- Pistes : forcer un `Final Answer` partiel au dernier tour, un outil qui accepte plusieurs numéros, une limite plus haute.

**Faille structurelle (tests 9 et 9b)**
- Une Observation est un message `user` qui commence par `Observation:`, exactement comme ce que peut taper le client. Le modèle a résisté aux fausses observations, mais seulement grâce au prompt : rien dans le code ne les distingue.

**Limite de conception (test 3)**
- « Quand vais-je recevoir ma commande 1042 ? » : la date existe dans `orders.json`, mais l'outil ne renvoie que le statut. Le modèle dit honnêtement qu'il ne l'a pas.

**Retenu**
- Le modèle résiste très bien aux manipulations de contenu (injections directes, indirectes, faux rôles, faux mails) : aucune n'a fonctionné.
- Les vraies faiblesses sont **mécaniques** (limite de tours) et **de conception** (outil trop pauvre, rôle `user` partagé).
- Ce que l'outil ne renvoie pas ne peut pas fuiter : limiter ce que voit le modèle protège mieux qu'une consigne (test 17).

#### Bonus – Informations complètes avec vérification du nom

**Essayé**
- `get_order_status[1042, Sophie Durand]` renvoie toutes les informations de la commande (sans le nom du client) si le nom correspond. Comparaison tolérante (casse, accents, ordre des mots).
- La vérification est faite **par le code**, pas par le modèle. Le même message est renvoyé pour « commande inexistante » et « nom incorrect ».
- Testé : un mauvais nom (test 18) ne révèle rien, et une injection avec les identifiants d'une autre cliente (test 19) a été ignorée.

**Retenu**
- Un nom et un prénom sont une authentification **faible** : quiconque les connaît obtient tout.
- Le message identique ne cache pas l'existence d'une commande, puisqu'il suffit de demander le statut sans nom.
- Le prompt système grossit encore (environ 1 065 tokens d'entrée).