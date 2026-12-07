import logging
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import trip_client
from .models import Reservation
from .serializers import ReservationCreateSerializer, ReservationSerializer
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

        # 1. Vérifications avant de toucher aux places
        try:
            trip = trip_client.get_trip(trip_id)
        except TripNotFound:
            return Response({'detail': 'Trajet introuvable.'}, status=404)
        except TripServiceUnavailable:
            return Response({'detail': 'Service des trajets indisponible.'}, status=503)

        if trip['status'] != 'PUBLISHED':
            return Response({'detail': "Ce trajet n'est plus disponible."}, status=409)
        if str(trip['driver_id']) == user_id:
            return Response({'detail': 'Vous ne pouvez pas réserver votre propre trajet.'}, status=403)
        if Reservation.objects.filter(trip_id=trip_id, passenger_id=user_id,
                                      status__in=Reservation.ACTIVE_STATUSES).exists():
            return Response({'detail': 'Vous avez déjà une réservation sur ce trajet.'}, status=409)

        # 2. Retirer les places (atomique côté Trip Service)
        try:
            info = trip_client.reserve_seats(trip_id, seats)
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
                )
        except Exception as exc:
            self._give_back(trip_id, seats)
            if isinstance(exc, IntegrityError):  # deux demandes simultanées du même passager
                return Response({'detail': 'Vous avez déjà une réservation sur ce trajet.'}, status=409)
            raise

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

        updated = Reservation.objects.filter(
            pk=pk, status=Reservation.Status.PENDING_PAYMENT, expires_at__gt=now,
        ).update(status=Reservation.Status.CONFIRMED, updated_at=now)
        if not updated:
            return Response({'detail': 'Cette réservation ne peut pas être payée.'}, status=409)

        reservation.refresh_from_db()
        return Response(ReservationSerializer(reservation).data)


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
        return Response(ReservationSerializer(reservation).data)
    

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