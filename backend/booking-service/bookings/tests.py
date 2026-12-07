import uuid
from unittest.mock import patch

from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from .models import Reservation
from .trip_client import NotEnoughSeats, TripNotFound, TripServiceUnavailable

from datetime import timedelta

from django.core.management import call_command
from django.utils import timezone

from django.test import override_settings

def token_for(user_id):
    t = AccessToken()
    t['user_id'] = str(user_id)
    t['account_type'] = 'INDIVIDUAL'
    return f'Bearer {t}'


class ReservationCreateTests(APITestCase):
    def setUp(self):
        self.passenger = uuid.uuid4()
        self.driver = uuid.uuid4()
        self.trip_id = uuid.uuid4()

        # On remplace les 3 appels au Trip Service par des faux, valables pour chaque test.
        for name in ('get_trip', 'reserve_seats', 'release_seats'):
            p = patch(f'bookings.trip_client.{name}')
            setattr(self, name, p.start())
            self.addCleanup(p.stop)

        self.get_trip.return_value = {
            'id': str(self.trip_id), 'driver_id': str(self.driver), 'status': 'PUBLISHED'}
        self.reserve_seats.return_value = {
            'seats_available': 2, 'price_per_seat': 5000, 'driver_id': str(self.driver)}

        self.client.credentials(HTTP_AUTHORIZATION=token_for(self.passenger))

    def book(self, seats=2):
        return self.client.post('/api/v1/reservations/',
                                {'trip_id': str(self.trip_id), 'seats': seats}, format='json')

    def test_requires_login(self):
        self.client.credentials()
        self.assertEqual(self.book().status_code, 401)

    def test_book_success(self):
        r = self.book(2)
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['status'], 'PENDING_PAYMENT')
        self.assertEqual(r.data['total_amount'], 10000)
        self.assertEqual(r.data['passenger_id'], str(self.passenger))
        self.reserve_seats.assert_called_once_with(self.trip_id, 2)

    def test_cannot_book_own_trip(self):
        self.get_trip.return_value['driver_id'] = str(self.passenger)
        self.assertEqual(self.book().status_code, 403)
        self.reserve_seats.assert_not_called()

    def test_not_enough_seats(self):
        self.reserve_seats.side_effect = NotEnoughSeats()
        self.assertEqual(self.book().status_code, 409)
        self.assertEqual(Reservation.objects.count(), 0)

    def test_trip_not_found(self):
        self.get_trip.side_effect = TripNotFound()
        self.assertEqual(self.book().status_code, 404)

    def test_trip_cancelled(self):
        self.get_trip.return_value['status'] = 'CANCELLED'
        self.assertEqual(self.book().status_code, 409)
        self.reserve_seats.assert_not_called()

    def test_trip_service_down(self):
        self.get_trip.side_effect = TripServiceUnavailable()
        self.assertEqual(self.book().status_code, 503)

    def test_no_double_booking(self):
        self.assertEqual(self.book(1).status_code, 201)
        self.reserve_seats.reset_mock()
        self.assertEqual(self.book(1).status_code, 409)
        self.reserve_seats.assert_not_called()  # on n'a pas touché aux places

    def test_seats_given_back_if_saving_fails(self):
        with patch('bookings.views.Reservation.objects.create', side_effect=RuntimeError('boom')):
            with self.assertRaises(RuntimeError):
                self.book(2)
        self.release_seats.assert_called_once_with(self.trip_id, 2)

    def test_list_only_my_reservations(self):
        self.book(1)
        Reservation.objects.create(trip_id=uuid.uuid4(), passenger_id=uuid.uuid4(),
                                   driver_id=self.driver, seats=1, price_per_seat=1000)
        r = self.client.get('/api/v1/reservations/')
        self.assertEqual(len(r.data), 1)
        
class ReservationLifecycleTests(APITestCase):
    def setUp(self):
        self.passenger = uuid.uuid4()
        self.driver = uuid.uuid4()
        self.stranger = uuid.uuid4()
        self.trip_id = uuid.uuid4()
        p = patch('bookings.trip_client.release_seats')
        self.release_seats = p.start()
        self.addCleanup(p.stop)
        self.as_user(self.passenger)

    def as_user(self, uid):
        self.client.credentials(HTTP_AUTHORIZATION=token_for(uid))

    def make(self, **kw):
        defaults = dict(
            trip_id=self.trip_id, passenger_id=self.passenger, driver_id=self.driver,
            seats=2, price_per_seat=5000,
            expires_at=timezone.now() + timedelta(minutes=15),
        )
        defaults.update(kw)
        return Reservation.objects.create(**defaults)

    # --- paiement simulé ---
    def test_pay_confirms(self):
        r = self.make()
        resp = self.client.post(f'/api/v1/reservations/{r.id}/pay/')
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(resp.data['status'], 'CONFIRMED')

    def test_pay_other_users_reservation_is_404(self):
        r = self.make()
        self.as_user(self.stranger)
        self.assertEqual(self.client.post(f'/api/v1/reservations/{r.id}/pay/').status_code, 404)
        r.refresh_from_db()
        self.assertEqual(r.status, 'PENDING_PAYMENT')

    def test_pay_twice_refused(self):
        r = self.make()
        self.client.post(f'/api/v1/reservations/{r.id}/pay/')
        self.assertEqual(self.client.post(f'/api/v1/reservations/{r.id}/pay/').status_code, 409)

    def test_pay_after_deadline_expires_and_releases_seats(self):
        r = self.make(expires_at=timezone.now() - timedelta(minutes=1))
        resp = self.client.post(f'/api/v1/reservations/{r.id}/pay/')
        self.assertEqual(resp.status_code, 409)
        r.refresh_from_db()
        self.assertEqual(r.status, 'EXPIRED')
        self.release_seats.assert_called_once_with(self.trip_id, 2)

    # --- annulation ---
    def test_cancel_releases_seats(self):
        r = self.make()
        resp = self.client.post(f'/api/v1/reservations/{r.id}/cancel/')
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(resp.data['status'], 'CANCELLED')
        self.release_seats.assert_called_once_with(self.trip_id, 2)

    def test_cancel_confirmed_reservation(self):
        r = self.make(status=Reservation.Status.CONFIRMED)
        self.assertEqual(self.client.post(f'/api/v1/reservations/{r.id}/cancel/').status_code, 200)

    def test_cancel_other_users_reservation_is_404(self):
        r = self.make()
        self.as_user(self.stranger)
        self.assertEqual(self.client.post(f'/api/v1/reservations/{r.id}/cancel/').status_code, 404)
        self.release_seats.assert_not_called()

    def test_cancel_twice_releases_only_once(self):
        r = self.make()
        self.client.post(f'/api/v1/reservations/{r.id}/cancel/')
        self.assertEqual(self.client.post(f'/api/v1/reservations/{r.id}/cancel/').status_code, 409)
        self.release_seats.assert_called_once()

    def test_cancel_keeps_status_if_trip_service_down(self):
        self.release_seats.side_effect = TripServiceUnavailable()
        r = self.make()
        resp = self.client.post(f'/api/v1/reservations/{r.id}/cancel/')
        self.assertEqual(resp.status_code, 503)
        r.refresh_from_db()
        self.assertEqual(r.status, 'PENDING_PAYMENT')  # pas annulée : on pourra réessayer

    # --- consultation ---
    def test_driver_can_see_reservation(self):
        r = self.make()
        self.as_user(self.driver)
        self.assertEqual(self.client.get(f'/api/v1/reservations/{r.id}/').status_code, 200)

    def test_stranger_cannot_see_reservation(self):
        r = self.make()
        self.as_user(self.stranger)
        self.assertEqual(self.client.get(f'/api/v1/reservations/{r.id}/').status_code, 404)

    def test_driver_received_list(self):
        self.make()
        self.make(driver_id=uuid.uuid4(), trip_id=uuid.uuid4())  # autre trajet, autre conducteur
        self.as_user(self.driver)
        self.assertEqual(len(self.client.get('/api/v1/reservations/received/').data), 1)

    # --- expiration automatique ---
    def test_expire_command(self):
        late = self.make(expires_at=timezone.now() - timedelta(minutes=5))
        ok = self.make(trip_id=uuid.uuid4())
        paid = self.make(trip_id=uuid.uuid4(), status=Reservation.Status.CONFIRMED,
                         expires_at=timezone.now() - timedelta(minutes=5))
        call_command('expire_reservations')
        late.refresh_from_db(); ok.refresh_from_db(); paid.refresh_from_db()
        self.assertEqual(late.status, 'EXPIRED')
        self.assertEqual(ok.status, 'PENDING_PAYMENT')  # délai pas dépassé
        self.assertEqual(paid.status, 'CONFIRMED')       # déjà payée : jamais expirée
        self.release_seats.assert_called_once_with(self.trip_id, 2)
        
        
@override_settings(INTERNAL_API_KEY='cle-interne-de-test')
class InternalReservationTests(APITestCase):
    def setUp(self):
        self.res = Reservation.objects.create(
            trip_id=uuid.uuid4(), passenger_id=uuid.uuid4(), driver_id=uuid.uuid4(),
            seats=1, price_per_seat=5000)

    def test_requires_internal_key(self):
        r = self.client.get(f'/internal/reservations/{self.res.id}/')
        self.assertEqual(r.status_code, 403)

    def test_user_token_is_not_enough(self):
        self.client.credentials(HTTP_AUTHORIZATION=token_for(self.res.passenger_id))
        r = self.client.get(f'/internal/reservations/{self.res.id}/')
        self.assertEqual(r.status_code, 403)

    def test_returns_participants(self):
        r = self.client.get(f'/internal/reservations/{self.res.id}/',
                            HTTP_X_INTERNAL_KEY='cle-interne-de-test')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['passenger_id'], str(self.res.passenger_id))
        self.assertEqual(r.data['driver_id'], str(self.res.driver_id))

    def test_unknown_reservation(self):
        r = self.client.get(f'/internal/reservations/{uuid.uuid4()}/',
                            HTTP_X_INTERNAL_KEY='cle-interne-de-test')
        self.assertEqual(r.status_code, 404)