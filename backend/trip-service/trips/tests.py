import uuid
from datetime import timedelta
from unittest.mock import Mock, patch

from django.utils import timezone
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from .models import Locality, LocalityNeighbor, Trip, TripLocation
from django.test import override_settings


def token_for(user_id, account_type='INDIVIDUAL'):
    """Fabrique un jeton valide, comme le ferait l'Auth Service."""
    t = AccessToken()
    t['user_id'] = str(user_id)
    t['account_type'] = account_type
    return f'Bearer {t}'

INTERNAL = {'HTTP_X_INTERNAL_KEY': 'cle-interne-de-test'}

@override_settings(INTERNAL_API_KEY='cle-interne-de-test')
class TripTests(APITestCase):
    def setUp(self):
        # Exécuté avant CHAQUE test : base vide, on recrée le décor.
        self.yde = Locality.objects.create(name='Yaoundé')
        self.mfou = Locality.objects.create(name='Mfou')
        self.dla = Locality.objects.create(name='Douala')
        self.bda = Locality.objects.create(name='Bafoussam')
        # Voisinage enregistré "à l'envers" pour vérifier qu'il marche dans les deux sens
        LocalityNeighbor.objects.create(locality=self.mfou, neighbor=self.yde)
        self.driver = uuid.uuid4()
        self.other = uuid.uuid4()

    def as_user(self, uid):
        self.client.credentials(HTTP_AUTHORIZATION=token_for(uid))

    def payload(self, **kw):
        data = {
            'origin': self.yde.id, 'destination': self.dla.id,
            'departure_at': (timezone.now() + timedelta(days=1)).isoformat(),
            'price_per_seat': 5000, 'seats_total': 4,
        }
        data.update(kw)
        return data

    def make_trip(self, **kw):
        defaults = dict(
            driver_id=self.driver, origin=self.yde, destination=self.dla,
            departure_at=timezone.now() + timedelta(days=1),
            price_per_seat=5000, seats_total=4, seats_available=4,
        )
        defaults.update(kw)
        return Trip.objects.create(**defaults)

    # --- publication ---
    def test_publish_requires_login(self):
        r = self.client.post('/api/v1/trips/', self.payload(), format='json')
        self.assertEqual(r.status_code, 401)

    def test_publish_ok_sets_driver_and_seats(self):
        self.as_user(self.driver)
        r = self.client.post('/api/v1/trips/', self.payload(), format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['driver_id'], str(self.driver))
        self.assertEqual(r.data['seats_available'], 4)
        self.assertEqual(r.data['status'], 'PUBLISHED')

    def test_publish_same_origin_destination_rejected(self):
        self.as_user(self.driver)
        r = self.client.post('/api/v1/trips/', self.payload(destination=self.yde.id), format='json')
        self.assertEqual(r.status_code, 400)

    def test_publish_past_date_rejected(self):
        self.as_user(self.driver)
        past = (timezone.now() - timedelta(hours=1)).isoformat()
        r = self.client.post('/api/v1/trips/', self.payload(departure_at=past), format='json')
        self.assertEqual(r.status_code, 400)

    def test_publish_zero_seats_rejected(self):
        self.as_user(self.driver)
        r = self.client.post('/api/v1/trips/', self.payload(seats_total=0), format='json')
        self.assertEqual(r.status_code, 400)

    def test_client_cannot_choose_driver(self):
        self.as_user(self.driver)
        r = self.client.post('/api/v1/trips/', self.payload(driver_id=str(self.other)), format='json')
        self.assertEqual(r.data['driver_id'], str(self.driver))

    # --- recherche ---
    def test_search_is_public_and_filters(self):
        self.make_trip()
        self.make_trip(origin=self.bda, destination=self.dla)
        r = self.client.get(f'/api/v1/trips/?origin={self.bda.id}')
        self.assertEqual(len(r.data), 1)

    def test_search_includes_neighbor_communes(self):
        self.make_trip()  # départ Yaoundé
        r = self.client.get(f'/api/v1/trips/?origin={self.mfou.id}')
        self.assertEqual(len(r.data), 1)
        r = self.client.get(f'/api/v1/trips/?origin={self.mfou.id}&include_neighbors=false')
        self.assertEqual(len(r.data), 0)

    def test_search_hides_full_cancelled_and_past(self):
        self.make_trip(seats_available=0)
        self.make_trip(status=Trip.Status.CANCELLED)
        self.make_trip(departure_at=timezone.now() - timedelta(hours=2))
        ok = self.make_trip()
        r = self.client.get('/api/v1/trips/')
        self.assertEqual([t['id'] for t in r.data], [str(ok.id)])

    def test_search_min_seats(self):
        self.make_trip(seats_available=1)
        self.assertEqual(len(self.client.get('/api/v1/trips/?min_seats=2').data), 0)

    def test_search_unknown_locality(self):
        r = self.client.get('/api/v1/trips/?origin=99999')
        self.assertEqual(r.status_code, 400)

    # --- modification / annulation ---
    def test_only_owner_can_patch(self):
        trip = self.make_trip()
        self.as_user(self.other)
        r = self.client.patch(f'/api/v1/trips/{trip.id}/', {'price_per_seat': 1}, format='json')
        self.assertEqual(r.status_code, 403)

    def test_patch_seats_keeps_booked(self):
        trip = self.make_trip(seats_available=1)  # 3 places déjà réservées
        self.as_user(self.driver)
        r = self.client.patch(f'/api/v1/trips/{trip.id}/', {'seats_total': 2}, format='json')
        self.assertEqual(r.status_code, 400)  # moins que les 3 réservées
        r = self.client.patch(f'/api/v1/trips/{trip.id}/', {'seats_total': 6}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['seats_available'], 3)  # 6 - 3 réservées

    def test_cancel_by_owner_only(self):
        trip = self.make_trip()
        self.as_user(self.other)
        self.assertEqual(self.client.post(f'/api/v1/trips/{trip.id}/cancel/').status_code, 403)
        self.as_user(self.driver)
        r = self.client.post(f'/api/v1/trips/{trip.id}/cancel/')
        self.assertEqual(r.data['status'], 'CANCELLED')
        self.assertEqual(self.client.post(f'/api/v1/trips/{trip.id}/cancel/').status_code, 409)

    def test_mine(self):
        self.make_trip()
        self.make_trip(driver_id=self.other)
        self.as_user(self.driver)
        self.assertEqual(len(self.client.get('/api/v1/trips/mine/').data), 1)

    # --- suivi GPS en direct ---
    def test_driver_can_enable_sharing_and_publish_live_location(self):
        trip = self.make_trip(
            departure_at=timezone.now() - timedelta(minutes=2),
            status=Trip.Status.IN_PROGRESS,
        )
        self.as_user(self.driver)
        sharing = self.client.post(
            f'/api/v1/trips/{trip.id}/gps/sharing/', {'enabled': True}, format='json',
        )
        self.assertEqual(sharing.status_code, 200, sharing.data)
        location = self.client.post(
            f'/api/v1/trips/{trip.id}/gps/location/',
            {'latitude': 3.848, 'longitude': 11.502, 'accuracy_m': 12}, format='json',
        )
        self.assertEqual(location.status_code, 200, location.data)
        self.assertTrue(TripLocation.objects.filter(trip=trip).exists())
        received = self.client.get(f'/api/v1/trips/{trip.id}/gps/location/')
        self.assertEqual(received.status_code, 200, received.data)
        self.assertEqual(str(received.data['latitude']), '3.848000')

    def test_live_location_is_available_only_to_confirmed_passengers(self):
        trip = self.make_trip(
            departure_at=timezone.now() - timedelta(minutes=2),
            status=Trip.Status.IN_PROGRESS, gps_sharing_enabled=True,
        )
        TripLocation.objects.create(trip=trip, latitude='3.848', longitude='11.502', accuracy_m=12)
        self.as_user(self.other)
        with patch('trips.booking_client.can_view_tracking', return_value=True):
            allowed = self.client.get(f'/api/v1/trips/{trip.id}/gps/location/')
        self.assertEqual(allowed.status_code, 200, allowed.data)
        with patch('trips.booking_client.can_view_tracking', return_value=False):
            denied = self.client.get(f'/api/v1/trips/{trip.id}/gps/location/')
        self.assertEqual(denied.status_code, 404)

    def test_reverse_geocode_returns_city_for_profile_gps(self):
        response = Mock(status_code=200)
        response.json.return_value = {'address': {'city': 'Yaoundé'}}
        with patch('trips.views.requests.get', return_value=response) as lookup:
            result = self.client.get('/api/v1/reverse-geocode/?lat=3.848&lon=11.502')
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(result.data['city'], 'Yaoundé')
        self.assertEqual(lookup.call_args.kwargs['params']['format'], 'jsonv2')

    def test_reverse_geocode_validates_coordinates(self):
        result = self.client.get('/api/v1/reverse-geocode/?lat=120&lon=11')
        self.assertEqual(result.status_code, 400)
        
        # --- places (appels internes) ---
    def test_internal_requires_key(self):
        trip = self.make_trip()
        r = self.client.post(f'/internal/trips/{trip.id}/reserve/', {'seats': 1}, format='json')
        self.assertEqual(r.status_code, 403)

    def test_reserve_then_release(self):
        trip = self.make_trip()
        r = self.client.post(f'/internal/trips/{trip.id}/reserve/', {'seats': 3}, format='json', **INTERNAL)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['seats_available'], 1)
        r = self.client.post(f'/internal/trips/{trip.id}/reserve/', {'seats': 2}, format='json', **INTERNAL)
        self.assertEqual(r.status_code, 409)  # plus assez de places
                # on rend plus de places qu'il n'en manque (1 libre + 10 = 11) : plafonné à seats_total
        r = self.client.post(f'/internal/trips/{trip.id}/release/', {'seats': 10}, format='json', **INTERNAL)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['seats_available'], 4)

    def test_reserve_cancelled_trip_refused(self):
        trip = self.make_trip(status=Trip.Status.CANCELLED)
        r = self.client.post(f'/internal/trips/{trip.id}/reserve/', {'seats': 1}, format='json', **INTERNAL)
        self.assertEqual(r.status_code, 409)

    def test_reserve_unknown_trip(self):
        r = self.client.post(f'/internal/trips/{uuid.uuid4()}/reserve/', {'seats': 1}, format='json', **INTERNAL)
        self.assertEqual(r.status_code, 404)
        
    def test_seats_value_out_of_range_rejected(self):
        trip = self.make_trip()
        r = self.client.post(f'/internal/trips/{trip.id}/reserve/', {'seats': 99}, format='json', **INTERNAL)
        self.assertEqual(r.status_code, 400)
