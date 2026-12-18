# CarPool — démarrer les services Django

CarPool utilise cinq services métier Django indépendants. Le User Service intègre la vérification du selfie et de la CNI à partir de la logique du dossier `Example_recon_faciale`; il ne dépend pas de ce dossier au démarrage. Les pages restent en HTML, Tailwind CSS chargé par CDN et JavaScript natif. Une plateforme Python ajoute une passerelle, un service de configuration, un registre de services et un bus d’événements RabbitMQ. **Node.js, npm et `node_modules` ne sont pas nécessaires.**

## Prérequis

- Python 3.10 ou ultérieur
- PostgreSQL démarré et configuré selon les variables du fichier `.env` à la racine
- L’environnement virtuel et les dépendances Python du service choisi
- Pour comparer le selfie à la CNI : Pillow et OpenCV contrib installés dans l’environnement du User Service. Aucun compte ni identifiant AWS n’est demandé.
- Une connexion Internet pour charger Tailwind CSS dans le navigateur et les cartes OpenStreetMap

Copiez `.env.example` en `.env` si vous n’avez pas encore de configuration, puis remplacez les mots de passe et secrets avant le premier démarrage. Gardez `JWT_SIGNING_KEY` et `INTERNAL_API_KEY` identiques entre les services, car ils servent aux échanges internes. `CORS_ALLOWED_ORIGINS` contient les origines des services Django et de la passerelle.

Le fichier `.env` à la racine fournit les variables PostgreSQL (`POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`) et les identifiants des cinq services (`AUTH_DB_USER`/`AUTH_DB_PASSWORD`, `TRIP_DB_USER`/`TRIP_DB_PASSWORD`, `BOOKING_DB_USER`/`BOOKING_DB_PASSWORD`, `MESSAGING_DB_USER`/`MESSAGING_DB_PASSWORD`, `USER_DB_USER`/`USER_DB_PASSWORD`). Le dépôt contient `infra/docker-compose.yml` pour démarrer PostgreSQL si Docker est installé. Depuis la racine :

```sh
docker compose --env-file .env -f infra/docker-compose.yml up -d postgres
```

Au premier démarrage d’une base vide, le script `infra/postgres-init/01-create-service-roles.sh` crée les rôles et schémas isolés attendus par Django (`auth_service`, `trip_service`, `booking_service`, `messaging_service`, `user_service`). Le script est exécuté une seule fois par volume PostgreSQL. Si vous réinitialisez volontairement la base locale, supprimez le volume avec `docker compose --env-file .env -f infra/docker-compose.yml down -v` avant de la relancer; cette commande efface toutes les données locales.

## Architecture microservices Python

Le fonctionnement intégré suit le chemin suivant :

```text
Navigateur → API Gateway :8080 → Service Registry :8500 → service Django
                                      ↑ annonces/heartbeats
Configuration Service :8501 ─────────┘
Trajets et réservations → RabbitMQ → Messaging Service
```

Chaque composant a un rôle séparé :

| Composant | Port local | Responsabilité |
|---|---:|---|
| API Gateway Django | 8080 | Point d’entrée unique; route `/auth/`, `/trips/`, `/bookings/`, `/messaging/`, `/profiles/` vers les services enregistrés et sert les fichiers statiques partagés. |
| Service Registry Python | 8500 | Enregistre les instances, renouvelle leurs baux et permet à la passerelle et aux clients internes de trouver une adresse active. |
| Configuration Service Python | 8501 | Fournit les routes de la passerelle et les paramètres publics du bus depuis `backend/config-service/config.json`. Les secrets ne sont jamais renvoyés par son API. |
| RabbitMQ | 5672 | Bus AMQP durable; l’interface de gestion locale est sur le port 15672. |
| Services métier Django | 8000–8004 | Authentification, trajets, réservations, messagerie et profils; chacun conserve sa base/schéma PostgreSQL dédié. |

Les services Python sont dans `backend/gateway-service`, `backend/config-service` et `backend/registry-service`. `backend/shared/platform_client.py` interroge configuration et registre; les clients HTTP entre services résolvent leurs destinations depuis le registre en mode intégré. Le lancement individuel Django conserve les URL directes comme mode de dépannage.

Le registre utilise des baux en mémoire de 60 secondes. `scripts/start_stack.py` annonce les cinq services Django après leur démarrage, puis renouvelle leurs baux; un redémarrage de cette pile réenregistre les instances. Il n’y a pas de données de registre persistées à restaurer.

Les événements `trip.published`, `trip.cancelled`, `trip.started`, `trip.completed`, `booking.created`, `booking.confirmed` et `booking.cancelled` sont publiés sur l’échange durable `carpool.events` avec Pika. La file durable `carpool.messaging-events` reçoit `trip.*` et `booking.*`; le worker du service Messagerie les enregistre de façon idempotente dans sa table `EventInbox`. Ces événements servent de base aux traitements asynchrones futurs. La réponse de l’API métier n’est pas bloquée si RabbitMQ est momentanément indisponible; dans ce cas, l’échec est journalisé. L’implémentation actuelle ne possède pas encore de transactional outbox.

### Étapes de mise en place et lancement intégré

1. **Préparer la configuration.** Depuis la racine, copiez `.env.example` vers `.env`. Définissez des mots de passe propres à chaque rôle PostgreSQL et RabbitMQ, une clé Django, une clé `JWT_SIGNING_KEY` commune aux services et un `INTERNAL_API_KEY` commun. La comparaison obligatoire selfie–CNI fonctionne localement avec OpenCV YuNet et SFace; aucune clé AWS ni aucun service cloud de reconnaissance n’est requis. Les modèles sont téléchargés une fois, à la première comparaison, puis conservés localement et vérifiés par empreinte. Si le mot de passe RabbitMQ contient des caractères spéciaux, encodez-le dans `RABBITMQ_URL` au format URL.

2. **Installer les environnements Python.** Chaque service garde son propre environnement virtuel. La passerelle a également besoin de Django, `requests` et `python-dotenv`; les producteurs et le worker installent Pika depuis leurs fichiers de dépendances.

   ```sh
   for service in auth-service trip-service booking-service messaging-service user-service gateway-service; do
     (cd "backend/$service" && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt)
   done
   ```

3. **Démarrer les dépendances d’infrastructure.** Compose charge ici explicitement le `.env` racine. PostgreSQL initialise les cinq rôles/schémas au premier démarrage du volume; RabbitMQ conserve ses files dans son propre volume.

   ```sh
   docker compose --env-file .env -f infra/docker-compose.yml up -d postgres rabbitmq
   ```

4. **Créer/mettre à jour les tables Django.** Les migrations sont appliquées séparément dans chaque schéma. La commande des communes est idempotente et prépare les formulaires de trajets.

   ```sh
   for service in auth-service trip-service booking-service messaging-service user-service; do
     (cd "backend/$service" && .venv/bin/python manage.py migrate)
   done
   (cd backend/trip-service && .venv/bin/python manage.py seed_localities)
   (cd backend/trip-service && .venv/bin/python manage.py seed_demo_trips)
   ```

   `seed_demo_trips` ajoute six trajets et trois véhicules fictifs pour explorer la recherche. Cette commande est facultative; elle peut être relancée sans créer de doublons.

5. **Démarrer la plateforme Python.** Fermez d’abord les anciens serveurs s’ils occupent les ports 8000–8004. Le superviseur démarre configuration, registre, les cinq services Django, la passerelle puis le consommateur RabbitMQ. Les logs de tous les processus apparaissent dans ce terminal.

   ```sh
   python3 scripts/start_stack.py
   ```

6. **Ouvrir l’application par la passerelle.** Utilisez le port 8080 comme origine unique; le navigateur ne contacte plus directement les ports des services.

   - Accueil et recherche : <http://127.0.0.1:8080/trips/>
   - Connexion et inscription : <http://127.0.0.1:8080/auth/> et <http://127.0.0.1:8080/auth/register/>
   - Publier / espace conducteur : <http://127.0.0.1:8080/trips/publish/> et <http://127.0.0.1:8080/trips/company/>
   - Réservations / suivi : <http://127.0.0.1:8080/bookings/reservations/confirmed/> et <http://127.0.0.1:8080/bookings/current-trip/>
   - Messagerie / profil : <http://127.0.0.1:8080/messaging/> et <http://127.0.0.1:8080/profiles/>
   - Santé de la passerelle : <http://127.0.0.1:8080/health/>

   `Ctrl+C` arrête les processus Python et retire leurs enregistrements du registre. PostgreSQL et RabbitMQ restent actifs dans Docker. Pour les arrêter sans supprimer les données, lancez `docker compose --env-file .env -f infra/docker-compose.yml stop postgres rabbitmq`.

### Flux des échanges

1. Le Service Registry et le Configuration Service démarrent sur des ports locaux distincts. Les points `/health/` permettent de vérifier leur disponibilité; les routes internes demandent `X-Internal-Key`.
2. `start_stack.py` démarre chaque service Django, attend sa page de santé HTTP, puis envoie au registre le nom du service, son identifiant d’instance et son URL. Il renouvelle ensuite les baux périodiquement.
3. À chaque requête, l’API Gateway lit le plan de routage auprès du Configuration Service, puis récupère une instance active auprès du registre. Il transmet méthode, chemin, paramètres, corps et en-têtes utiles au service, et renvoie sa réponse au navigateur.
4. Les appels métier synchrones entre réservations, trajets, profils et authentification résolvent aussi l’adresse du destinataire via le registre lorsque `SERVICE_DISCOVERY_ENABLED=True`.
5. Après une création de trajet ou un changement de réservation, le service producteur envoie un événement JSON versionné à RabbitMQ. Le worker Messagerie confirme chaque message après son insertion; la clé d’événement unique évite les doublons lors d’une nouvelle livraison.
6. À l’inscription, un compte Particulier choisit le parcours Passager ou Conducteur. Les deux parcours peuvent rechercher et réserver; seul le Conducteur peut publier. Le parcours Conducteur ajoute l’enregistrement d’un véhicule (marque et nombre de places obligatoires, autres détails facultatifs). Le selfie et le recto de la CNI sont comparés localement avec YuNet/SFace; la connexion par visage reste facultative.
7. Lors de la publication, un même sélecteur propose les villes desservies et les quartiers habités trouvés avec OpenStreetMap. Les suggestions de quartier sont rattachées à leur ville et les lieux de type stade, parking ou commerce sont écartés de cette liste. Le conducteur peut aussi sélectionner un point de rendez-vous précis pour chaque extrémité; cela permet les trajets entre deux lieux d’une même ville. OpenStreetMap/OSRM estime la distance routière; le prix affiché par place est `max(500, ceil(distance_km × TRIP_PRICE_PER_KM ÷ 100) × 100)` FCFA. Le tarif de référence est 50 FCFA/km par place, arrondi aux 100 FCFA supérieurs, avec un minimum de 500 FCFA; il se règle avec `TRIP_PRICE_PER_KM` dans `.env`.

#### Sources et limites des données géographiques

- Le [Géoportail national de l’INC](https://www.geoportail.cm/rest-services) publie des services WFS/WMS, notamment pour les limites administratives. Son [catalogue national](https://www.geoportail.cm/en/national-atlas) décrit les limites régionales, mais ne fournit pas actuellement un inventaire public exhaustif et géoréférencé des quartiers de toutes les villes.
- L’[INC présente son Fichier national des localités](https://www.inc-cameroon.cm/fichier-des-localites/) comme un référentiel de localités avec coordonnées et rattachement administratif. La page consultée ne donne accès qu’à des livraisons régionales; ce fichier ne remplace donc pas un catalogue complet des quartiers urbains.
- L’[annuaire statistique 2024 du MINHDU](https://www.minhdu.gov.cm/wp-content/uploads/2026/03/ANNUAIRE-MINHDU-2024-FR.pdf) documente des quartiers dans plusieurs communes, mais sous forme d’exemples de projets et sans géométrie complète pour chaque ville.
- Le sélecteur utilise donc les noms et positions disponibles dans OpenStreetMap via Nominatim. OSM est une base cartographique collaborative, utile mais incomplète et non officielle; la liste affichée correspond aux quartiers qu’elle contient et ne peut pas être présentée comme exhaustive. Les résultats gardent leur type et leur identifiant OSM pendant la recherche afin d’éviter de confondre un quartier avec un stade ou un lieu homonyme.

Configuration et registre n’exigent pas de base de données. L’API Gateway n’écrit pas de données métier. Les données des services métier restent dans PostgreSQL. La console de gestion RabbitMQ, <http://127.0.0.1:15672/>, utilise les identifiants `RABBITMQ_DEFAULT_USER` et `RABBITMQ_DEFAULT_PASS` du `.env`.

### Contrats des services de plateforme

| Service | Route | Accès | Usage |
|---|---|---|---|
| Configuration | `GET /health/` | Public | Liveness check. |
| Configuration | `GET /api/v1/config/` | `X-Internal-Key` | Renvoie la version, la table des préfixes de passerelle et les paramètres non secrets du bus. |
| Registry | `GET /health/` | Public | Liveness check. |
| Registry | `POST /api/v1/instances/` | `X-Internal-Key` | Enregistre `{service, instance_id, base_url}` et ouvre un bail. |
| Registry | `PUT /api/v1/instances/{service}/{instance_id}/heartbeat/` | `X-Internal-Key` | Renouvelle le bail de l’instance. |
| Registry | `GET /api/v1/services/{service}/` | `X-Internal-Key` | Renvoie une instance encore active, sinon 404. |
| Registry | `DELETE /api/v1/instances/{service}/{instance_id}/` | `X-Internal-Key` | Retire l’instance à l’arrêt propre. |
| Gateway | `GET /health/` | Public | Vérifie le Gateway, la configuration et le registre. Renvoie 503 si un composant de plateforme manque. |

La configuration modifiable se trouve dans `backend/config-service/config.json`. Les clés de service doivent correspondre aux noms utilisés dans l’enregistrement (`auth`, `trip`, `booking`, `messaging`, `profile`); les préfixes d’URL correspondants sont déclarés dans `gateway.routes`.

Les événements publiés ont la forme `{id, type, version, source, occurred_at, payload}`. `id` est un UUID unique, `occurred_at` est en UTC et `payload` ne transporte que les identifiants et champs nécessaires aux consommateurs. La boîte de réception `EventInbox` garde l’UUID comme clé primaire pour rendre la consommation répétée idempotente.

### Fichiers d’architecture

- `backend/gateway-service/` : reverse proxy Django et service statique partagé.
- `backend/config-service/` : service de configuration Python sans base de données.
- `backend/registry-service/` : registre Python avec baux et API de découverte.
- `backend/user-service/profiles/face_engine.py` et `identity_verification.py` : comparaison du selfie avec le portrait de la CNI inspirée du dossier `Example_recon_faciale`.
- `backend/shared/platform_client.py` : client du registre/configuration utilisé par le contexte HTML et les appels HTTP interservices.
- `backend/shared/event_bus.py` : publication RabbitMQ versionnée avec confirmation du broker.
- `backend/messaging-service/messaging/management/commands/consume_events.py` : consommateur avec ack après persistance et réinsertion en file si le stockage échoue.
- `scripts/start_stack.py` : démarrage, enregistrement, heartbeat et arrêt des processus Python.
- `infra/docker-compose.yml` : PostgreSQL et RabbitMQ avec volumes persistants.

Le registre est volontairement en mémoire pour ce lancement local. En production, il faut lui donner une persistance ou employer un registre dédié, protéger les communications avec TLS et remplacer la publication best-effort par un transactional outbox pour éviter la perte d’un événement si un service tombe juste après sa transaction SQL.

### Dépannage de la plateforme

- **`No module named pika`** : réactivez l’environnement du service indiqué et réinstallez son `requirements.txt`; Pika est utilisé par les producteurs trajets/réservations et le worker Messagerie.
- **La passerelle retourne 503** : consultez les logs du Configuration Service et du Registry, puis vérifiez `/health/` sur le port 8080. Une instance expire si le superviseur ne renouvelle plus son bail.
- **`Service ... introuvable` entre services** : démarrez la pile avec `scripts/start_stack.py`; le lancement direct d’un seul `runserver` garde la découverte désactivée et utilise les URL locales.
- **Le worker ne reçoit aucun événement** : vérifiez l’état RabbitMQ, la valeur de `RABBITMQ_URL` et les logs du consommateur. Vérifiez aussi que la migration `messaging.0002_eventinbox` a été appliquée.
- **Page sans CSS derrière la passerelle** : gardez `STATIC_URL='/static/'` sur les services. La passerelle sert le répertoire partagé `backend/shared/static/` à `/static/`.
- **Ports déjà utilisés** : arrêtez les anciens serveurs lancés séparément avant `scripts/start_stack.py`, ou fermez leurs terminaux avec `Ctrl+C`.
- **Le rôle Conducteur/Passager ne semble pas pris en compte** : déconnectez-vous puis reconnectez-vous pour recevoir un jeton contenant le rôle du compte. Les anciens jetons émis avant cette modification ne le contiennent pas.
- **Véhicule demandé avant publication** : dans l’étape « Véhicule, places et prix », choisissez « Enregistrer un véhicule ». Seule la marque et la capacité sont requises; modèle et immatriculation sont facultatifs. Les documents et l’assurance ne sont pas contrôlés dans ce MVP.
- **Comparaison selfie–CNI indisponible** : vérifiez que `opencv-contrib-python-headless` et Pillow sont installés dans le venv du User Service, que `FACE_ENGINE=local` est défini et que le disque dispose d’assez d’espace pour télécharger les modèles YuNet/SFace à la première comparaison. Aucune clé AWS n’est nécessaire.
- **Ville non détectée dans le profil** : autorisez la géolocalisation depuis le navigateur; la page convertit la position en ville avec Nominatim d’OpenStreetMap et enregistre le résultat automatiquement.
- **Message de configuration manquante de Docker** : exécutez Compose avec `--env-file .env` depuis la racine du dépôt.

## Mode autonome — lancer un seul service sans passerelle

Ce mode sert au développement isolé d’un service métier. Il utilise ses URL directes `127.0.0.1:8000` à `:8004`; les appels interservices utilisent le fallback local tant que `SERVICE_DISCOVERY_ENABLED` n’est pas activé. Pour le parcours complet avec gateway, registre et bus, suivez plutôt les étapes intégrées ci-dessus.

Depuis la racine du dépôt, choisissez le service, activez son environnement virtuel, appliquez ses migrations puis lancez Django. Exemple pour le service d’authentification :

```sh
cd backend/auth-service
source .venv/bin/activate
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

Ouvrez ensuite <http://127.0.0.1:8000/>. Remplacez `auth-service` et le port par les valeurs ci-dessous pour lancer un autre service :

| Service | Dossier | Port | Page principale |
|---|---|---:|---|
| Authentification | `backend/auth-service` | 8000 | `/` |
| Trajets et recherche | `backend/trip-service` | 8001 | `/` |
| Réservations | `backend/booking-service` | 8002 | `/reservations/confirmed/` |
| Messagerie | `backend/messaging-service` | 8003 | `/` |
| Profils | `backend/user-service` | 8004 | `/` |

Par exemple, pour lancer le service des trajets :

```sh
cd backend/trip-service
source .venv/bin/activate
python manage.py migrate
python manage.py runserver 127.0.0.1:8001
```

Chaque terminal de service doit garder son serveur actif. Pour utiliser les parcours complets, lancez les services concernés dans des terminaux séparés : les pages appellent les autres services aux adresses `127.0.0.1:8000` à `127.0.0.1:8004`.

## Liens des vues

Lancez le service associé au port avant d’ouvrir son lien.

### Authentification — port 8000

- [Connexion](http://127.0.0.1:8000/)
- [Créer un compte](http://127.0.0.1:8000/register/)
- [Administration Django](http://127.0.0.1:8000/admin/)

### Trajets — port 8001

- [Accueil et recherche](http://127.0.0.1:8001/)
- [Résultats de recherche](http://127.0.0.1:8001/search/)
- Détail d’un trajet : `http://127.0.0.1:8001/trips/<uuid-du-trajet>/`
- [Publier un trajet](http://127.0.0.1:8001/publish/)
- [Espace conducteur / compagnie](http://127.0.0.1:8001/company/)
- [Administration Django](http://127.0.0.1:8001/admin/)

### Réservations — port 8002

- [Confirmation (demande un identifiant de réservation)](http://127.0.0.1:8002/reservations/confirmed/)
- Détail d’une réservation : `http://127.0.0.1:8002/reservations/<uuid-de-reservation>/confirmed/`
- [Suivi générique d’un trajet](http://127.0.0.1:8002/current-trip/)
- Suivi d’une réservation : `http://127.0.0.1:8002/reservations/<uuid-de-reservation>/current-trip/`
- [Administration Django](http://127.0.0.1:8002/admin/)

### Messagerie — port 8003

- [Boîte de réception](http://127.0.0.1:8003/)
- [Administration Django](http://127.0.0.1:8003/admin/)

### Profils — port 8004

- [Mon profil](http://127.0.0.1:8004/)
- [Console de modération](http://127.0.0.1:8004/admin-console/) — accès réservé au personnel connecté
- [Administration Django](http://127.0.0.1:8004/admin/)

## Comptes de test locaux

Ces comptes de démonstration sont créés par les commandes de préparation des données. Leurs numéros sont déjà confirmés pour tester les parcours. Utilisez le numéro complet ou le numéro local pour vous connecter :

| Rôle | Téléphone | Mot de passe |
|---|---|---|
| Chauffeur 1 | `+237699987401` | `CarPool-Test-2026!` |
| Chauffeur 2 | `+237699987402` | `CarPool-Test-2026!` |
| Chauffeur 3 | `+237699987403` | `CarPool-Test-2026!` |
| Chauffeur 4 | `+237699987404` | `CarPool-Test-2026!` |
| Passagère | `+237699987405` | `CarPool-Test-2026!` |

Les quatre comptes Chauffeur sont des particuliers avec le rôle Conducteur; ils peuvent publier et réserver. Le dernier compte suit le parcours Passager et peut réserver, mais l’API refuse ses publications.

### Préparer les données de démonstration

Après les migrations, exécutez depuis la racine :

```sh
(cd backend/auth-service && .venv/bin/python manage.py seed_demo_accounts)
(cd backend/user-service && .venv/bin/python manage.py migrate && .venv/bin/python manage.py seed_demo_profiles)
(cd backend/trip-service && .venv/bin/python manage.py seed_demo_trips)
(cd backend/booking-service && .venv/bin/python manage.py seed_demo_reservation)
```

Ces commandes ajoutent les cinq comptes ci-dessus, leurs profils sans images fictives, quatre véhicules de démonstration et dix trajets répartis entre quatre chauffeurs. Un trajet est marqué « en cours » et reçoit une réservation confirmée pour tester le partage et le suivi GPS; la commande affiche son URL côté passager. Les neuf autres trajets sont répartis sur les cinq prochains jours. Les commandes sont idempotentes.

## Si l’environnement virtuel n’existe pas

Dans le dossier du service choisi :

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

Pour un autre service, utilisez son propre `requirements.txt` et son port dans le tableau. Ne partagez pas un même environnement virtuel entre services.

## Erreurs fréquentes

- **`ModuleNotFoundError: No module named 'shared'`** : lancez `manage.py` depuis le dossier du service, comme dans les exemples. Les réglages ajoutent également `backend/` au chemin Python pour importer les utilitaires partagés.
- **Erreur de connexion PostgreSQL** : vérifiez que PostgreSQL tourne, que le `.env` racine existe et que ses identifiants, noms de base, rôles et schémas sont corrects.
- **Docker affiche que `POSTGRES_DB` ou `POSTGRES_USER` n’est pas défini** : lancez Compose depuis la racine en passant explicitement `--env-file .env`, comme dans l’exemple ci-dessus.
- **Erreur de table manquante** : activez le venv du bon service puis lancez `python manage.py migrate` depuis son dossier.
- **Tailwind ne s’affiche pas** : le gabarit charge le Play CDN officiel. Vérifiez l’accès Internet et la console du navigateur. Les styles et animations propres à CarPool restent dans `backend/shared/static/css/carpool.css`.
- **Leaflet introuvable** : ses fichiers sont déjà présents dans `backend/shared/static/vendor/leaflet/` ; il n’est pas nécessaire d’installer npm ni de reconstruire les assets pour lancer Django.
- **Tuiles de carte OpenStreetMap en 403** : vérifiez que la réponse HTML n’impose pas une politique `Referrer-Policy: same-origin`. OpenStreetMap exige que les pages web envoient le référent pour charger ses tuiles. Les services Trajets et Réservations définissent maintenant `strict-origin-when-cross-origin`; redémarrez ces services puis rechargez la page.
- **Recherche de lieu OpenStreetMap refusée (Nominatim 403)** : le service bloque les requêtes dont le `User-Agent` n’identifie pas l’application. Le réglage par défaut de CarPool fournit maintenant un identifiant explicite. Si `OSM_NOMINATIM_USER_AGENT` est défini dans l’environnement, remplacez sa valeur par un identifiant stable tel que `CarPool/0.1 (+https://github.com/megane-kassandra/CarPool)`, puis redémarrez le service trajets. L’API CarPool présente ce refus amont comme une erreur 503 et précise maintenant la cause dans le détail.
- **Une page s’ouvre mais une action échoue** : elle peut dépendre d’un autre service (par exemple les réservations appellent le service trajets). Lancez aussi ce service et vérifiez ses URL dans le `.env` si elles ont été personnalisées.

Le Play CDN Tailwind permet le développement sans installation ni reconstruction, mais Tailwind le réserve au développement et ne le recommande pas pour la production. Les cartes utilisent les tuiles OpenStreetMap et, selon la page, Nominatim et OSRM. Elles nécessitent un accès réseau. Le GPS du navigateur nécessite l’autorisation de localisation et fonctionne en production sur HTTPS.
