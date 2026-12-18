# CarPool — consignes pour les diagrammes Mermaid

Ce document sert de référence pour produire les illustrations à intégrer au rapport. Les diagrammes doivent refléter les modèles présents dans `backend/` et le déploiement décrit dans `infra/docker-compose.yml`.

## Consignes graphiques et de fidélité au code

- Garder les noms de classes et de champs tels qu’ils existent dans Django ; les libellés d’associations peuvent être en français.
- Montrer toutes les classes listées dans les diagrammes, les principales clés et les relations présentes dans le code.
- Dans les images finales, **souligner visuellement les clés primaires (PK)**.
- Pour les MCD, conserver les entités en rectangles et les associations en **cercles**. Écrire les cardinalités près des liens.
- Les liens pointillés représentent des identifiants UUID échangés entre services : ce sont des références logiques, **pas des clés étrangères**.
- Ne pas inventer de classe `Company`, `Payment` ou de microservice `Review`. `COMPANY` est une valeur de `AuthUser.account_type`; le paiement est simulé dans le cycle de réservation; `TripReview` est un modèle de `Booking`.
- `Vehicle`, `CompanyDriver`, `Locality` et `Trip` appartiennent au service `Trip`. Les avis, notifications, incidents et SOS appartiennent à `Booking`.
- Exporter les images en PNG haute résolution ou en SVG, fond blanc, texte lisible à la taille d’une page A4. Envoyer les fichiers finaux en conservant les noms suggérés dans les titres ci-dessous.

## 1. Diagramme de classes — comptes et mobilité

Nom de fichier suggéré : `classes_comptes_mobilite.png`

```mermaid
classDiagram
 direction LR
 class AuthUser {
   +UUID id
   +string phone_number
   +string account_type
   +bool phone_verified
   +bool is_active
   +bool is_staff
   +datetime date_joined
 }
 class PhoneOTP {
   +AutoField id
   +string code_digest
   +datetime expires_at
   +smallint attempts
   +datetime created_at
 }
 class Profile {
   +UUID user_id
   +string account_type
   +string first_name
   +string last_name
   +string city
   +string bio
   +int rating_sum
   +int rating_count
   +binary photo
   +string verification_status
   +float verification_score
   +bool face_login_enabled
 }
 class FaceAttempt {
   +AutoField id
   +UUID user_id
   +bool success
   +float similarity
   +datetime created_at
 }
 class RatingEvent {
   +UUID review_id
   +UUID user_id
   +smallint rating
   +datetime created_at
 }
 class Locality {
   +AutoField id
   +string name
   +string region
   +bool is_active
 }
 class LocalityNeighbor {
   +AutoField id
   +int locality_id
   +int neighbor_id
 }
 class Trip {
   +UUID id
   +UUID driver_id
   +string publisher_account_type
   +int origin_id
   +int destination_id
   +datetime departure_at
   +int price_per_seat
   +smallint seats_total
   +smallint seats_available
   +UUID vehicle_id
   +UUID assigned_company_driver_id
   +bool express_enabled
   +bool gps_sharing_enabled
   +string status
 }
 class TripLocation {
   +AutoField id
   +UUID trip_id
   +decimal latitude
   +decimal longitude
   +smallint accuracy_m
   +datetime updated_at
 }
 class Vehicle {
   +UUID id
   +UUID owner_id
   +string registration
   +string make
   +string model_name
   +smallint capacity
   +binary registration_document
   +binary insurance_document
   +date insurance_expires_at
   +string status
 }
 class CompanyDriver {
   +UUID id
   +UUID company_id
   +string full_name
   +string license_number
   +binary license_document
   +binary photo
   +string status
 }
 class RoadReport {
   +UUID id
   +UUID reporter_id
   +string category
   +decimal latitude
   +decimal longitude
   +string description
   +string status
   +datetime expires_at
 }

 AuthUser "1" --> "0..1" PhoneOTP : OneToOne FK
 Locality "1" --> "0..*" Trip : origin FK
 Locality "1" --> "0..*" Trip : destination FK
 Locality "1" --> "0..*" LocalityNeighbor : locality FK
 Locality "1" --> "0..*" LocalityNeighbor : neighbor FK
 Trip "1" --> "0..1" TripLocation : OneToOne FK
 AuthUser ..> Profile : même UUID, sans FK
 Profile ..> FaceAttempt : user_id UUID, sans FK
 Profile ..> RatingEvent : user_id UUID, sans FK
 AuthUser ..> Trip : driver_id UUID, sans FK
 AuthUser ..> Vehicle : owner_id UUID, sans FK
 AuthUser ..> CompanyDriver : company_id UUID, sans FK
 AuthUser ..> RoadReport : reporter_id UUID, sans FK
 Vehicle ..> Trip : vehicle_id UUID, sans FK
 CompanyDriver ..> Trip : assigned_company_driver_id UUID, sans FK
```

**Clés primaires à souligner dans le dessin :** `AuthUser.id`, `PhoneOTP.id`, `Profile.user_id`, `FaceAttempt.id`, `RatingEvent.review_id`, `Locality.id`, `LocalityNeighbor.id`, `Trip.id`, `TripLocation.id`, `Vehicle.id`, `CompanyDriver.id`, `RoadReport.id`.

## 2. Diagramme de classes — réservations et messagerie

Nom de fichier suggéré : `classes_reservations_messagerie.png`

```mermaid
classDiagram
 direction LR
 class Reservation {
   +UUID id
   +UUID trip_id
   +UUID passenger_id
   +UUID driver_id
   +smallint seats
   +int price_per_seat
   +string status
   +datetime expires_at
   +string departure_code_digest
   +bool is_express
   +decimal pickup_latitude
   +decimal pickup_longitude
 }
 class IncidentReport {
   +UUID id
   +UUID reservation_id
   +UUID reporter_id
   +string category
   +string description
   +string status
   +datetime created_at
 }
 class TripReview {
   +UUID id
   +UUID reservation_id
   +UUID reviewer_id
   +UUID reviewed_user_id
   +smallint rating
   +string comment
   +bool rating_synced
   +datetime created_at
 }
 class Notification {
   +UUID id
   +UUID user_id
   +UUID reservation_id
   +string event
   +string message
   +datetime created_at
   +datetime read_at
 }
 class SOSAlert {
   +UUID id
   +UUID reservation_id
   +UUID reporter_id
   +decimal latitude
   +decimal longitude
   +string message
   +string status
   +datetime created_at
 }
 class Conversation {
   +UUID id
   +UUID reservation_id
   +UUID trip_id
   +UUID passenger_id
   +UUID driver_id
   +datetime created_at
 }
 class Message {
   +UUID id
   +UUID conversation_id
   +UUID sender_id
   +text body
   +datetime created_at
 }
 class EventInbox {
   +UUID event_id
   +string event_type
   +string source
   +JSON payload
   +datetime occurred_at
   +datetime received_at
 }

 Reservation "1" --> "0..*" IncidentReport : FK
 Reservation "1" --> "0..*" TripReview : FK
 Reservation "1" --> "0..*" Notification : FK
 Reservation "1" --> "0..*" SOSAlert : FK
 Conversation "1" --> "0..*" Message : FK
 Reservation ..> Conversation : reservation_id unique, sans FK
 Reservation ..> Trip : trip_id UUID, sans FK
 Reservation ..> AuthUser : passenger_id / driver_id UUID, sans FK
 Conversation ..> Trip : trip_id UUID, sans FK
 Conversation ..> AuthUser : passenger_id / driver_id UUID, sans FK
```

**Clés primaires à souligner dans le dessin :** `Reservation.id`, `IncidentReport.id`, `TripReview.id`, `Notification.id`, `SOSAlert.id`, `Conversation.id`, `Message.id`, `EventInbox.event_id`.

## 3. MCD 1/2 — comptes et mobilité

Nom de fichier suggéré : `mcd_comptes_mobilite.png`

Les associations matérialisées par les clés étrangères sont les seules montrées par des cercles. Les liens UUID vers les autres services sont signalés en note, sans association FK.

```mermaid
flowchart LR
 AuthUser["AuthUser<br/>PK id : UUID<br/>phone_number unique<br/>account_type, phone_verified"]
 PhoneOTP["PhoneOTP<br/>PK id<br/>FK user_id : OneToOne<br/>code_digest, expires_at, attempts"]
 Profile["Profile<br/>PK user_id : UUID<br/>names, city, bio, photo<br/>verification_status, rating_sum/count"]
 FaceAttempt["FaceAttempt<br/>PK id<br/>user_id : UUID<br/>success, similarity, created_at"]
 RatingEvent["RatingEvent<br/>PK review_id : UUID<br/>user_id : UUID<br/>rating, created_at"]
 Locality["Locality<br/>PK id<br/>name unique, region, is_active"]
 LocalityNeighbor["LocalityNeighbor<br/>PK id<br/>FK locality_id, FK neighbor_id"]
 Trip["Trip<br/>PK id : UUID<br/>FK origin_id, FK destination_id<br/>departure_at, price, seats, status"]
 TripLocation["TripLocation<br/>PK id<br/>FK trip_id : OneToOne<br/>latitude, longitude, accuracy_m"]
 Vehicle["Vehicle<br/>PK id : UUID<br/>owner_id : UUID<br/>registration unique, model, capacity, status"]
 CompanyDriver["CompanyDriver<br/>PK id : UUID<br/>company_id : UUID<br/>full_name, license_number, status"]
 RoadReport["RoadReport<br/>PK id : UUID<br/>reporter_id : UUID<br/>category, coordinates, status, expires_at"]

 RelOTP((détient))
 RelOrigin((origine))
 RelDestination((destination))
 RelLocalityA((locality))
 RelLocalityB((neighbor))
 RelLocation((position courante))
 AuthUser -->|1| RelOTP
 RelOTP -->|0..1| PhoneOTP
 Locality -->|1| RelOrigin
 RelOrigin -->|0..*| Trip
 Locality -->|1| RelDestination
 RelDestination -->|0..*| Trip
 Locality -->|1| RelLocalityA
 RelLocalityA -->|0..*| LocalityNeighbor
 Locality -->|1| RelLocalityB
 RelLocalityB -->|0..*| LocalityNeighbor
 Trip -->|1| RelLocation
 RelLocation -->|0..1| TripLocation
```

À placer comme note hors des associations : `AuthUser/Profile`, `Profile/FaceAttempt`, `Profile/RatingEvent`, `AuthUser/Trip.driver_id`, les propriétaires de véhicule, conducteurs de compagnie et auteurs de signalements sont reliés par UUID, sans FK.

## 4. MCD 2/2 — réservations et messagerie

Nom de fichier suggéré : `mcd_reservations_messagerie.png`

```mermaid
flowchart LR
 Reservation["Reservation<br/>PK id : UUID<br/>trip_id / passenger_id / driver_id : UUID<br/>seats, price_per_seat, status"]
 IncidentReport["IncidentReport<br/>PK id : UUID<br/>FK reservation_id<br/>reporter_id : UUID, category, status"]
 TripReview["TripReview<br/>PK id : UUID<br/>FK reservation_id<br/>reviewer_id / reviewed_user_id : UUID<br/>rating, comment"]
 Notification["Notification<br/>PK id : UUID<br/>FK reservation_id<br/>user_id : UUID, event, message, read_at"]
 SOSAlert["SOSAlert<br/>PK id : UUID<br/>FK reservation_id<br/>reporter_id : UUID, coordinates, status"]
 Conversation["Conversation<br/>PK id : UUID<br/>reservation_id unique : UUID<br/>trip_id / passenger_id / driver_id : UUID"]
 Message["Message<br/>PK id : UUID<br/>FK conversation_id<br/>sender_id : UUID, body, created_at"]
 EventInbox["EventInbox<br/>PK event_id : UUID<br/>event_type, source, payload<br/>occurred_at, received_at"]

 RelIncident((signale))
 RelReview((évalue))
 RelNotification((notifie))
 RelSOS((déclenche))
 RelMessage((contient))
 Reservation -->|1| RelIncident
 RelIncident -->|0..*| IncidentReport
 Reservation -->|1| RelReview
 RelReview -->|0..*| TripReview
 Reservation -->|1| RelNotification
 RelNotification -->|0..*| Notification
 Reservation -->|1| RelSOS
 RelSOS -->|0..*| SOSAlert
 Conversation -->|1| RelMessage
 RelMessage -->|0..*| Message
```

Note à ajouter à côté du MCD : `Reservation.trip_id`, les identifiants de passager/conducteur, ainsi que `Conversation.reservation_id` sont des UUID sans clé étrangère. `EventInbox` conserve les événements consommés ; il n’a pas de relation FK avec les autres entités.

## 5. Schéma de déploiement actuel

Nom de fichier suggéré : `deploiement_actuel_carpool.png`

Ce schéma représente l’environnement réellement décrit par le dépôt : Docker Compose démarre PostgreSQL et RabbitMQ. Les cinq services Django et les services de configuration/découverte sont exécutés comme processus locaux en développement. Ne pas les dessiner comme des conteneurs Docker déjà déployés.

```mermaid
flowchart TB
 Browser["Navigateur web<br/>interface CarPool"]
 Gateway["API Gateway Django<br/>HTTP :8080<br/>pages web et routes /api/v1/"]
 Auth["Auth Service Django<br/>:8000"]
 Trip["Trip Service Django<br/>:8001"]
 Booking["Booking Service Django<br/>:8002"]
 Messaging["Messaging Service Django<br/>:8003"]
 User["User Service Django<br/>:8004"]
 Config["Configuration service<br/>:8501"]
 Registry["Service Registry<br/>:8500 — découverte optionnelle"]
 subgraph Compose["Docker Compose — conteneurs réellement lancés"]
   Postgres["PostgreSQL 16<br/>:5432<br/>base carpool, schémas/rôles par service"]
   Rabbit["RabbitMQ 4<br/>AMQP :5672<br/>management :15672"]
 end
 Worker["Worker Messaging<br/>consume_events"]
 Maps["Services cartographiques externes<br/>OpenStreetMap / Nominatim / OSRM"]

 Browser -->|HTTP| Gateway
 Gateway --> Auth
 Gateway --> Trip
 Gateway --> Booking
 Gateway --> Messaging
 Gateway --> User
 Auth --> Postgres
 Trip --> Postgres
 Booking --> Postgres
 Messaging --> Postgres
 User --> Postgres
 Trip -. événements .-> Rabbit
 Booking -. événements .-> Rabbit
 Rabbit --> Worker
 Worker --> Messaging
 Gateway -. configuration .-> Config
 Gateway -. découverte facultative .-> Registry
 Gateway -. géocodage / itinéraires .-> Maps
```

Ajouter sous le schéma : **Le paiement est simulé dans Booking. En mode local, le code OTP s’affiche dans le terminal. Les services Django ne sont pas inclus dans `infra/docker-compose.yml` ; Compose démarre uniquement PostgreSQL et RabbitMQ.**

## Fichiers à retourner

Merci de fournir cinq images séparées, idéalement en PNG haute résolution ou SVG :

1. `classes_comptes_mobilite.png`
2. `classes_reservations_messagerie.png`
3. `mcd_comptes_mobilite.png`
4. `mcd_reservations_messagerie.png`
5. `deploiement_actuel_carpool.png`

Les images pourront ensuite être intégrées dans le rapport Word et PDF à la place des diagrammes correspondants.
