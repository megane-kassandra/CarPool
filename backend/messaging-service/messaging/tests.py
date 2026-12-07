import uuid
from unittest.mock import patch

from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from .booking_client import BookingServiceUnavailable, ReservationNotFound
from .models import Conversation, Message


def token_for(user_id):
    t = AccessToken()
    t['user_id'] = str(user_id)
    t['account_type'] = 'INDIVIDUAL'
    return f'Bearer {t}'


class MessagingTests(APITestCase):
    def setUp(self):
        self.passenger = uuid.uuid4()
        self.driver = uuid.uuid4()
        self.stranger = uuid.uuid4()
        self.reservation_id = uuid.uuid4()
        self.trip_id = uuid.uuid4()

        # Faux Booking Service : valable pour chaque test.
        p = patch('messaging.booking_client.get_reservation')
        self.get_reservation = p.start()
        self.addCleanup(p.stop)
        self.get_reservation.return_value = {
            'id': str(self.reservation_id), 'trip_id': str(self.trip_id),
            'passenger_id': str(self.passenger), 'driver_id': str(self.driver),
            'status': 'CONFIRMED',
        }
        self.as_user(self.passenger)

    def as_user(self, uid):
        self.client.credentials(HTTP_AUTHORIZATION=token_for(uid))

    def open(self):
        return self.client.post('/api/v1/conversations/',
                                {'reservation_id': str(self.reservation_id)}, format='json')

    def make_conversation(self):
        return Conversation.objects.create(
            reservation_id=self.reservation_id, trip_id=self.trip_id,
            passenger_id=self.passenger, driver_id=self.driver)

    # --- ouvrir une conversation ---
    def test_requires_login(self):
        self.client.credentials()
        self.assertEqual(self.open().status_code, 401)

    def test_passenger_opens_conversation(self):
        r = self.open()
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['passenger_id'], str(self.passenger))
        self.assertEqual(r.data['driver_id'], str(self.driver))

    def test_driver_opens_conversation(self):
        self.as_user(self.driver)
        self.assertEqual(self.open().status_code, 201)

    def test_stranger_cannot_open(self):
        self.as_user(self.stranger)
        self.assertEqual(self.open().status_code, 404)
        self.assertEqual(Conversation.objects.count(), 0)

    def test_cancelled_reservation_refused(self):
        self.get_reservation.return_value['status'] = 'CANCELLED'
        self.assertEqual(self.open().status_code, 409)

    def test_unknown_reservation(self):
        self.get_reservation.side_effect = ReservationNotFound()
        self.assertEqual(self.open().status_code, 404)

    def test_booking_service_down(self):
        self.get_reservation.side_effect = BookingServiceUnavailable()
        self.assertEqual(self.open().status_code, 503)

    def test_opening_twice_returns_same_conversation(self):
        first = self.open()
        self.as_user(self.driver)
        second = self.open()
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.data['id'], second.data['id'])
        self.assertEqual(Conversation.objects.count(), 1)
        self.get_reservation.assert_called_once()  # le 2e appel ne dérange pas le Booking Service

    def test_stranger_cannot_open_existing_conversation(self):
        self.make_conversation()
        self.as_user(self.stranger)
        self.assertEqual(self.open().status_code, 404)

    # --- messages ---
    def test_send_and_read_messages_in_order(self):
        conv = self.make_conversation()
        url = f'/api/v1/conversations/{conv.id}/messages/'
        self.assertEqual(self.client.post(url, {'body': 'Bonjour, je suis devant.'}, format='json').status_code, 201)
        self.as_user(self.driver)
        self.assertEqual(self.client.post(url, {'body': "J'arrive."}, format='json').status_code, 201)
        r = self.client.get(url)
        self.assertEqual([m['body'] for m in r.data], ['Bonjour, je suis devant.', "J'arrive."])

    def test_sender_comes_from_token_not_body(self):
        conv = self.make_conversation()
        r = self.client.post(f'/api/v1/conversations/{conv.id}/messages/',
                             {'body': 'salut', 'sender_id': str(self.driver)}, format='json')
        self.assertEqual(r.data['sender_id'], str(self.passenger))

    def test_stranger_cannot_read_or_write(self):
        conv = self.make_conversation()
        Message.objects.create(conversation=conv, sender_id=self.passenger, body='privé')
        self.as_user(self.stranger)
        url = f'/api/v1/conversations/{conv.id}/messages/'
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, {'body': 'intrus'}, format='json').status_code, 404)
        self.assertEqual(Message.objects.count(), 1)

    def test_empty_and_too_long_messages_rejected(self):
        conv = self.make_conversation()
        url = f'/api/v1/conversations/{conv.id}/messages/'
        self.assertEqual(self.client.post(url, {'body': '   '}, format='json').status_code, 400)
        self.assertEqual(self.client.post(url, {'body': 'x' * 2001}, format='json').status_code, 400)

    def test_list_only_my_conversations(self):
        self.make_conversation()
        Conversation.objects.create(reservation_id=uuid.uuid4(), trip_id=uuid.uuid4(),
                                    passenger_id=uuid.uuid4(), driver_id=uuid.uuid4())
        r = self.client.get('/api/v1/conversations/')
        self.assertEqual(len(r.data), 1)