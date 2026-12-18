from django.utils import timezone
from django.utils.dateparse import parse_date
from django.core.cache import cache
from datetime import timedelta
from math import asin, cos, radians, sin, sqrt
import hashlib
import requests
import threading
import time
from django.conf import settings
from django.db import IntegrityError
from django.http import HttpResponse
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticatedOrReadOnly,IsAuthenticated
from rest_framework.response import Response
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.views import APIView
from shared.event_bus import publish_event
from django.db.models import F, Q
from django.db.models.functions import Least


from .permissions import HasInternalKey
from .models import CompanyDriver, Locality, RoadReport, Trip, TripLocation, Vehicle
from .serializers import (
    LocalitySerializer, TripCreateSerializer, TripSerializer, TripUpdateSerializer,
    SeatsSerializer, TripLocationSerializer, VehicleInputSerializer, VehicleSerializer,
    CompanyDriverInputSerializer, CompanyDriverSerializer, CompanyDriverAssignmentSerializer,
    RouteRequestSerializer, RoadReportCreateSerializer, RoadReportSerializer,
    ExpressPickupSerializer
)

_nominatim_lock = threading.Lock()
_last_nominatim_request = 0.0
_osrm_lock = threading.Lock()
_last_osrm_request = 0.0

def _truthy(value, default=True):
    """Lit un paramètre d'URL comme booléen : '0', 'false', 'non' => False."""
    if value is None:
        return default
    return str(value).lower() not in ('0', 'false', 'non', 'no')

class LocalityListView(generics.ListAPIView):
    serializer_class = LocalitySerializer
    queryset = Locality.objects.filter(is_active=True)
    permission_classes = []
    pagination_class = None


class TripListCreateView(APIView):
    
    """GET : recherche (publique). POST : publier un trajet (connecté)."""
    
    def get(self, request):
        p = request.query_params
        qs = Trip.objects.filter(
            status=Trip.Status.PUBLISHED, departure_at__gt=timezone.now()
        ).select_related('origin', 'destination')

        include_neighbors = _truthy(p.get('include_neighbors'), True)

        for param, field in (('origin', 'origin_id'), ('destination', 'destination_id')):
            raw = p.get(param)
            if not raw:
                continue
            try:
                loc = Locality.objects.get(pk=int(raw))
            except (ValueError, Locality.DoesNotExist):
                return Response({param: 'Commune inconnue.'}, status=400)
            ids = {loc.id}
            if include_neighbors:
                ids |= loc.neighbor_ids()
            qs = qs.filter(**{f'{field}__in': ids})

        if p.get('date'):
            d = parse_date(p['date'])
            if d is None:
                return Response({'date': 'Format attendu : AAAA-MM-JJ.'}, status=400)
            qs = qs.filter(departure_at__date=d)

        try:
            min_seats = int(p.get('min_seats', 1))
        except ValueError:
            return Response({'min_seats': 'Nombre entier attendu.'}, status=400)
        qs = qs.filter(seats_available__gte=max(min_seats, 1))

        return Response(TripSerializer(qs, many=True).data)
    
    
    permission_classes = [IsAuthenticatedOrReadOnly]

    def post(self, request):
        account_type = (request.auth or {}).get('account_type', 'INDIVIDUAL')
        individual_role = (request.auth or {}).get('individual_role')
        can_publish = account_type == 'COMPANY' or (
            account_type == 'INDIVIDUAL' and individual_role == 'DRIVER'
        )
        if not can_publish:
            return Response({'detail': 'Seuls les conducteurs particuliers et les compagnies peuvent publier un trajet.'}, status=403)
        if not (request.auth or {}).get('phone_verified', False):
            return Response({'detail': 'Confirmez votre numéro de téléphone avant de publier.'}, status=403)
        serializer = TripCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        vehicle_id = serializer.validated_data.get('vehicle_id')
        vehicle = Vehicle.objects.filter(
            pk=vehicle_id, owner_id=request.user.id,
        ).first()
        if vehicle is None:
            return Response({'vehicle_id': 'Enregistrez un véhicule qui vous appartient avant de publier.'}, status=409)
        if vehicle.capacity <= serializer.validated_data['seats_total']:
            return Response({'seats_total': 'La capacité du véhicule est insuffisante.'}, status=400)
        trip = serializer.save(
            driver_id=request.user.id,
            publisher_account_type=account_type,
        )
        publish_event('trip.published', 'trip-service', {
            'trip_id': str(trip.id), 'driver_id': str(trip.driver_id),
            'origin_id': trip.origin_id, 'destination_id': trip.destination_id,
            'departure_at': trip.departure_at.isoformat(),
        })
        return Response(TripSerializer(trip).data, status=status.HTTP_201_CREATED)


class TripLocationSuggestionsView(APIView):
    """Suggestions de départ/arrivée tirées des trajets réellement publiés."""
    permission_classes = []

    def get(self, request):
        query = request.query_params.get('q', '').strip()
        field = request.query_params.get('field', 'origin')
        other = request.query_params.get('other', '').strip()
        if field not in ('origin', 'destination'):
            return Response({'detail': 'Le champ doit être origin ou destination.'}, status=400)
        if len(query) < 2:
            return Response({'results': []})

        base = Trip.objects.filter(
            status=Trip.Status.PUBLISHED,
            departure_at__gt=timezone.now(),
            seats_available__gt=0,
        ).select_related('origin', 'destination')
        current_locality = 'origin' if field == 'origin' else 'destination'
        current_meeting = f'{current_locality}_meeting_point'
        other_locality = 'destination' if field == 'origin' else 'origin'
        other_meeting = f'{other_locality}_meeting_point'

        if other:
            base = base.filter(
                Q(**{f'{other_locality}__name__iexact': other})
                | Q(**{f'{other_meeting}__iexact': other})
                | Q(**{f'{other_locality}__name__icontains': other})
                | Q(**{f'{other_meeting}__icontains': other})
            )
        trips = base.filter(
            Q(**{f'{current_locality}__name__icontains': query})
            | Q(**{f'{current_meeting}__icontains': query})
        ).order_by('departure_at')[:500]

        suggestions = {}
        for trip in trips:
            locality = getattr(trip, current_locality)
            meeting = getattr(trip, current_meeting).strip()
            candidates = [(locality.name, f'{locality.name} · Ville', 'city')]
            if meeting and meeting.casefold() != locality.name.casefold():
                candidates.append((meeting, f'{meeting} · {locality.name}', 'meeting-point'))
            for value, label, kind in candidates:
                if query.casefold() not in value.casefold():
                    continue
                item = suggestions.setdefault(value.casefold(), {
                    'value': value, 'label': label, 'kind': kind, 'trip_count': 0,
                })
                item['trip_count'] += 1

        ordered = sorted(
            suggestions.values(),
            key=lambda item: (
                not item['value'].casefold().startswith(query.casefold()),
                -item['trip_count'], item['value'].casefold(),
            ),
        )
        return Response({'results': ordered[:12]})


class VehicleListCreateView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser]

    @staticmethod
    def _can_manage_vehicles(request):
        claims = request.auth or {}
        return claims.get('account_type') == 'COMPANY' or (
            claims.get('account_type') == 'INDIVIDUAL'
            and claims.get('individual_role') == 'DRIVER'
        )

    def get(self, request):
        if not self._can_manage_vehicles(request):
            return Response({'detail': 'La gestion de véhicule est réservée aux conducteurs.'}, status=403)
        vehicles = Vehicle.objects.filter(owner_id=request.user.id)
        return Response(VehicleSerializer(vehicles, many=True).data)

    def post(self, request):
        if not self._can_manage_vehicles(request):
            return Response({'detail': 'La gestion de véhicule est réservée aux conducteurs.'}, status=403)
        serializer = VehicleInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        registration = values.get('registration')
        values['registration'] = (registration or '').strip().upper() or None
        values['make'] = values['make'].strip()
        values['model_name'] = values.get('model_name', '').strip()
        try:
            vehicle = Vehicle.objects.create(
                **values, owner_id=request.user.id,
            )
        except IntegrityError:
            return Response({'registration': 'Cette immatriculation est déjà enregistrée.'}, status=409)
        return Response(VehicleSerializer(vehicle).data, status=201)


class CompanyDriverListCreateView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser]

    def _is_company(self, request):
        return (request.auth or {}).get('account_type') == 'COMPANY'

    def get(self, request):
        if not self._is_company(request):
            return Response({'detail': 'Fonction réservée aux comptes compagnie.'}, status=403)
        drivers = CompanyDriver.objects.filter(company_id=request.user.id)
        return Response(CompanyDriverSerializer(drivers, many=True).data)

    def post(self, request):
        if not self._is_company(request):
            return Response({'detail': 'Fonction réservée aux comptes compagnie.'}, status=403)
        serializer = CompanyDriverInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        document = values.pop('license_document')
        photo = values.pop('photo')
        try:
            driver = CompanyDriver.objects.create(
                **values, company_id=request.user.id,
                license_document=document.read(), license_document_type=document.content_type,
                photo=photo.read(), photo_content_type=photo.content_type,
            )
        except IntegrityError:
            return Response({'license_number': 'Ce permis est déjà enregistré pour votre compagnie.'}, status=409)
        return Response(CompanyDriverSerializer(driver).data, status=201)
    

class MyTripsView(generics.ListAPIView):
    serializer_class = TripSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        return Trip.objects.filter(driver_id=self.request.user.id).select_related('origin', 'destination')


class TripDetailView(APIView):
    permission_classes = [IsAuthenticatedOrReadOnly]

    def _get(self, pk):
        return Trip.objects.select_related('origin', 'destination').filter(pk=pk).first()

    def get(self, request, pk):
        trip = self._get(pk)
        if trip is None:
            return Response({'detail': 'Trajet introuvable.'}, status=404)
        return Response(TripSerializer(trip).data)

    def patch(self, request, pk):
        trip = self._get(pk)
        if trip is None:
            return Response({'detail': 'Trajet introuvable.'}, status=404)
        if str(trip.driver_id) != str(request.user.id):
            return Response({'detail': "Ce trajet n'est pas le vôtre."}, status=403)
        serializer = TripUpdateSerializer(trip, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        trip.refresh_from_db()
        return Response(TripSerializer(trip).data)


class TripCancelView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        trip = Trip.objects.filter(pk=pk).first()
        if trip is None:
            return Response({'detail': 'Trajet introuvable.'}, status=404)
        if str(trip.driver_id) != str(request.user.id):
            return Response({'detail': "Ce trajet n'est pas le vôtre."}, status=403)
        if trip.status != Trip.Status.PUBLISHED:
            return Response({'detail': 'Seul un trajet publié peut être annulé.'}, status=409)
        from . import booking_client
        try:
            booking_client.cancel_trip(trip.id)
        except booking_client.BookingServiceUnavailable:
            return Response({'detail': 'Service des réservations indisponible; le trajet reste actif.'}, status=503)
        trip.status = Trip.Status.CANCELLED
        trip.save(update_fields=['status', 'updated_at'])
        publish_event('trip.cancelled', 'trip-service', {
            'trip_id': str(trip.id), 'driver_id': str(trip.driver_id), 'status': trip.status,
        })
        return Response(TripSerializer(trip).data)


class TripLifecycleView(APIView):
    """Démarrage et fin explicites, pilotés uniquement par le conducteur du trajet."""
    permission_classes = [IsAuthenticated]

    def post(self, request, pk, action):
        trip = Trip.objects.filter(pk=pk).first()
        if trip is None:
            return Response({'detail': 'Trajet introuvable.'}, status=404)
        if str(trip.driver_id) != str(request.user.id):
            return Response({'detail': "Ce trajet n'est pas le vôtre."}, status=403)

        if action == 'start':
            if trip.status != Trip.Status.PUBLISHED:
                return Response({'detail': 'Seul un trajet publié peut démarrer.'}, status=409)
            vehicle = Vehicle.objects.filter(pk=trip.vehicle_id, owner_id=trip.driver_id).first()
            if vehicle is None:
                return Response({'detail': 'Le véhicule associé au trajet est introuvable.'}, status=409)
            if trip.publisher_account_type == 'COMPANY':
                assigned = CompanyDriver.objects.filter(
                    pk=trip.assigned_company_driver_id,
                    company_id=trip.driver_id,
                    status=CompanyDriver.Status.VERIFIED,
                ).exists()
                if not assigned:
                    return Response({'detail': 'Un conducteur de compagnie vérifié doit être affecté avant le départ.'}, status=409)
            trip.status = Trip.Status.IN_PROGRESS
        elif action == 'complete':
            if trip.status != Trip.Status.IN_PROGRESS:
                return Response({'detail': 'Seul un trajet en cours peut être terminé.'}, status=409)
            from . import booking_client
            try:
                booking_client.complete_trip(trip.id)
            except booking_client.BookingServiceUnavailable:
                return Response({'detail': 'Service des réservations indisponible.'}, status=503)
            trip.status = Trip.Status.COMPLETED
        else:
            return Response({'detail': 'Action inconnue.'}, status=404)

        trip.save(update_fields=['status', 'updated_at'])
        event_type = 'trip.started' if action == 'start' else 'trip.completed'
        publish_event(event_type, 'trip-service', {
            'trip_id': str(trip.id), 'driver_id': str(trip.driver_id), 'status': trip.status,
        })
        return Response(TripSerializer(trip).data)


class TripAssignCompanyDriverView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        trip = Trip.objects.filter(pk=pk).first()
        if trip is None:
            return Response({'detail': 'Trajet introuvable.'}, status=404)
        if str(trip.driver_id) != str(request.user.id) or trip.publisher_account_type != 'COMPANY':
            return Response({'detail': 'Seul le responsable de la compagnie peut affecter un conducteur.'}, status=403)
        if trip.status != Trip.Status.PUBLISHED:
            return Response({'detail': 'Le conducteur ne peut être changé que sur un trajet publié.'}, status=409)
        serializer = CompanyDriverAssignmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        driver = CompanyDriver.objects.filter(
            pk=serializer.validated_data['driver_id'], company_id=request.user.id,
            status=CompanyDriver.Status.VERIFIED,
        ).first()
        if driver is None:
            return Response({'driver_id': 'Conducteur vérifié de votre compagnie introuvable.'}, status=409)
        old_driver_id = trip.assigned_company_driver_id
        if str(old_driver_id) == str(driver.id):
            return Response(TripSerializer(trip).data)
        trip.assigned_company_driver_id = driver.id
        trip.save(update_fields=['assigned_company_driver_id', 'updated_at'])
        from . import booking_client
        try:
            booking_client.notify_driver_change(trip.id, driver.full_name)
        except booking_client.BookingServiceUnavailable:
            return Response({'detail': 'Affectation enregistrée, mais le service de notifications est indisponible.',
                             'assigned_company_driver_id': str(driver.id)}, status=202)
        return Response(TripSerializer(trip).data)


class TripGpsSharingView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        trip = Trip.objects.filter(pk=pk).first()
        if trip is None:
            return Response({'detail': 'Trajet introuvable.'}, status=404)
        if str(trip.driver_id) != str(request.user.id):
            return Response({'detail': "Seul le conducteur peut gérer le partage GPS."}, status=403)
        enabled = request.data.get('enabled')
        if not isinstance(enabled, bool):
            return Response({'enabled': 'Valeur booléenne attendue.'}, status=400)
        trip.gps_sharing_enabled = enabled
        trip.save(update_fields=['gps_sharing_enabled', 'updated_at'])
        if not enabled:
            TripLocation.objects.filter(trip=trip).delete()
        return Response({'gps_sharing_enabled': enabled})


class TripLocationView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        trip = Trip.objects.filter(pk=pk, status=Trip.Status.IN_PROGRESS,
                                   gps_sharing_enabled=True).first()
        if trip is None:
            return Response({'detail': 'Suivi GPS indisponible.'}, status=404)
        is_driver = str(trip.driver_id) == str(request.user.id)
        if not is_driver:
            from . import booking_client
            try:
                allowed = booking_client.can_view_tracking(trip.id, request.user.id)
            except booking_client.BookingServiceUnavailable:
                return Response({'detail': 'Service des réservations indisponible.'}, status=503)
            if not allowed:
                return Response({'detail': 'Accès au suivi refusé.'}, status=404)
        location = TripLocation.objects.filter(trip=trip).first()
        if location is None:
            return Response({'detail': 'Aucune position reçue.'}, status=404)
        response = Response({
            'trip_id': str(trip.id), 'latitude': location.latitude,
            'longitude': location.longitude, 'accuracy_m': location.accuracy_m,
            'updated_at': location.updated_at,
        })
        response['Cache-Control'] = 'private, no-store'
        return response

    def post(self, request, pk):
        trip = Trip.objects.filter(pk=pk).first()
        if trip is None:
            return Response({'detail': 'Trajet introuvable.'}, status=404)
        if str(trip.driver_id) != str(request.user.id):
            return Response({'detail': 'Seul le conducteur peut transmettre sa position.'}, status=403)
        if trip.status != Trip.Status.IN_PROGRESS or not trip.gps_sharing_enabled:
            return Response({'detail': 'Le trajet doit être en cours et le partage activé.'}, status=409)
        serializer = TripLocationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        location, _ = TripLocation.objects.update_or_create(
            trip=trip, defaults=serializer.validated_data,
        )
        return Response({'updated_at': location.updated_at}, status=200)


class PlaceSearchView(APIView):
    """Recherche explicite de lieux via Nominatim, avec cache et limitation de débit."""
    permission_classes = []

    def get(self, request):
        query = request.query_params.get('q', '').strip()
        if len(query) < 2 or len(query) > 200:
            return Response({'detail': 'Saisissez un lieu contenant entre 2 et 200 caractères.'}, status=400)

        # v4 conserve aussi le type et l'identifiant OSM pour écarter les POI
        # (stades, parkings...) des choix de ville/quartier.
        cache_key = 'osm-place-search:v4:' + hashlib.sha256(query.casefold().encode()).hexdigest()
        cached_results = cache.get(cache_key)
        if cached_results is not None:
            return Response({'results': cached_results, 'source': 'Nominatim / OpenStreetMap', 'cached': True})

        global _last_nominatim_request
        with _nominatim_lock:
            now = time.monotonic()
            wait_seconds = 1.0 - (now - _last_nominatim_request)
            if wait_seconds > 0:
                return Response(
                    {'detail': 'Patientez une seconde avant une nouvelle recherche de lieu.'},
                    status=429,
                    headers={'Retry-After': str(max(1, int(wait_seconds + 0.99)))},
                )
            _last_nominatim_request = now

        try:
            response = requests.get(
                settings.OSM_NOMINATIM_URL,
                params={
                    'q': query, 'format': 'jsonv2', 'limit': 20,
                    'countrycodes': 'cm', 'addressdetails': 1,
                },
                headers={'User-Agent': settings.OSM_NOMINATIM_USER_AGENT},
                timeout=8,
            )
        except requests.RequestException:
            return Response({'detail': 'Le service de recherche OpenStreetMap est indisponible.'}, status=503)
        if response.status_code == 403:
            return Response({
                'detail': 'Nominatim a refusé la requête (403). Vérifiez OSM_NOMINATIM_USER_AGENT : il doit identifier CarPool.',
                'provider_status': 403,
            }, status=503)
        if response.status_code != 200:
            return Response({
                'detail': 'Le service de recherche OpenStreetMap est indisponible.',
                'provider_status': response.status_code,
            }, status=503)
        try:
            places = response.json()
        except ValueError:
            return Response({'detail': 'La réponse de recherche OpenStreetMap est invalide.'}, status=503)

        results = [
            {
                'lat': place['lat'],
                'lon': place['lon'],
                'name': place.get('name') or place['display_name'].split(',')[0].strip(),
                'display_name': place['display_name'],
                'osm_type': place.get('osm_type', ''),
                'osm_id': place.get('osm_id'),
                'class': place.get('class', ''),
                'type': place.get('type', ''),
                'address': place.get('address', {}),
            }
            for place in places
            if place.get('lat') and place.get('lon') and place.get('display_name')
        ]
        cache.set(cache_key, results, 60 * 60 * 24)
        return Response({'results': results, 'source': 'Nominatim / OpenStreetMap', 'cached': False})


class PlaceReverseView(APIView):
    """Déduit une ville d'une coordonnée GPS sans enregistrer la position précise."""
    permission_classes = []

    def get(self, request):
        try:
            latitude = float(request.query_params['lat'])
            longitude = float(request.query_params['lon'])
        except (KeyError, TypeError, ValueError):
            return Response({'detail': 'Latitude et longitude sont nécessaires.'}, status=400)
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            return Response({'detail': 'Coordonnées GPS hors limites.'}, status=400)

        cache_key = f'osm-reverse:{latitude:.4f}:{longitude:.4f}'
        cached = cache.get(cache_key)
        if cached is not None:
            return Response({**cached, 'cached': True})

        global _last_nominatim_request
        with _nominatim_lock:
            now = time.monotonic()
            wait_seconds = 1.0 - (now - _last_nominatim_request)
            if wait_seconds > 0:
                return Response(
                    {'detail': 'Patientez une seconde avant une nouvelle recherche de lieu.'},
                    status=429,
                    headers={'Retry-After': str(max(1, int(wait_seconds + 0.99)))},
                )
            _last_nominatim_request = now

        try:
            response = requests.get(
                settings.OSM_NOMINATIM_REVERSE_URL,
                params={'lat': latitude, 'lon': longitude, 'format': 'jsonv2', 'addressdetails': 1, 'zoom': 10},
                headers={'User-Agent': settings.OSM_NOMINATIM_USER_AGENT},
                timeout=8,
            )
        except requests.RequestException:
            return Response({'detail': 'Le service OpenStreetMap est indisponible.'}, status=503)
        if response.status_code != 200:
            return Response({'detail': 'Impossible de retrouver votre ville avec OpenStreetMap.'}, status=503)
        try:
            address = response.json().get('address', {})
        except (AttributeError, ValueError):
            return Response({'detail': 'Réponse OpenStreetMap invalide.'}, status=503)
        city = next((address.get(key) for key in ('city', 'town', 'village', 'municipality', 'suburb', 'county')
                     if address.get(key)), '')
        if not city:
            return Response({'detail': 'Aucune ville trouvée à proximité de votre position.'}, status=404)
        result = {'city': city, 'source': 'Nominatim / OpenStreetMap'}
        cache.set(cache_key, result, 60 * 60 * 24)
        return Response({**result, 'cached': False})


class DirectionsView(APIView):
    """Proxy serveur vers OSRM, qui calcule les itinéraires sur le réseau routier OSM."""
    permission_classes = []

    def post(self, request):
        serializer = RouteRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        cache_key = 'osm-route:' + hashlib.sha256(
            '|'.join(str(data[key]) for key in (
                'origin_longitude', 'origin_latitude', 'destination_longitude', 'destination_latitude',
            )).encode()
        ).hexdigest()
        cached_route_response = cache.get(cache_key)
        if cached_route_response is not None:
            return Response(cached_route_response)

        global _last_osrm_request
        with _osrm_lock:
            now = time.monotonic()
            wait_seconds = 1.0 - (now - _last_osrm_request)
            if wait_seconds > 0:
                return Response(
                    {'detail': 'Patientez une seconde avant un nouveau calcul d’itinéraire.'},
                    status=429,
                    headers={'Retry-After': str(max(1, int(wait_seconds + 0.99)))},
                )
            _last_osrm_request = now

        coords = '{},{};{},{}'.format(
            data['origin_longitude'], data['origin_latitude'],
            data['destination_longitude'], data['destination_latitude'],
        )
        try:
            response = requests.get(
                f'{settings.OSRM_ROUTING_URL.rstrip("/")}/route/v1/driving/{coords}',
                params={
                    'alternatives': 'true', 'overview': 'full', 'geometries': 'geojson',
                    'steps': 'true',
                }, timeout=10,
            )
        except requests.RequestException:
            return Response({'detail': 'Le service d’itinéraire OpenStreetMap est indisponible.'}, status=503)
        if response.status_code != 200:
            return Response({'detail': 'OSRM n’a pas pu calculer cet itinéraire.',
                             'provider_status': response.status_code}, status=503)
        try:
            payload = response.json()
        except ValueError:
            return Response({'detail': 'Réponse cartographique invalide.'}, status=503)
        routes = payload.get('routes', [])
        result = {
            'source': 'OSRM / OpenStreetMap',
            'generated_at': timezone.now(),
            'traffic_available': False,
            'traffic_status': 'not_provided',
            'routes': routes,
        }
        cache.set(cache_key, result, 60 * 5)
        return Response(result)


class RoadReportListCreateView(APIView):
    def get_permissions(self):
        return [IsAuthenticated()] if self.request.method == 'POST' else []

    def get(self, request):
        reports = RoadReport.objects.filter(
            status=RoadReport.Status.PUBLISHED, expires_at__gt=timezone.now(),
        )
        return Response(RoadReportSerializer(reports, many=True).data)

    def post(self, request):
        serializer = RoadReportCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        report = serializer.save(
            reporter_id=request.user.id,
            expires_at=timezone.now() + timedelta(hours=6),
        )
        return Response(RoadReportSerializer(report).data, status=201)


class InternalCompanyDriverCardView(APIView):
    authentication_classes = []
    permission_classes = [HasInternalKey]

    def get(self, request, trip_id):
        trip = Trip.objects.filter(pk=trip_id, publisher_account_type='COMPANY').first()
        if trip is None or not trip.assigned_company_driver_id:
            return Response({'detail': 'Conducteur affecté introuvable.'}, status=404)
        driver = CompanyDriver.objects.filter(
            pk=trip.assigned_company_driver_id, company_id=trip.driver_id,
            status=CompanyDriver.Status.VERIFIED,
        ).first()
        if driver is None:
            return Response({'detail': 'Conducteur vérifié introuvable.'}, status=404)
        if request.query_params.get('photo') == '1':
            response = HttpResponse(bytes(driver.photo), content_type=driver.photo_content_type)
            response['Cache-Control'] = 'private, no-store'
            return response
        vehicle = Vehicle.objects.filter(pk=trip.vehicle_id).first()
        return Response({
            'id': str(driver.id),
            'display_name': driver.full_name,
            'license_number': driver.license_number,
            'has_photo': bool(driver.photo),
            'vehicle_registration': vehicle.registration if vehicle else None,
            'vehicle_make': vehicle.make if vehicle else None,
            'vehicle_model': vehicle.model_name if vehicle else None,
        })


class InternalExpressPickupCheckView(APIView):
    authentication_classes = []
    permission_classes = [HasInternalKey]

    def post(self, request, trip_id):
        serializer = ExpressPickupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        trip = Trip.objects.filter(
            pk=trip_id, express_enabled=True, status=Trip.Status.IN_PROGRESS,
            gps_sharing_enabled=True,
        ).first()
        if trip is None:
            return Response({'detail': 'Réservation express indisponible.'}, status=409)
        location = TripLocation.objects.filter(trip=trip).first()
        if location is None or location.updated_at < timezone.now() - timedelta(minutes=3):
            return Response({'detail': 'Position du véhicule indisponible.'}, status=409)
        point = serializer.validated_data
        lat1, lon1 = radians(float(location.latitude)), radians(float(location.longitude))
        lat2, lon2 = radians(float(point['latitude'])), radians(float(point['longitude']))
        delta_lat, delta_lon = lat2 - lat1, lon2 - lon1
        haversine = sin(delta_lat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(delta_lon / 2) ** 2
        distance_m = 6_371_000 * 2 * asin(sqrt(haversine))
        if distance_m > settings.EXPRESS_PICKUP_RADIUS_METERS:
            return Response({'detail': 'Point de prise en charge hors rayon.'}, status=409)
        return Response({'compatible': True, 'distance_m': round(distance_m)})
    
# --- Appels internes (Booking Service) : non exposés par la Gateway -------------

class SeatsReserveView(APIView):
    """Retire n places, de façon atomique : un seul UPDATE conditionnel.

    La condition seats_available >= n est évaluée par PostgreSQL dans l'UPDATE lui-même :
    deux réservations simultanées ne peuvent donc jamais dépasser les places libres.
    """

    authentication_classes = []
    permission_classes = [HasInternalKey]

    def post(self, request, pk):
        s = SeatsSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        n = s.validated_data['seats']
        qs = Trip.objects.filter(pk=pk, seats_available__gte=n)
        if s.validated_data['express']:
            qs = qs.filter(status=Trip.Status.IN_PROGRESS, express_enabled=True, gps_sharing_enabled=True)
        else:
            qs = qs.filter(status=Trip.Status.PUBLISHED, departure_at__gt=timezone.now())
        updated = qs.update(seats_available=F('seats_available') - n)
        trip = Trip.objects.filter(pk=pk).first()
        if trip is None:
            return Response({'detail': 'Trajet introuvable.'}, status=404)
        if not updated:
            return Response({'detail': 'Places insuffisantes ou trajet indisponible.',
                             'seats_available': trip.seats_available}, status=409)
        return Response({'seats_available': trip.seats_available,
                         'price_per_seat': trip.price_per_seat,
                         'driver_id': str(trip.driver_id)})


class SeatsReleaseView(APIView):
    """Rend n places (annulation d'une réservation), sans jamais dépasser seats_total."""

    authentication_classes = []
    permission_classes = [HasInternalKey]

    def post(self, request, pk):
        s = SeatsSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        n = s.validated_data['seats']
        updated = Trip.objects.filter(pk=pk).update(
            seats_available=Least(F('seats_available') + n, F('seats_total')))
        if not updated:
            return Response({'detail': 'Trajet introuvable.'}, status=404)
        return Response({'seats_available': Trip.objects.get(pk=pk).seats_available})
