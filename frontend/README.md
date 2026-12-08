# CarPool — frontend

Interface React et Mapbox GL JS pour la recherche de lieux et les trajets au Cameroun. La carte s’ouvre sur Yaoundé et la recherche Mapbox privilégie les résultats camerounais en français.

## Démarrage

```sh
npm install
cp .env.example .env
# Renseigner VITE_MAPBOX_ACCESS_TOKEN dans .env
npm run dev
```

Le jeton `VITE_MAPBOX_ACCESS_TOKEN` est un jeton public Mapbox : configurez-le avec les restrictions d’URL autorisées dans le tableau de bord Mapbox. Ne placez pas un jeton secret côté navigateur. Le backend utilise séparément `MAPBOX_ACCESS_TOKEN` pour son proxy de calcul d’itinéraire.

Les coordonnées Mapbox sont données dans l’ordre longitude, latitude. Le centre initial correspond à Yaoundé (11.5021, 3.8480). Les points de recherche sont temporaires et ne sont pas enregistrés.
