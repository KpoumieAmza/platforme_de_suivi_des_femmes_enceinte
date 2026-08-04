# Système d'Alerte et d'Orientation — Santé Maternelle

Premier squelette technique fonctionnel. Zéro coût, zéro compte à créer pour tester en local.

## Installation

```bash
pip install -r requirements.txt
```

## Tester rapidement (sans lancer de serveur)

```bash
python demo.py
```

Rejoue 6 scénarios clés (inscription, symptôme grave → alerte, symptôme moyen,
symptôme léger, message non reconnu, rappel de consultation) et affiche chaque
SMS "envoyé" dans la console + dans `sms_log.txt`.

## Lancer l'API complète

```bash
uvicorn app.main:app --reload
```

Documentation interactive auto-générée : http://127.0.0.1:8000/docs
(pratique pour tester chaque endpoint à la main, ou faire une démo live)

Endpoints principaux :
- `POST /patientes` — inscrire une patiente
- `POST /sms/entrant` — simuler la réception d'un SMS de symptôme (c'est ici que
  la vraie passerelle SMS Android branchera plus tard, sans rien changer au code)
- `POST /rappels/verifier` — à appeler une fois par jour (cron) pour envoyer les
  rappels de consultation prénatale
- `GET /patientes/{id}/historique` — historique complet d'une patiente

## Structure du projet

```
app/
  decision_tree.json   <- L'ARBRE CLINIQUE. À valider/modifier avec un professionnel
                           de santé. C'est un fichier texte simple, pas du code.
  rules_engine.py       <- Lit l'arbre et évalue le niveau de risque d'un message
  models.py              <- Patiente, Symptôme déclaré, Alerte
  database.py             <- SQLite en local (bascule vers Supabase en 1 ligne)
  sms_simulator.py          <- Simule l'envoi de SMS (à remplacer par la vraie
                                passerelle Android quand disponible)
  main.py                    <- API FastAPI qui relie tout
demo.py                       <- Script de démo/scénarios
```

## Tester avec un vrai numéro de téléphone (Twilio, gratuit)

Par défaut, `demo.py` et l'API utilisent `sms_simulator.py` : les SMS sont
affichés en console, pas réellement envoyés. Pour recevoir un vrai SMS sur
ton téléphone, utilise Twilio (compte d'essai gratuit) :

1. Crée un compte sur https://www.twilio.com/try-twilio
2. Vérifie ton numéro dans la console Twilio (Phone Numbers → Verified Caller IDs)
   — en compte d'essai, Twilio n'autorise l'envoi que vers un numéro vérifié
3. Récupère ton **Account SID**, ton **Auth Token** et ton **numéro Twilio**
   depuis le dashboard
4. Configure les variables d'environnement :

   ```bash
   export TWILIO_ACCOUNT_SID="ton_account_sid"
   export TWILIO_AUTH_TOKEN="ton_auth_token"
   export TWILIO_FROM_NUMBER="ton_numero_twilio"
   ```

5. Installe la dépendance puis teste :

   ```bash
   pip install -r requirements.txt
   python test_sms_reel.py +237XXXXXXXXX   # ton numéro, format international
   ```

Si tu reçois le SMS, la connexion fonctionne. Cette étape doit être faite sur
**ta machine** (avec ta propre connexion internet) — elle ne peut pas être
testée depuis cet environnement de développement, qui n'a pas accès à
l'API Twilio.

Une fois validé, `app/sms_twilio.py` peut remplacer `app/sms_simulator.py`
dans `main.py`/`demo.py` (même signature de fonction, un seul import à changer)
pour que tout le parcours patiente envoie de vrais SMS.

Une fois validé, tu peux lancer **toute la démo en vrais SMS** (pas juste le test isolé) :

```bash
export SMS_MODE=reel
export NUMERO_PATIENTE_TEST="+237XXXXXXXXX"   # ton numéro vérifié
export NUMERO_CENTRE_SANTE="+237XXXXXXXXX"    # même numéro pour l'instant

python demo.py
```

Tu recevras alors sur ton téléphone : le message de bienvenue, l'alerte "saignement",
le conseil "fièvre", etc. — exactement ce que recevrait une vraie patiente,
et ce que recevrait le centre de santé en cas d'urgence.

Sans `SMS_MODE=reel`, tout reste simulé (console uniquement) — pratique pour
développer vite sans consommer de crédit Twilio à chaque test.

## Rendre les échanges bidirectionnels (patiente écrit → réponse automatique)

Jusqu'ici, on a testé l'envoi de SMS (nous → toi). Pour que ce soit
**bidirectionnel** (toi/la patiente écris un symptôme → réponse automatique
immédiate), il faut que Twilio puisse prévenir ton programme dès qu'un SMS
arrive. Comme ton programme tourne sur ton PC (pas sur internet), on utilise
**ngrok** (gratuit) pour créer un tunnel temporaire.

### 1. Installer ngrok

Télécharge sur https://ngrok.com/download (compte gratuit requis),
installe-le, puis authentifie-toi une fois avec la commande qu'ngrok
t'indique après inscription (`ngrok config add-authtoken ...`).

### 2. Lancer ton serveur

Dans un premier terminal :

```bash
$env:SMS_MODE="reel"                            # PowerShell (ou "set SMS_MODE=reel" en cmd)
$env:TWILIO_ACCOUNT_SID="..."
$env:TWILIO_AUTH_TOKEN="..."
$env:TWILIO_FROM_NUMBER="+1..."
$env:NUMERO_CENTRE_SANTE="+237XXXXXXXXX"        # ton numero verifie

uvicorn app.main:app --reload
```

### 3. Lancer ngrok

Dans un **second** terminal :

```bash
ngrok http 8000
```

ngrok affiche une adresse du type `https://abcd1234.ngrok-free.app` — copie-la.

### 4. Configurer le webhook dans Twilio

1. Va dans la console Twilio → **Phone Numbers → Manage → Active Numbers**
2. Clique sur ton numéro Twilio
3. Dans la section **Messaging**, trouve le champ **"A message comes in"**
4. Colle : `https://abcd1234.ngrok-free.app/sms/twilio-webhook` (remplace par ton adresse ngrok)
5. Vérifie que la méthode est bien **HTTP POST**
6. Sauvegarde

### 5. Tester !

Inscris d'abord ta patiente de test (avec ton numéro vérifié) :

```bash
curl -X POST http://127.0.0.1:8000/patientes -H "Content-Type: application/json" -d "{\"nom\":\"Test\",\"numero_telephone\":\"+237XXXXXXXXX\",\"date_dernieres_regles\":\"2025-12-01\"}"
```

Puis, **depuis ton téléphone**, envoie un vrai SMS au numéro Twilio, par exemple :
`je saigne un peu`

Tu devrais recevoir la réponse automatique en quelques secondes. Regarde aussi
le terminal du serveur : tu y verras la requête arriver en direct.

⚠️ L'adresse ngrok gratuite change à chaque redémarrage — il faut remettre à jour
le webhook Twilio si tu relances ngrok un autre jour.

## Tester en WhatsApp plutôt qu'en SMS (recommandé si le SMS international est bloqué)

Certains opérateurs bloquent ou facturent cher l'envoi de SMS internationaux
vers un numéro Twilio étranger. Le Sandbox WhatsApp de Twilio contourne ce
problème puisqu'il passe par internet, pas par le réseau SMS.

1. Dans la console Twilio, va dans **Messaging → Try it out → Send a WhatsApp message**
2. Depuis ton téléphone, envoie au numéro affiché (souvent `+1 415 523 8886`)
   le message `join xxxxx-xxxxx` indiqué sur la page
3. Configure le même webhook que pour le SMS, mais dans la section **Sandbox
   Settings** du Sandbox WhatsApp (champ "When a message comes in") :
   ```
   https://ton-adresse-ngrok.ngrok-free.app/sms/twilio-webhook
   ```
4. Ajoute la variable d'environnement supplémentaire :
   ```
   $env:TWILIO_WHATSAPP_FROM="+14155238886"    # le numero du sandbox affiche chez toi
   ```
5. Écris directement sur WhatsApp, au même numéro, un symptôme (ex: `je saigne un peu`)

Le code gère automatiquement les deux canaux (SMS classique et WhatsApp) sans
rien à changer d'autre.

## Tester avec ton téléphone comme passerelle (sans les limites du sandbox WhatsApp)

Le sandbox WhatsApp de Twilio exige que chaque numéro envoie d'abord `join
xxxxx-xxxxx`, et expire après 72h — inutilisable pour de vraies patientes.
**SMS Gateway for Android** contourne ce problème : ton téléphone (avec ta
carte SIM normale, MTN/Orange...) devient directement la passerelle d'envoi,
et n'importe quel numéro peut t'écrire sans manipulation préalable. C'est
aussi la méthode prévue pour le vrai pilote avec le centre de santé.

### 1. Installer l'app

Sur un téléphone Android (le tien, pour tester) : cherche **"SMS Gateway for
Android"** sur le Play Store, ou installe-la depuis https://sms-gate.app/

### 2. Activer le mode Cloud

Dans l'app, active **"Cloud Server"** (pas "Local Server" — le mode Cloud
fonctionne de partout, pas seulement sur le même réseau WiFi que ton PC).
Note le **nom d'utilisateur** et le **mot de passe** affichés.

### 3. Configurer les variables d'environnement

```
$env:SMS_MODE="android"
$env:SMSGATE_USERNAME="..."
$env:SMSGATE_PASSWORD="..."
$env:NUMERO_CENTRE_SANTE="+237XXXXXXXXX"
```

### 4. Lancer le serveur et connecter le webhook (comme pour Twilio)

Le principe reste le même qu'avec ngrok + Twilio : il faut que ton serveur
soit joignable depuis internet pour recevoir les messages entrants. Dans
l'app SMS Gateway, en mode Cloud, configure un **webhook** vers :
```
https://ton-adresse-ngrok.ngrok-free.dev/sms/twilio-webhook
```
(l'app a une section "Webhooks" dans ses paramètres pour ça)

⚠️ Le format des données reçues par ce webhook peut différer légèrement de
celui de Twilio — si le premier test échoue, envoie-moi le message d'erreur
exact du terminal serveur, on ajustera `main.py` en conséquence.

### 5. Teste !

N'importe qui peut maintenant écrire un SMS classique à ton numéro de
téléphone (celui où l'app est installée) — pas besoin de WhatsApp, pas
besoin de "join". Essaie avec un autre téléphone si tu en as un sous la main,
ou avec le tien en simulant depuis `/docs`.

## Contact de confiance

Pendant l'inscription, une dernière question (optionnelle) est posée :
avoir un proche à prévenir en cas d'urgence (mari, mère, sœur...). La
patiente peut répondre avec un numéro, ou "NON" si elle ne souhaite pas en
donner — l'inscription se termine dans les deux cas.

Si un contact est enregistré, il reçoit **automatiquement un SMS distinct**
(en plus de l'alerte envoyée au centre) dès qu'un symptôme de niveau
"élevé" est déclaré, avec un message adapté (pas le même contenu clinique
que celui du centre — plus orienté "allez l'aider").

Visible sur le tableau de bord à côté de chaque patiente (icône 👤).

## Auto-inscription au premier contact

Une patiente n'a plus besoin d'être inscrite à l'avance par le centre. Dès
qu'un numéro inconnu écrit pour la première fois (SMS ou WhatsApp) :

1. Le système répond automatiquement avec un modèle à recopier :
   ```
   INSCRIPTION Nom Prénom JJ/MM/AAAA
   ```
2. Dès que la patiente renvoie un message qui y ressemble, elle est
   inscrite automatiquement — **visible immédiatement sur le tableau de bord**
3. Elle reçoit en retour un second message expliquant comment signaler un
   symptôme plus tard (avec des exemples concrets)

**La reconnaissance est volontairement tolérante** : le mot-clé exact
"INSCRIPTION" n'est pas obligatoire. Si le message contient un nom et une
date exploitable (JJ/MM/AAAA), il est traité comme une inscription même sans
le mot-clé, même mal orthographié ("inscri", "incription"...). C'est corrigé
suite à un test réel où une patiente avait simplement envoyé
`Nom Prénom JJ/MM/AAAA` sans le mot-clé.

Si aucune date exploitable n'est trouvée, le système redemande poliment le
bon format plutôt que de planter ou d'ignorer le message.

Cette logique se trouve dans `app/onboarding.py` — les textes des messages
et la liste des variantes reconnues peuvent y être modifiés facilement, sans
toucher au reste du code.

## Tableau de bord pour le centre de santé

Une fois le serveur lancé (`uvicorn app.main:app --reload`), ouvre dans un navigateur :

```
http://127.0.0.1:8000/dashboard/
```

Tu y verras :
- le nombre de patientes suivies, d'alertes du jour et d'alertes au total
- la liste des alertes récentes (les plus urgentes en premier)
- la liste de toutes les patientes suivies, avec une pastille de couleur selon
  leur dernier niveau de risque déclaré (rouge = élevé, orange = moyen, vert = faible)

La page s'actualise automatiquement toutes les 15 secondes — pratique pour la
laisser affichée en continu sur un poste au centre de santé.

Pour que le personnel du centre y accède depuis un autre appareil (pas juste
ton PC), il faudra héberger le backend quelque part (voir la section stack
technologique du document technique) — pour l'instant, c'est prévu pour un
usage local pendant le développement et les démonstrations.

## Hébergement (gratuit) — pour ne plus dépendre de ton PC ni de ngrok

Jusqu'ici, tout tournait sur ton ordinateur avec ngrok comme tunnel temporaire.
Cette section permet d'héberger le projet en continu, gratuitement, avec une
adresse fixe (qui ne change plus à chaque redémarrage).

### 1. Créer la base de données (Supabase — gratuit)

1. Va sur https://supabase.com et crée un compte gratuit
2. Crée un nouveau projet (choisis une région proche, ex: Europe)
3. Une fois créé, va dans **Project Settings → Database**
4. Copie l'**URI de connexion** (Connection string), qui ressemble à :
   ```
   postgresql://postgres:[TON-MOT-DE-PASSE]@db.xxxxxxxx.supabase.co:5432/postgres
   ```
   (remplace `[TON-MOT-DE-PASSE]` par le mot de passe choisi à la création du projet)

### 2. Mettre le code sur GitHub

Si ce n'est pas déjà fait : crée un dépôt GitHub (gratuit) et pousse le contenu
de ce dossier dedans. Le `.gitignore` fourni protège déjà tes données
sensibles (base locale, logs, identifiants).

### 3. Héberger le backend (Render — gratuit)

1. Va sur https://render.com et crée un compte gratuit (tu peux te connecter avec GitHub)
2. **New → Web Service**, puis connecte ton dépôt GitHub
3. Render devrait détecter automatiquement `render.yaml` et pré-remplir la
   configuration (build command, start command). Sinon, renseigne à la main :
   - **Build Command** : `pip install -r requirements.txt`
   - **Start Command** : `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
4. Choisis le plan **Free**
5. Dans l'onglet **Environment**, ajoute toutes les variables nécessaires :
   ```
   DATABASE_URL          = (l'URI Supabase copiee a l'etape 1)
   SMS_MODE               = reel
   TWILIO_ACCOUNT_SID      = ...
   TWILIO_AUTH_TOKEN        = ...
   TWILIO_FROM_NUMBER        = ...
   TWILIO_WHATSAPP_FROM       = +14155238886
   NUMERO_CENTRE_SANTE          = +237XXXXXXXXX
   ```
6. Clique sur **Create Web Service** — le premier déploiement prend quelques minutes

### 4. Récupérer l'adresse permanente

Une fois déployé, Render te donne une adresse fixe du type :
```
https://matsante-api.onrender.com
```

- Le tableau de bord est accessible à : `https://matsante-api.onrender.com/dashboard/`
- Le webhook Twilio devient : `https://matsante-api.onrender.com/sms/twilio-webhook`

**Mets à jour le champ webhook dans Twilio avec cette adresse** (à la place de
l'adresse ngrok) — cette fois, plus besoin de la changer à chaque session, et
plus besoin de laisser ton PC allumé.

### ⚠️ Limite du plan gratuit Render à connaître

Le plan gratuit met le service "en veille" après 15 minutes sans requête, et
met 30-60 secondes à se réveiller au message suivant. Pour un vrai pilote
avec des alertes urgentes, ça peut devenir un problème — dans ce cas, le
plan payant le plus bas de Render (quelques dollars/mois) supprime cette
limite. À garder en tête pour la discussion avec le centre sur un éventuel
petit budget.

## Prochaines étapes techniques

1. Enrichir `decision_tree.json` avec le professionnel de santé du centre
   (plus de symptômes, expressions locales supplémentaires)
2. Remplacer `sms_simulator.py` par un vrai appel à SMS Gateway for Android
   une fois le téléphone du centre disponible
3. Ajouter l'authentification basique pour un futur tableau de bord du centre
4. Passer de SQLite à Supabase quand on sort du test local (1 ligne à changer
   dans `database.py`)
