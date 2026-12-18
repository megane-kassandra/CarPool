import logging
import hmac
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from shared.event_bus import publish_event

from . import trip_client
from . import user_client
from .models import IncidentReport, Notification, Reservation, SOSAlert, TripReview
from .notifications import notify
from .serializers import (IncidentReportCreateSerializer, IncidentReportSerializer,
                          NotificationSerializer, SOSAlertSerializer, SOSCreateSerializer,
                          TripReviewCreateSerializer, TripReviewSerializer,
                          ReservationCreateSerializer, ReservationSerializer)
from .services import close_reservation
from .trip_client import NotEnoughSeats, TripNotFound, TripServiceUnavailable

from .permissions import HasInternalKey


logger = logging.getLogger(__name__)


class ReservationListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        """Mes réservations (celles où je suis le passager)."""
        qs = Reservation.objects.filter(passenger_id=request.user.id)
        return Response(ReservationSerializer(qs, many=True).data)

    def post(self, request):
        s = ReservationCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        trip_id = s.validated_data['trip_id']
        seats = s.validated_data['seats']
        user_id = str(request.user.id)
        if not (request.auth or {}).get('phone_verified', False):
            return Response({'detail': 'Confirmez votre numéro de téléphone avant de réserver.'}, status=403)

        # 1. Vérifications avant de toucher aux places
        try:
            trip = trip_client.get_trip(trip_id)
        except TripNotFound:
            return Response({'detail': 'Trajet introuvable.'}, status=404)
        except TripServiceUnavailable:
            return Response({'detail': 'Service des trajets indisponible.'}, status=503)

        pickup_latitude = s.validated_data.get('pickup_latitude')
        pickup_longitude = s.validated_data.get('pickup_longitude')
        is_express = pickup_latitude is not None
        if trip['status'] != 'PUBLISHED' and not (is_express and trip['status'] == 'IN_PROGRESS'):
            return Response({'detail': "Ce trajet n'est plus disponible."}, status=409)
        if is_express:
            if not trip.get('express_enabled'):
                return Response({'detail': 'Ce trajet n’accepte pas les réservations express.'}, status=409)
            try:
                compatible = trip_client.express_pickup_compatible(
                    trip_id, pickup_latitude, pickup_longitude,
                )
            except TripServiceUnavailable:
                return Response({'detail': 'Service des trajets indisponible.'}, status=503)
            if not compatible:
                return Response({'detail': 'Le point de prise en charge est trop éloigné du véhicule.'}, status=409)
        if str(trip['driver_id']) == user_id:
            return Response({'detail': 'Vous ne pouvez pas réserver votre propre trajet.'}, status=403)
        if Reservation.objects.filter(trip_id=trip_id, passenger_id=user_id,
                                      status__in=Reservation.ACTIVE_STATUSES).exists():
            return Response({'detail': 'Vous avez déjà une réservation sur ce trajet.'}, status=409)

        # 2. Retirer les places (atomique côté Trip Service)
        try:
            info = trip_client.reserve_seats(trip_id, seats, express=is_express)
        except NotEnoughSeats:
            return Response({'detail': 'Pas assez de places disponibles.'}, status=409)
        except TripNotFound:
            return Response({'detail': 'Trajet introuvable.'}, status=404)
        except TripServiceUnavailable:
            return Response({'detail': 'Service des trajets indisponible.'}, status=503)

        # 3. Enregistrer la réservation. Si ça échoue, on rend les places : jamais de places "perdues".
        try:
            with transaction.atomic():
                reservation = Reservation.objects.create(
                    trip_id=trip_id, passenger_id=user_id, driver_id=info['driver_id'],
                    seats=seats, price_per_seat=info['price_per_seat'],
                    expires_at=timezone.now() + timedelta(minutes=settings.PAYMENT_WINDOW_MINUTES),
                    is_express=is_express, pickup_latitude=pickup_latitude,
                    pickup_longitude=pickup_longitude,
                )
        except Exception as exc:
            self._give_back(trip_id, seats)
            if isinstance(exc, IntegrityError):  # deux demandes simultanées du même passager
                return Response({'detail': 'Vous avez déjà une réservation sur ce trajet.'}, status=409)
            raise

        notify(reservation.driver_id, reservation,
               'EXPRESS_REQUESTED' if is_express else 'BOOKING_REQUESTED',
               'Vous avez reçu une demande express.' if is_express
               else 'Vous avez reçu une nouvelle demande de réservation.')
        publish_event('booking.created', 'booking-service', {
            'reservation_id': str(reservation.id), 'trip_id': str(reservation.trip_id),
            'passenger_id': str(reservation.passenger_id), 'driver_id': str(reservation.driver_id),
            'status': reservation.status,
        })

        return Response(ReservationSerializer(reservation).data, status=status.HTTP_201_CREATED)

    @staticmethod
    def _give_back(trip_id, seats):
        try:
            trip_client.release_seats(trip_id, seats)
        except TripServiceUnavailable:
            logger.error('Impossible de rendre %s place(s) du trajet %s', seats, trip_id)
            
            
class ReceivedReservationsView(APIView):
    """Réservations faites sur MES trajets (vue du conducteur)."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = Reservation.objects.filter(driver_id=request.user.id)
        return Response(ReservationSerializer(qs, many=True).data)


class ReceivedReservationsWithPassengersView(APIView):
    """Vue conducteur : ses réservations reçues avec la fiche des passagers confirmés."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        # Le filtre par conducteur garantit qu'un compte ne récupère jamais les
        # réservations d'un autre conducteur, même en appelant l'API directement.
        reservations = Reservation.objects.filter(driver_id=request.user.id).order_by('-created_at')
        passenger_cards = {}
        results = []
        for reservation in reservations:
            passenger = None
            if reservation.status in (Reservation.Status.CONFIRMED, Reservation.Status.COMPLETED):
                passenger_id = str(reservation.passenger_id)
                if passenger_id not in passenger_cards:
                    try:
                        card = user_client.get_card(passenger_id)
                        # Ne renvoyer que les champs nécessaires à la liste conducteur.
                        passenger_cards[passenger_id] = ({
                            'display_name': card.get('display_name'),
                            'has_photo': bool(card.get('has_photo')),
                        } if card else None)
                    except user_client.UserServiceUnavailable:
                        # Les réservations restent visibles même si le service
                        # profil ne répond pas momentanément.
                        passenger_cards[passenger_id] = None
                passenger = passenger_cards[passenger_id]

            row = ReservationSerializer(reservation).data
            row['passenger'] = passenger
            results.append(row)
        return Response(results)


class ReservationDetailView(APIView):
    """Visible par le passager et par le conducteur du trajet, et par personne d'autre."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        uid = request.user.id
        reservation = Reservation.objects.filter(pk=pk).filter(
            Q(passenger_id=uid) | Q(driver_id=uid)).first()
        if reservation is None:
            return Response({'detail': 'Réservation introuvable.'}, status=404)
        return Response(ReservationSerializer(reservation).data)


class ReservationParticipantView(APIView):
    """Photo et fiche de l'autre participant, accessibles dans la fenêtre prévue."""
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        reservation = Reservation.objects.filter(
            pk=pk, status__in=[Reservation.Status.CONFIRMED, Reservation.Status.COMPLETED],
        ).filter(Q(passenger_id=request.user.id) | Q(driver_id=request.user.id)).first()
        if reservation is None:
            return Response({'detail': 'Réservation confirmée introuvable.'}, status=404)

        try:
            trip = trip_client.get_trip(reservation.trip_id)
        except (trip_client.TripNotFound, trip_client.TripServiceUnavailable):
            return Response({'detail': 'Service des trajets indisponible.'}, status=503)
        departure_at = parse_datetime(trip.get('departure_at', ''))
        if departure_at is None or timezone.now() > departure_at + timedelta(hours=24):
            return Response({'detail': 'La période de visibilité des participants est terminée.'}, status=410)

        other_user_id = (reservation.driver_id if str(request.user.id) == str(reservation.passenger_id)
                         else reservation.passenger_id)
        wants_photo = request.query_params.get('photo') == '1'
        try:
            if (str(request.user.id) == str(reservation.passenger_id)
                    and trip.get('publisher_account_type') == 'COMPANY'):
                card = trip_client.get_assigned_driver_card(reservation.trip_id, photo=wants_photo)
                if wants_photo:
                    response = HttpResponse(card.content, content_type=card.headers.get('Content-Type', 'application/octet-stream'))
                    response['Cache-Control'] = 'private, no-store'
                    return response
                return Response(card)
            if wants_photo:
                image = user_client.get_photo(other_user_id)
                if image is None:
                    return Response({'detail': 'Aucune photo de profil disponible.'}, status=404)
                response = HttpResponse(image.content, content_type=image.headers.get('Content-Type', 'application/octet-stream'))
                response['Cache-Control'] = 'private, no-store'
                return response
            card = user_client.get_card(other_user_id)
        except user_client.UserServiceUnavailable:
            return Response({'detail': 'Service des profils indisponible.'}, status=503)
        if card is None:
            return Response({'detail': 'Profil introuvable.'}, status=404)
        return Response(card)


def _visible_trip_for_reservation(reservation):
    """Charge le trajet et vérifie la fenêtre de visibilité des participants."""
    try:
        trip = trip_client.get_trip(reservation.trip_id)
    except trip_client.TripNotFound:
        return None, Response({'detail': 'Trajet introuvable.'}, status=404)
    except trip_client.TripServiceUnavailable:
        return None, Response({'detail': 'Service des trajets indisponible.'}, status=503)
    departure_at = parse_datetime(trip.get('departure_at', ''))
    if departure_at is None or timezone.now() > departure_at + timedelta(hours=24):
        return None, Response({'detail': 'La période de visibilité des participants est terminée.'}, status=410)
    return trip, None


def _confirmed_trip_reservations(reservation):
    return Reservation.objects.filter(
        trip_id=reservation.trip_id,
        status__in=[Reservation.Status.CONFIRMED, Reservation.Status.COMPLETED],
    ).order_by('created_at')


class ReservationParticipantsView(APIView):
    """Liste le conducteur et tous les passagers confirmés du trajet."""
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        reservation = Reservation.objects.filter(
            pk=pk, status__in=[Reservation.Status.CONFIRMED, Reservation.Status.COMPLETED],
        ).filter(Q(passenger_id=request.user.id) | Q(driver_id=request.user.id)).first()
        if reservation is None:
            return Response({'detail': 'Réservation confirmée introuvable.'}, status=404)

        trip, error = _visible_trip_for_reservation(reservation)
        if error:
            return error

        rows = list(_confirmed_trip_reservations(reservation))
        caller_id = str(request.user.id)
        participants = []
        assigned_driver = None
        company_trip = trip.get('publisher_account_type') == 'COMPANY'
        if company_trip:
            try:
                assigned_driver = trip_client.get_assigned_driver_card(reservation.trip_id)
            except trip_client.TripNotFound:
                assigned_driver = None
            except trip_client.TripServiceUnavailable:
                return Response({'detail': 'Service des trajets indisponible.'}, status=503)
            if assigned_driver and str(assigned_driver.get('id')) != caller_id:
                participants.append({
                    'id': str(assigned_driver.get('id')),
                    'display_name': assigned_driver.get('display_name') or 'Conducteur de la compagnie',
                    'role': 'Conducteur',
                    'has_photo': bool(assigned_driver.get('has_photo')),
                    'city': '',
                    'rating_average': None,
                    'rating_count': 0,
                    'company_driver': True,
                })
        else:
            driver_id = str(reservation.driver_id)
            if driver_id != caller_id:
                try:
                    card = user_client.get_card(driver_id)
                except user_client.UserServiceUnavailable:
                    return Response({'detail': 'Service des profils indisponible.'}, status=503)
                participants.append({
                    'id': driver_id,
                    'display_name': (card or {}).get('display_name') or 'Conducteur',
                    'role': 'Conducteur',
                    'has_photo': bool((card or {}).get('has_photo')),
                    'city': (card or {}).get('city') or '',
                    'rating_average': (card or {}).get('rating_average'),
                    'rating_count': (card or {}).get('rating_count', 0),
                    'company_driver': False,
                })

        passenger_ids = []
        for row in rows:
            passenger_id = str(row.passenger_id)
            if passenger_id != caller_id and passenger_id not in passenger_ids:
                passenger_ids.append(passenger_id)
        for passenger_id in passenger_ids:
            try:
                card = user_client.get_card(passenger_id)
            except user_client.UserServiceUnavailable:
                return Response({'detail': 'Service des profils indisponible.'}, status=503)
            participants.append({
                'id': passenger_id,
                'display_name': (card or {}).get('display_name') or 'Passager',
                'role': 'Passager',
                'has_photo': bool((card or {}).get('has_photo')),
                'city': (card or {}).get('city') or '',
                'rating_average': (card or {}).get('rating_average'),
                'rating_count': (card or {}).get('rating_count', 0),
                'company_driver': False,
            })
        return Response({'participants': participants})


class ReservationParticipantPhotoView(APIView):
    """Sert une photo uniquement aux personnes partageant une réservation du trajet."""
    permission_classes = [IsAuthenticated]

    def get(self, request, pk, user_id):
        reservation = Reservation.objects.filter(
            pk=pk, status__in=[Reservation.Status.CONFIRMED, Reservation.Status.COMPLETED],
        ).filter(Q(passenger_id=request.user.id) | Q(driver_id=request.user.id)).first()
        if reservation is None:
            return Response({'detail': 'Réservation confirmée introuvable.'}, status=404)

        trip, error = _visible_trip_for_reservation(reservation)
        if error:
            return error

        rows = _confirmed_trip_reservations(reservation)
        viewer_id = str(request.user.id)
        target_id = str(user_id)
        allowed_viewers = {str(reservation.driver_id)}
        allowed_viewers.update(str(row.passenger_id) for row in rows)
        allowed_targets = set(allowed_viewers)
        company_trip = trip.get('publisher_account_type') == 'COMPANY'
        assigned_driver = None
        if company_trip:
            try:
                assigned_driver = trip_client.get_assigned_driver_card(reservation.trip_id)
            except trip_client.TripNotFound:
                assigned_driver = None
            except trip_client.TripServiceUnavailable:
                return Response({'detail': 'Service des trajets indisponible.'}, status=503)
            allowed_targets.discard(str(reservation.driver_id))
            if assigned_driver:
                allowed_targets.add(str(assigned_driver.get('id')))

        if viewer_id not in allowed_viewers or target_id not in allowed_targets or target_id == viewer_id:
            return Response({'detail': 'Photo indisponible pour cette réservation.'}, status=404)

        try:
            if company_trip and assigned_driver and target_id == str(assigned_driver.get('id')):
                image = trip_client.get_assigned_driver_card(reservation.trip_id, photo=True)
            else:
                image = user_client.get_photo(user_id)
        except trip_client.TripNotFound:
            return Response({'detail': 'Photo indisponible.'}, status=404)
        except trip_client.TripServiceUnavailable:
            return Response({'detail': 'Service des trajets indisponible.'}, status=503)
        except user_client.UserServiceUnavailable:
            return Response({'detail': 'Service des profils indisponible.'}, status=503)

        if image is None or image.status_code == 404:
            return Response({'detail': 'Aucune photo de profil disponible.'}, status=404)
        response = HttpResponse(image.content, content_type=image.headers.get('Content-Type', 'application/octet-stream'))
        response['Cache-Control'] = 'private, no-store'
        return response


class ReservationPayView(APIView):
    """Paiement SIMULÉ : passe la réservation de « en attente » à « confirmée »."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        reservation = Reservation.objects.filter(pk=pk, passenger_id=request.user.id).first()
        if reservation is None:
            return Response({'detail': 'Réservation introuvable.'}, status=404)

        now = timezone.now()
        if (reservation.status == Reservation.Status.PENDING_PAYMENT
                and reservation.expires_at and reservation.expires_at <= now):
            # Trop tard : on expire la réservation et on rend les places.
            try:
                close_reservation(pk, [Reservation.Status.PENDING_PAYMENT], Reservation.Status.EXPIRED)
            except TripServiceUnavailable:
                return Response({'detail': 'Service des trajets indisponible.'}, status=503)
            return Response({'detail': 'Le délai de paiement est dépassé : réservation expirée.'}, status=409)

        # Le code est à usage unique et n'est renvoyé qu'à cette confirmation.
        departure_code = f'{secrets.randbelow(1_000_000):06d}'
        updated = Reservation.objects.filter(
            pk=pk, status=Reservation.Status.PENDING_PAYMENT, expires_at__gt=now,
        ).update(
            status=Reservation.Status.CONFIRMED,
            departure_code=departure_code,
            departure_code_digest=Reservation.digest_departure_code(departure_code),
            departure_code_used_at=None,
            updated_at=now,
        )
        if not updated:
            return Response({'detail': 'Cette réservation ne peut pas être payée.'}, status=409)

        reservation.refresh_from_db()
        notify(reservation.driver_id, reservation, 'BOOKING_CONFIRMED',
               'Une réservation a été confirmée pour votre trajet.')
        publish_event('booking.confirmed', 'booking-service', {
            'reservation_id': str(reservation.id), 'trip_id': str(reservation.trip_id),
            'passenger_id': str(reservation.passenger_id), 'driver_id': str(reservation.driver_id),
            'status': reservation.status,
        })
        return Response({**ReservationSerializer(reservation).data,
                         'departure_code': departure_code})


class DepartureCodeView(APIView):
    """Le passager peut retrouver son code tant que le chauffeur ne l'a pas validé."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        reservation = Reservation.objects.filter(
            pk=pk,
            passenger_id=request.user.id,
            status=Reservation.Status.CONFIRMED,
            departure_code_used_at__isnull=True,
        ).first()
        if reservation is None or not reservation.departure_code:
            return Response({'detail': 'Le code de départ n’est plus disponible.'}, status=404)
        response = Response({'departure_code': reservation.departure_code})
        response['Cache-Control'] = 'private, no-store'
        return response


class DepartureCodeVerifyView(APIView):
    """Le conducteur valide une seule fois le code remis par le passager."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        code = request.data.get('code')
        if not isinstance(code, str) or len(code) != 6 or not code.isdigit():
            return Response({'code': 'Saisissez le code à 6 chiffres.'}, status=400)

        now = timezone.now()
        reservation = Reservation.objects.filter(
            pk=pk, driver_id=request.user.id,
            status=Reservation.Status.CONFIRMED,
            departure_code_used_at__isnull=True,
        ).first()
        if reservation is None:
            return Response({'detail': 'Réservation introuvable ou code déjà utilisé.'}, status=404)

        digest = Reservation.digest_departure_code(code)
        if not hmac.compare_digest(reservation.departure_code_digest, digest):
            return Response({'detail': 'Code de départ invalide.'}, status=400)

        updated = Reservation.objects.filter(
            pk=pk, status=Reservation.Status.CONFIRMED,
            departure_code_used_at__isnull=True,
            departure_code_digest=digest,
        ).update(departure_code_used_at=now, departure_code='', updated_at=now)
        if not updated:
            return Response({'detail': 'Code déjà utilisé.'}, status=409)
        return Response({'detail': 'Code validé.', 'verified_at': now})


class ReservationCancelView(APIView):
    """Le passager annule sa réservation : les places sont rendues au trajet."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        reservation = Reservation.objects.filter(pk=pk, passenger_id=request.user.id).first()
        if reservation is None:
            return Response({'detail': 'Réservation introuvable.'}, status=404)
        try:
            done = close_reservation(pk, Reservation.ACTIVE_STATUSES, Reservation.Status.CANCELLED)
        except TripServiceUnavailable:
            return Response({'detail': 'Service des trajets indisponible, réessayez.'}, status=503)
        if not done:
            return Response({'detail': 'Cette réservation ne peut plus être annulée.'}, status=409)
        reservation.refresh_from_db()
        notify(reservation.driver_id, reservation, 'BOOKING_CANCELLED',
               'Une réservation de votre trajet a été annulée.')
        publish_event('booking.cancelled', 'booking-service', {
            'reservation_id': str(reservation.id), 'trip_id': str(reservation.trip_id),
            'passenger_id': str(reservation.passenger_id), 'driver_id': str(reservation.driver_id),
            'status': reservation.status,
        })
        return Response(ReservationSerializer(reservation).data)


class NotificationListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        items = Notification.objects.filter(user_id=request.user.id)
        return Response(NotificationSerializer(items, many=True).data)


class NotificationReadView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        now = timezone.now()
        updated = Notification.objects.filter(pk=pk, user_id=request.user.id,
                                              read_at__isnull=True).update(read_at=now)
        if not updated:
            item = Notification.objects.filter(pk=pk, user_id=request.user.id).first()
            if item is None:
                return Response({'detail': 'Notification introuvable.'}, status=404)
        item = Notification.objects.get(pk=pk)
        return Response(NotificationSerializer(item).data)


class ReservationSOSView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        reservation = Reservation.objects.filter(
            pk=pk, status=Reservation.Status.CONFIRMED,
        ).filter(Q(passenger_id=request.user.id) | Q(driver_id=request.user.id)).first()
        if reservation is None:
            return Response({'detail': 'Seul un participant à une réservation confirmée peut lancer une alerte.'}, status=404)
        serializer = SOSCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        alert = serializer.save(reservation=reservation, reporter_id=request.user.id)
        other_user_id = (reservation.driver_id if str(request.user.id) == str(reservation.passenger_id)
                         else reservation.passenger_id)
        notify(other_user_id, reservation, 'SOS_ALERT', 'Un participant a déclenché une alerte SOS.')
        return Response(SOSAlertSerializer(alert).data, status=201)

    def get(self, request, pk):
        reservation = Reservation.objects.filter(pk=pk).filter(
            Q(passenger_id=request.user.id) | Q(driver_id=request.user.id),
        ).first()
        if reservation is None:
            return Response({'detail': 'Réservation introuvable.'}, status=404)
        alerts = SOSAlert.objects.filter(reservation=reservation)
        return Response(SOSAlertSerializer(alerts, many=True).data)


class IncidentReportListCreateView(APIView):
    """Un participant peut déclarer un incident et consulter ses signalements."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        reports = IncidentReport.objects.filter(reporter_id=request.user.id)
        return Response(IncidentReportSerializer(reports, many=True).data)

    def post(self, request):
        serializer = IncidentReportCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reservation = serializer.validated_data['reservation']
        user_id = str(request.user.id)
        if user_id not in (str(reservation.passenger_id), str(reservation.driver_id)):
            return Response({'detail': 'Seuls les participants peuvent signaler cette réservation.'},
                            status=403)
        report = serializer.save(reporter_id=request.user.id)
        return Response(IncidentReportSerializer(report).data, status=201)


class ReservationReviewView(APIView):
    """Chaque participant peut noter l'autre après la fin du trajet."""
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        reservation = Reservation.objects.filter(pk=pk, status=Reservation.Status.COMPLETED).first()
        if reservation is None:
            return Response({'detail': 'Seule une réservation terminée peut être évaluée.'}, status=409)
        reviewer_id = str(request.user.id)
        if reviewer_id == str(reservation.passenger_id):
            target_id = reservation.driver_id
        elif reviewer_id == str(reservation.driver_id):
            target_id = reservation.passenger_id
        else:
            return Response({'detail': 'Seuls les participants peuvent évaluer ce trajet.'}, status=403)
        serializer = TripReviewCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            review = serializer.save(reservation=reservation, reviewer_id=reviewer_id,
                                     reviewed_user_id=target_id)
        except IntegrityError:
            return Response({'detail': 'Vous avez déjà évalué cette réservation.'}, status=409)
        try:
            user_client.record_rating(target_id, review.id, review.rating)
            review.rating_synced = True
            review.save(update_fields=['rating_synced'])
        except user_client.UserServiceUnavailable:
            logger.warning('Note %s en attente de synchronisation vers User Service', review.id)
        return Response(TripReviewSerializer(review).data, status=201)


class UserReviewListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, user_id):
        reviews = TripReview.objects.filter(reviewed_user_id=user_id)
        return Response(TripReviewSerializer(reviews, many=True).data)
    

class InternalReservationView(APIView):
    """Pour les autres services (Messaging, Review) : qui participe à cette réservation ?

    Non exposée par la Gateway. N'accepte que la clé interne.
    """

    authentication_classes = []
    permission_classes = [HasInternalKey]

    def get(self, request, pk):
        reservation = Reservation.objects.filter(pk=pk).first()
        if reservation is None:
            return Response({'detail': 'Réservation introuvable.'}, status=404)
        return Response({
            'id': str(reservation.id),
            'trip_id': str(reservation.trip_id),
            'passenger_id': str(reservation.passenger_id),
            'driver_id': str(reservation.driver_id),
            'status': reservation.status,
        })


class InternalTripCompleteView(APIView):
    """Appel du Trip Service à la fin effective d'un trajet."""
    authentication_classes = []
    permission_classes = [HasInternalKey]

    def post(self, request, trip_id):
        now = timezone.now()
        reservations = Reservation.objects.filter(
            trip_id=trip_id, status=Reservation.Status.CONFIRMED,
        )
        for reservation in reservations.iterator():
            notify(reservation.passenger_id, reservation, 'TRIP_COMPLETED',
                   'Le trajet est terminé. Vous pouvez maintenant laisser une évaluation.')
        reservations.update(status=Reservation.Status.COMPLETED, updated_at=now)
        return Response({'detail': 'Réservations du trajet mises à jour.'})


class InternalTripTrackingAccessView(APIView):
    authentication_classes = []
    permission_classes = [HasInternalKey]

    def get(self, request, trip_id, user_id):
        allowed = Reservation.objects.filter(
            trip_id=trip_id, passenger_id=user_id, status=Reservation.Status.CONFIRMED,
        ).exists()
        if not allowed:
            return Response({'detail': 'Accès au suivi refusé.'}, status=404)
        return Response({'allowed': True})


class InternalTripDriverChangedView(APIView):
    authentication_classes = []
    permission_classes = [HasInternalKey]

    def post(self, request, trip_id):
        driver_name = request.data.get('driver_name', '').strip()
        if not driver_name:
            return Response({'driver_name': 'Nom obligatoire.'}, status=400)
        reservations = Reservation.objects.filter(
            trip_id=trip_id, status=Reservation.Status.CONFIRMED,
        )
        for reservation in reservations.iterator():
            notify(reservation.passenger_id, reservation, 'DRIVER_CHANGED',
                   f"Le conducteur affecté a changé : {driver_name}.")
        return Response({'detail': 'Participants notifiés.'})


class InternalTripCancelledView(APIView):
    authentication_classes = []
    permission_classes = [HasInternalKey]

    def post(self, request, trip_id):
        now = timezone.now()
        active = Reservation.objects.filter(
            trip_id=trip_id, status__in=Reservation.ACTIVE_STATUSES,
        )
        for reservation in active.iterator():
            notify(reservation.passenger_id, reservation, 'TRIP_CANCELLED',
                   'Le trajet a été annulé par le conducteur.')
        active.update(status=Reservation.Status.CANCELLED, cancelled_at=now, updated_at=now)
        return Response({'detail': 'Réservations annulées et participants notifiés.'})
