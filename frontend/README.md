# CarPool — interfaces Django MVT

Pour lancer les services, voir le [guide de démarrage à la racine](../README.md). Tailwind CSS 4 est importé directement dans `backend/shared/templates/shared/base.html` via son Play CDN officiel. Aucune installation npm ou reconstruction CSS n’est requise ; le navigateur doit avoir accès à Internet.

Chaque service Django sert sa page HTML depuis son application (`accounts`, `profiles`, `bookings`, `messaging`, `trips`). Les endpoints REST restent disponibles pour le JavaScript et les appels interservices. Le style utilitaire Tailwind est généré dans le navigateur, et les interactions sont écrites en JavaScript natif.

Les styles propres à CarPool et les fichiers Leaflet sont servis localement depuis `backend/shared/static/`. Les réglages de chaque service chargent également les gabarits partagés depuis `backend/shared/templates/`.

Le Play CDN est prévu pour le développement ; la documentation officielle Tailwind ne le recommande pas pour la production.

## Carte, recherche et GPS

Le trip-service affiche Leaflet avec les tuiles standard OpenStreetMap. La recherche d’adresse interroge Nominatim après validation du formulaire; les fiches de trajet géocodent aussi leurs communes si leurs coordonnées ne sont pas déjà connues. L’API Django applique un cache et limite les requêtes. Le calcul d’itinéraire utilise OSRM. La position GPS simple vient du navigateur et reste dans la page; le partage d’un trajet utilise les endpoints GPS authentifiés existants. Dans les deux cas, la géolocalisation nécessite l’autorisation de l’utilisateur et un contexte sécurisé (HTTPS en production).

La carte affiche l’attribution OpenStreetMap et un lien de signalement. Les services publics de tuiles et de géocodage sont limités et fournis sans garantie de disponibilité. Le serveur OSRM public est une démonstration; pour une mise en production, configurez `OSRM_ROUTING_URL` vers un service adapté ou auto-hébergé. `OSM_NOMINATIM_URL` et `OSM_NOMINATIM_USER_AGENT` permettent de configurer le géocodeur.

Le bouton de position simple affiche la position dans le navigateur sans l’envoyer au serveur. Les commandes de partage et de suivi d’un trajet utilisent l’API GPS existante avec un identifiant de trajet et un JWT. La connexion conserve actuellement le jeton dans les stockages de session et local du navigateur ainsi que dans un cookie partagé entre les ports locaux des services. Quitter la page arrête le partage si le navigateur peut terminer la requête.
