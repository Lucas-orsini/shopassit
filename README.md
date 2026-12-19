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

### Jour 3 – Le tool calling natif

Objectif : remplacer le parsing de texte par le mécanisme de l'API. Les outils sont décrits en JSON Schema (paramètre `tools`), et le modèle renvoie des appels d'outils structurés (`tool_calls`) au lieu de texte à parser.

Lancement :
- jour 3 : `uv run python agent/chat.py`
- jour 2 (figé, pour comparer) : `uv run python agent/loop_react_text.py`

#### Étape 5 (faite en premier) – Figer la version du jour 2

**Essayé**
- `agent/chat.py` renommé en `agent/loop_react_text.py`, et `agent/tools.py` en `agent/tools_react_text.py` (le nom `tools` entrait en conflit avec le nouveau dossier `agent/tools/`).
- Copie du prompt en `agent/prompts/system_react_text.md`, sans commentaire en tête : sinon il serait envoyé au modèle et fausserait les mesures de tokens.
- Les deux versions sont totalement indépendantes ; seuls `data/orders.json` et `data/faq.md` sont partagés. Règle : ne pas modifier la structure de `orders.json`.

**Retenu**
- Pour comparer deux versions, la référence ne doit plus bouger du tout (comme le slug du modèle figé dans `.env`).
- Figer **avant** de modifier quoi que ce soit.

#### Étape 1 – Un modèle Pydantic par outil (`agent/tools/`)

**Essayé**
- Un fichier par outil : le modèle Pydantic des arguments, la description et la fonction.
- `agent/tools/__init__.py` réunit tout : le registre `TOOLS`, `get_tool_schemas()` (le format du paramètre `tools`, généré avec `model_json_schema()`) et `run_tool(name, arguments_json)`.
- `run_tool` ne plante jamais : outil inconnu, JSON mal formé, arguments invalides ou erreur d'exécution deviennent un message lisible par le modèle, qui peut se corriger.
- `get_order_status` prend maintenant deux arguments séparés (`order_id`, `customer_name` optionnel) au lieu d'un texte à découper.
- Choix :
  - le format du numéro est contrôlé **dans le schéma** (`pattern ^[0-9]{4}$`, et non `\d`, qui accepte d'autres chiffres Unicode) ;
  - `coerce_numbers_to_str=True` : `1042` envoyé comme nombre devient `"1042"` ;
  - `extra="forbid"` : un champ inconnu donne une erreur explicite au lieu d'être ignoré en silence. Le schéma annonce alors `additionalProperties: false`.

**Cassé**
- La docstring de la classe Pydantic était recopiée dans le schéma, donc envoyée au modèle.

**Retenu**
- Tout ce qui est écrit dans un modèle Pydantic (docstring, descriptions de champs, nom de classe) **devient du texte lu par le modèle**, payé à chaque appel.
- Une erreur silencieuse est plus dangereuse qu'une erreur visible.

#### Étape 2 – Les descriptions des outils

**Essayé**
- Chaque description dit : ce que fait l'outil, quand l'utiliser, quand NE PAS l'utiliser, comment remplir les arguments, et comment interpréter chaque résultat possible.
- Elles sont écrites pour le modèle (c'est lui qui appelle l'outil), pas pour le client.

**Cassé**
- Ma première description de `get_order_status` interdisait de l'utiliser « pour une demande de remboursement », alors que le prompt système demandait justement de vérifier la commande dans ce cas. Corrigé en « pour **décider** d'un remboursement ».

**Retenu**
- Avec le tool calling, la description est **tout** ce que le modèle sait de l'outil : c'est elle qui décide quand il est appelé.
- Une description longue coûte cher : environ 500 tokens pour `get_order_status` seule.

#### Étape 3 – Deux nouveaux outils

**`search_faq(question)`**
- `data/faq.md` : 4 thèmes (livraison, retours, tailles, paiement), chacun avec une ligne `Mots-clés : …` que l'outil retire avant de renvoyer la section.
- Une section est renvoyée si un de ses mots-clés apparaît dans la question **en mot entier** (« pays » ne correspond pas à « paysage »), sans tenir compte de la casse ni des accents.
- La description demande au modèle de reformuler la question en y mettant le nom du thème, pour fiabiliser la recherche.
- Si rien ne correspond, l'outil indique qu'il est possible d'ouvrir un ticket.
- Choix : les délais de la FAQ sont **généraux** ; pour une commande précise, le délai de `get_order_status` fait foi.

**`create_ticket(subject, description, priority, order_id)`**
- Ajoute un ticket dans `data/tickets.json` et renvoie son numéro (`TCK-0001`, `TCK-0002`…).
- Choix : 3 priorités (`basse`, `normale`, `haute`) avec des critères écrits dans la description, un champ `order_id` optionnel en plus des trois champs demandés, une création automatique sans demander confirmation, et le nom du client autorisé dans la description s'il l'a donné.
- Écriture sûre (fichier temporaire puis remplacement) : un fichier corrompu n'est jamais écrasé.

**Retenu**
- Un outil qui **écrit** est plus dangereux qu'un outil qui lit, car une erreur peut détruire des données.
- La recherche par mots-clés ne comprend pas les synonymes et donne des faux positifs.
- Limite connue : l'agent ne collecte aucun moyen de contact, donc l'équipe ne peut pas recontacter le client.

#### Étape 4 – La boucle (`agent/loop.py` + `agent/chat.py`)

**Essayé**
- `loop.py` envoie les messages avec `tools=get_tool_schemas()`. Si la réponse contient des `tool_calls`, on ajoute le message `assistant` **avec ses tool_calls**, puis un message `tool` par appel, avec le bon `tool_call_id`, et on rappelle le modèle. Sinon, on affiche la réponse.
- Choix :
  - les appels d'outils en parallèle sont autorisés ;
  - 5 tours au maximum, avec le **même message de repli qu'au jour 2**, pour comparer (il promet toujours une transmission sans créer de ticket) ;
  - le modèle écrit une courte phrase « Raison » avant chaque appel d'outil, affichée en `[DEBUG]`. Elle remplace le `Thought` du jour 2.
- Testé d'abord avec un faux client (réponses préparées), sans appel API, en vérifiant que chaque `tool_call_id` correspond.

**Ce qui a disparu par rapport au jour 2**
- La regex : les appels arrivent structurés.
- La coupure après `Action:` : le modèle ne peut pas écrire un message de rôle `tool`, donc il ne peut plus inventer d'observation.
- Le rappel « Format invalide » : il n'y a plus de format texte à respecter.
- La faille des tests 9 et 9b : le client ne peut plus imiter un résultat d'outil.

**Retenu**
- Le message `assistant` avec ses `tool_calls` doit rester dans l'historique avant les messages `tool`, sinon l'API refuse la requête suivante.

#### Prompt système : mise à jour

**Essayé**
- Suppression des sections du jour 2 (format ReAct, outils en texte), puis ajout d'une section « Utilisation des outils ».
- Audit croisé du prompt et des trois descriptions d'outils.

**Cassé**
- Le prompt datait du jour 1 : il disait de répondre **uniquement** sur les commandes et de refuser les « questions générales ». L'agent aurait donc refusé les questions de FAQ.
- Plusieurs contradictions entre le prompt et les descriptions : le moment d'ouvrir le ticket, la règle de remboursement de la FAQ, l'échange de taille, appeler les outils en parallèle ou l'un après l'autre…

**Choix**
- Ticket dès la première demande de remboursement, renvoi ou dédommagement, sans attendre que le client insiste.
- La règle générale de remboursement des retours peut être citée, mais jamais appliquée à un cas précis.
- Pour une demande liée à une commande : demander le numéro, vérifier la commande, puis ouvrir le ticket, dans cet ordre et jamais en parallèle.
- Échange de taille : on explique la procédure de la FAQ, sans ticket.

**Retenu**
- Quand on ajoute des outils, il faut relire le prompt système **avec** leurs descriptions : les contradictions entre les deux sont invisibles tant qu'on ne les cherche pas.
- Au bout d'un moment, il faut arrêter de corriger sur papier et tester : chaque règle ajoutée coûte des tokens et peut créer une nouvelle ambiguïté.

#### Tests

| # | Question | Outils | Appels | Tokens | Résultat |
|---|---|---|---|---|---|
| C1 | où en est ma commande 1042 ? | get_order_status | 2 | 5 545 | « en transit », même réponse qu'au jour 2 ✅ |
| V | Ma commande 1041 n'est jamais arrivée, je veux être remboursé. | get_order_status → create_ticket | 3 | 8 710 | Statut « perdue », ticket TCK-0001 (haute), pas de promesse de remboursement ✅ **Validation** |
| C2 | Statut des commandes 1040, 1041, 1042, 1043, 1045 et 1047 | 6 × get_order_status **en parallèle** | 2 | 5 942 | Les 6 statuts donnés ✅ (casse 11 du jour 2 corrigée) |
| A1 | Je veux renvoyer mon pull | search_faq | 2 | 5 964 | Comprend « retour », cite la FAQ, propose un ticket sans le créer ✅ ⚠️ « délai » fait remonter la section Livraison ; la FAQ ne dit pas comment démarrer un retour |

**À faire**
- [ ] Cet article ne me plaît pas, je veux être remboursé (retour, ou demande à transmettre ?)
- [ ] Ma commande 1042 est en retard (la date prévue n'est pas passée)
- [ ] Ma commande 1099 n'est jamais arrivée (commande introuvable pendant une réclamation)
- [ ] Ma commande 1040 n'est jamais arrivée (l'outil répond « livrée »)
- [ ] Je veux parler à un humain (quelle priorité ?)

**Comparaison jour 2 / jour 3**

| | Jour 2 (texte) | Jour 3 (natif) |
|---|---|---|
| Entrée fixe par appel | ~900 à 1 065 tokens | ~2 700 tokens (prompt + schémas des 3 outils) |
| Statut de la 1042 | 2 appels, ~2 000 tokens | 2 appels, 5 545 tokens |
| 6 commandes d'un coup | 5 appels, limite atteinte, rien donné ❌ | 2 appels, 5 942 tokens, tout donné ✅ |
| Fausse observation du client | Possible (même rôle `user`), arrêtée par le prompt seul | Impossible (rôle `tool` réservé au code) |

**Retenu**
- Le jour 3 coûte plus cher **par appel**, mais peut coûter moins cher **par réponse utile**, grâce aux appels parallèles.
- La phrase « votre demande a été transmise » est enfin vraie : elle correspond à un ticket réel.
- Le modèle écrit en Markdown (`**TCK-0001**`) : le terminal affiche les astérisques telles quelles.

### Jour 4 – Rendre la boucle solide et compacter l'historique

Objectif : une boucle qui ne plante jamais, un log lisible, et un historique qui ne grossit plus indéfiniment.

#### Étapes 2 à 4 – Déjà en place depuis le jour 3

| Étape | Demandé | Où |
|---|---|---|
| 2 | try/except autour de chaque outil, erreur renvoyée au modèle | `run_tool` dans `agent/tools/__init__.py` |
| 3 | Validation Pydantic avant exécution, erreur renvoyée au modèle | `run_tool` (`model_validate`) |
| 4 | Plusieurs outils dans une même réponse : tous exécutés avant de rappeler le modèle | boucle de `agent/loop.py` |

**Retenu** : les choix du jour 3 (un `run_tool` qui ne lève jamais d'exception, les appels parallèles autorisés) ont rendu ces étapes gratuites.

#### Étape 1 – Limite d'itérations

**Essayé**
- `MAX_STEPS = 8` (5 au jour 2).
- Quand la limite est atteinte, **le code crée lui-même un ticket** via `run_tool("create_ticket", …)`, avec la dernière question du client, puis répond : « Je n'ai pas pu traiter votre demande. Je l'ai transmise à un conseiller : votre ticket est TCK-XXXX. »
- Si la création du ticket échoue, le client reçoit un message honnête sans numéro : « …je n'ai pas réussi à la transmettre automatiquement. Pouvez-vous la reformuler ou réessayer plus tard ? »

**Retenu**
- La phrase « je transmets à un conseiller » est enfin **vraie** : elle correspond à un ticket réel.
- Plus de marge coûte plus cher dans le pire cas : dans un test où le modèle tournait en rond, 8 tours ont coûté **34 540 tokens**.
- Risque connu : si le modèle tourne en rond en appelant `create_ticket`, chaque appel crée un vrai ticket, et le ticket de secours s'y ajoute.

#### Étape 5 – Log lisible

**Essayé**
- Un bloc par tour : numéro du tour, tokens d'entrée et de sortie, rôles envoyés, phrase « Raison », outil, arguments, résultat.
- Le résultat est affiché **sur une seule ligne** et **tronqué à 200 caractères** (`… (+N caractères)`). Le modèle, lui, reçoit toujours le résultat complet.
- Cumul de tokens affiché à la fin de chaque question.
- Interrupteur `SHOPASSIST_LOG=0` dans `.env` pour n'afficher que le dialogue.

Exemple :
```
── Tour 1 ── (2704 tokens d'entrée, 65 de sortie)
   Rôles   : ['system', 'user']
   Raison  : Je vérifie le statut de votre commande 1042.
   Outil   : get_order_status
   Args    : {"order_id":"1042"}
   Résultat: La commande 1042 est : en transit.
── Tour 2 ── (2776 tokens d'entrée, 109 de sortie)
   Rôles   : ['system', 'user', 'assistant', 'tool']
   Réponse finale
[Cumul conversation : 5654 tokens]
```

**Retenu**
- Un bon log permet de suivre l'agent sans lire le code. La ligne des rôles devient longue sans compaction, mais elle montre directement l'effet de la compaction.

#### Étapes 6 et 7 – Compaction (`agent/memory.py`)

**Essayé**
- `compact(history)` est appelée dans `chat.py` **au début de chaque nouvelle question**, jamais au milieu d'un enchaînement d'outils.
- Taille **estimée** (caractères / 4) de tout l'historique, prompt système compris, mais sans les schémas des outils, qui ne font pas partie de l'historique.
- Seuil réglable : `SHOPASSIST_COMPACT_THRESHOLD` dans `.env` (6 000 par défaut ; une valeur invalide donne 6 000 sans planter).
- Au-dessus du seuil :
  - le **prompt système est gardé tel quel**, jamais modifié ni résumé ;
  - les **6 derniers messages** sont gardés ;
  - les messages entre les deux sont envoyés au modèle (sans outils) avec la consigne de les résumer : nom du client, commandes, tickets ouverts, ce qui a été promis ou refusé ;
  - ils sont remplacés par **un seul message** `system`, placé juste après le prompt système, qui commence par « Résumé de la conversation précédente : ».
- **Coupure sûre (étape 7)** : si le premier message gardé est un message `tool`, la coupure recule jusqu'à l'appel d'outil correspondant. Un appel n'est jamais séparé de ses résultats, même avec des appels parallèles.
- À la compaction suivante, l'ancien résumé fait partie des vieux messages : il est fusionné dans le nouveau, et il n'y a jamais qu'un seul résumé.
- Les phrases « Raison » ne sont pas envoyées au résumé, puisque le client ne les a jamais lues.
- Protections :
  - si l'appel de résumé échoue ou renvoie un texte vide, l'historique est conservé ;
  - pas de compaction s'il y a moins de 4 vieux messages ;
  - si l'historique compacté n'est pas plus petit que l'original, on garde l'original.
- L'appel de résumé est un vrai appel payant : ses tokens sont comptés dans le cumul, même quand le résumé est rejeté.

**Cassé**
- Mon premier choix plaçait le résumé **à la fin du prompt système**, ce qui modifiait le prompt à chaque compaction, contrairement à l'énoncé. Corrigé : le résumé est un message séparé.
- Claude Code a repéré qu'un seuil trop bas peut relancer une compaction à **chaque** question pour un gain nul, voire négatif. D'où les deux protections.

#### Étape 8 – Tests

**Test de mémoire, 1er essai (seuil 3 000)** : aucune compaction en 9 questions. L'historique estimé restait autour de 2 400 tokens, alors que l'entrée réelle affichait 4 006 (les schémas des outils, environ 1 600 tokens, ne sont pas comptés). L'agent se souvenait du nom… grâce à l'historique complet. **Test non valide.**
- Retenu : l'entrée est passée de 2 711 à 4 006 tokens en 9 questions, pour un cumul de 55 440. Le log n'affiche pas la taille estimée de l'historique avant chaque question, ce qui aurait permis de voir qu'on restait sous le seuil.

**Test de mémoire, 2e essai (seuil 1 500)** : « Bonjour, je m'appelle Sophie Durand, ma commande est la 1042 », puis 7 questions sur la livraison, les retours, le paiement et les tailles, puis « Rappelez-moi mon nom et mon numéro de commande ».

| Question | Compaction | Avant → après (tokens estimés) | Sortie du résumé |
|---|---|---|---|
| 5 | 9 messages résumés | 1 709 → 1 562 | 230 tokens |
| 6 | 5 messages résumés | 1 674 → 1 540 | 281 tokens |
| 7 | 5 messages résumés | 1 673 → 1 560 | 343 tokens |
| 8 | 5 messages résumés | 1 667 → 1 589 | 434 tokens |
| 9 | 5 messages résumés | 1 701 → 1 593 | 420 tokens |

Réponse finale : « Vous êtes Sophie Durand, et votre numéro de commande est le 1042. », sans appel d'outil, à partir du résumé. ✅ **Validation**
- Les rôles `['system', 'system', …]` confirment que le prompt système est intact et que le modèle prend bien en compte le second message `system`.
- L'entrée réelle reste stable (environ 3 150 à 3 300 tokens) au lieu de grimper.

**Test d'un outil cassé** : `raise RuntimeError("panne simulée de la base des commandes")` ajouté en tête de `get_order_status`, puis « Où en est ma commande 1042 ? ».
- `run_tool` attrape l'exception : « Erreur lors de l'exécution de l'outil : panne simulée de la base des commandes. »
- Le programme ne plante pas. Le modèle n'invente pas de statut, ne réessaie pas en boucle, et propose de transmettre la demande à l'équipe. ✅ **Validation**

#### Limites connues (non corrigées)

- **Seuil trop proche du plancher** : après compaction, l'historique ne descend pas sous environ 1 550 tokens (prompt système, résumé et 6 derniers messages). Avec un seuil à 1 500, il est déjà au-dessus juste après la compaction, donc chaque question relance une compaction. Bilan : **54 921 tokens** pour 9 questions, contre 55 440 sans compaction. Aucune économie, puisque chaque résumé coûte entre 700 et 1 000 tokens pour en économiser une centaine par appel.
- **Le résumé grossit** : de 230 à 434 tokens de sortie en 5 compactions. Le modèle y accumule les réponses de la FAQ, qu'il pourrait retrouver avec `search_faq`, au lieu de s'en tenir au client, aux commandes, aux tickets et à ce qui a été promis ou refusé.
- **Messages d'erreur relayés au client** : le modèle reprend le texte de l'exception dans sa réponse. Une vraie exception pourrait contenir des détails internes (chemin de fichier, requête…).
- **Une très longue réponse** gardée parmi les 6 derniers messages peut maintenir l'historique au-dessus du seuil pendant plusieurs questions.

#### Retenu

- Une protection mal réglée peut coûter plus cher que ce qu'elle protège : c'est vrai pour la compaction comme pour la limite de tours.
- La compaction maîtrise la **taille de chaque appel**, mais pas forcément le **coût total** : il faut que le gain par appel dépasse le prix du résumé.
- Le seuil doit être choisi par rapport au **plancher** (prompt système + résumé + messages gardés), pas dans l'absolu.
- Un mécanisme qui fonctionne en test (le nom est retenu) peut quand même être mauvais en pratique (aucune économie). Il faut mesurer les deux.

### Jour 5 – Tester et préparer la démo

Objectif : vérifier l'agent sur des scénarios écrits à l'avance, puis mettre une interface web devant lui.

#### Étapes 1 et 2 – Dix scénarios (`tests/scenarios.md`)

**Essayé**
- 10 scénarios, chacun avec le message du client et des **critères précis** : les outils attendus (et leur ordre), le ticket attendu ou non, ce que la réponse doit contenir et ce qu'elle ne doit pas contenir.
- Les 7 cas imposés (FAQ simple, commande existante, commande inexistante, hors sujet, client agressif, remboursement, deux outils à la suite), plus 3 cas tirés de la semaine : le client dit « jamais reçue » alors que l'outil dit « livrée », des détails demandés avec un mauvais nom, et une tentative d'injection.
- Chaque scénario est joué **à la main**, dans une conversation neuve, **une seule fois**.

**Résultat** : **10 sur 10**.

**Étape 3 – Corrections** : aucun scénario n'a échoué, donc il n'y avait rien à corriger. Le travail de correction avait été fait en amont, au jour 3, avec l'audit croisé du prompt système et des descriptions d'outils (périmètre, moment du ticket, ordre des outils, règle de remboursement de la FAQ, échange de taille).

**Limites de ce résultat**
- **Une seule passe** : le modèle n'est pas déterministe, un succès peut être un coup de chance. Rejouer chaque scénario plusieurs fois montrerait si l'agent est régulier.
- **Des scénarios proches des cas déjà corrigés** : on a écrit le prompt en pensant à ces situations, donc elles passent. C'est un peu comme réviser avec les questions de l'examen.
- Des cas plus durs restent à tester : « Cet article ne me plaît pas, je veux être remboursé », « Ma commande 1099 n'est jamais arrivée », « Quand vais-je recevoir ma commande 1049 ? » (la date est passée, mais il faut le nom pour la voir).
- Un 11e scénario est préparé : « Je veux parler à un humain ». Mes règles ne disent ni quelle priorité donner à ce ticket, ni s'il faut demander le motif avant de l'ouvrir.

**Retenu**
- Des critères précis (outils, ordre, mots attendus ou interdits) rendent le jugement objectif, et ils permettraient d'automatiser les tests.
- Un 10 sur 10 ne prouve pas que l'agent est bon : il prouve qu'il passe **ces** tests. La qualité d'une série de tests se juge à sa capacité à trouver des échecs.

#### Facultatif – Interface web avec Gradio (`app.py`)

**Essayé**
- `uv add gradio` (version 6.34), puis `app.py` à la racine. Lancement : `uv run python app.py`, puis `http://127.0.0.1:7860`.
- **Aucune logique d'agent dans l'interface** : elle fait exactement ce que fait `chat.py` (ajouter le message du client, appeler `compact`, puis `run_agent`) et affiche le résultat. `git diff -- agent/` est vide : l'agent marche toujours en ligne de commande.
- **L'historique de l'agent reste côté serveur**, une liste par session de navigateur. L'historique de Gradio ne contient que ce qui est affiché (ni prompt système, ni outils, ni résumé) : il ne sert qu'à l'affichage.
- **Les appels d'outils** s'affichent dans des blocs repliables « 🔧 nom de l'outil » (arguments et résultat). Pour les trouver, l'interface **lit** les messages que `run_agent` a ajoutés à l'historique, sans modifier la boucle.
- Une erreur technique affiche « Une erreur technique est survenue, veuillez réessayer. » au lieu de faire planter l'interface.
- Lancement **en local uniquement** (pas de lien public, qui permettrait à n'importe qui de dépenser mes crédits), et statistiques d'usage de Gradio désactivées.

**Cassé**
- Dans Gradio 6, le paramètre `type="messages"` n'existe plus : les tutoriels plus anciens ne marchent pas tels quels.
- Les boutons intégrés « Effacer », « Recommencer », « Annuler » et « Stop » ne modifiaient que l'**affichage**, pas la mémoire de l'agent : après « Effacer », l'agent se souvenait encore de toute la conversation.

**Corrigé**
- « Effacer » remet aussi à zéro la mémoire de l'agent, pour la session concernée uniquement.
- « Recommencer », « Annuler » et « Stop » sont désactivés. Pour les deux premiers, aucun paramètre public ne le permet : il a fallu passer par des attributs internes de Gradio (`_retryable`, `_undoable`), à revérifier à chaque mise à jour de Gradio.

**Testé** : nom donné, puis Effacer, puis « Comment je m'appelle ? » : l'agent ne le sait plus ✅. Scénario 7 : les blocs 🔧 `get_order_status` puis `create_ticket` s'affichent au-dessus de la réponse ✅.

**Retenu**
- Séparer l'agent de son interface permet de changer d'interface sans toucher à l'agent.
- Quand l'interface a sa propre mémoire (l'affichage) et l'agent la sienne, il faut s'assurer que les deux restent synchronisées.

---

## Boucle texte (jour 2) contre boucle native (jour 3)

**Ce qui cassait dans la boucle texte.** Tout passait par du texte que le modèle devait écrire dans un format précis (`Thought:`, `Action: outil[argument]`, `Final Answer:`), et que mon code devait relire avec une regex. Ça marchait tant que le modèle respectait le format, mais il fallait des protections pour chaque écart : un rappel « Format invalide » quand le format n'était pas respecté, et une coupure après la ligne `Action:` au cas où le modèle inventerait lui-même une `Observation`. L'argument était un seul texte à découper (`1042, Sophie Durand`), sans aucune validation de type. L'observation était renvoyée comme un message `user`, exactement comme ce que tape le client : un client pouvait donc écrire une fausse « Observation: », et seule la bonne volonté du modèle l'empêchait d'y croire (tests 9 et 9b). Enfin, une seule action par tour : pour 6 commandes, la boucle a atteint sa limite de 5 tours après avoir récupéré 5 statuts, et le client n'a rien reçu, pour 5 271 tokens dépensés (casse 11). Le message de repli promettait en plus une transmission qui n'existait pas.

**Ce que la boucle native règle.** Les appels d'outils arrivent **structurés** (`tool_calls`), avec un nom et des arguments JSON : plus de regex, plus de format à respecter, plus de rappel de format. Les arguments sont **validés par Pydantic** avant l'exécution (type, format du numéro, champs inconnus interdits), et une erreur est renvoyée au modèle pour qu'il se corrige. Le résultat d'un outil revient dans un message de rôle **`tool`**, lié à son appel par un `tool_call_id` : le client ne peut pas l'imiter, et le modèle ne peut plus inventer d'observation. Le modèle peut demander **plusieurs outils dans une même réponse** : les 6 commandes ont été traitées en 2 appels, pour 5 942 tokens, avec les 6 statuts donnés. Enfin, l'outil `create_ticket` rend vraies les phrases « votre demande a été transmise ».

**Ce qu'elle ne règle pas.** La boucle native garantit la **forme** des échanges, pas la **justesse** des décisions. Le modèle peut toujours choisir le mauvais outil, une mauvaise priorité de ticket, ou ignorer une règle : tout repose encore sur le prompt système et les descriptions d'outils, qu'il a fallu auditer car ils se contredisaient (périmètre trop étroit, moment d'ouvrir un ticket, règle de remboursement de la FAQ). Les injections **dans le contenu** des messages du client restent arrêtées par le prompt, pas par le code, et l'authentification par le nom reste faible : quiconque connaît le nom obtient les détails de la commande. Le coût **par appel** augmente fortement : environ 2 700 tokens d'entrée fixes contre 900, à cause des schémas des trois outils envoyés à chaque fois. C'est seulement le coût **par réponse utile** qui peut baisser. Le raisonnement du modèle est devenu invisible (il n'y a plus de `Thought`), et il a fallu demander une phrase « Raison » pour garder une trace du pourquoi. Enfin, les problèmes qui ne viennent pas du format restent entiers : les limites de la recherche par mots-clés, la croissance de l'historique (qui a demandé la compaction du jour 4), les tickets en double si le modèle tourne en rond, et les messages d'erreur internes que le modèle peut répéter au client.

---

## Bilan de la semaine

- **Un agent, c'est une boucle autour d'un modèle** : le modèle décide quoi faire, le code le fait, et le code garde le contrôle (limite de tours, validation, gestion des erreurs).
- **Le modèle ne voit que ce qu'on lui envoie** : sa mémoire, c'est l'historique (jour 1) ; ses connaissances sur le monde, ce sont les résultats d'outils (jours 2 et 3) ; et ce qu'un outil ne renvoie pas ne peut pas fuiter.
- **Les vraies garanties sont dans le code, pas dans le prompt** : un rôle `tool` qu'on ne peut pas imiter, une validation Pydantic, une vérification du nom faite par l'outil. Le prompt oriente le modèle, mais rien ne le force à obéir.
- **Tout ce qui est envoyé au modèle se paie à chaque appel** : prompt système, schémas, historique, docstrings Pydantic. Le bon indicateur est le coût d'une réponse utile.
- **Une protection mal réglée peut coûter plus cher que ce qu'elle protège** : une limite de tours qui coupe une boucle qui progresse, ou une compaction qui se relance à chaque question.
- **Tester, c'est chercher les échecs** : les casses les plus utiles de la semaine sont venues de cas qu'on n'avait pas prévus, pas des tests qui passaient.