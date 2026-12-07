from django.db import IntegrityError, transaction
from django.db.models import Q
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import booking_client
from .booking_client import BookingServiceUnavailable, ReservationNotFound
from .models import Conversation, Message
from .serializers import (
    ConversationCreateSerializer, ConversationSerializer,
    MessageCreateSerializer, MessageSerializer,
)

# Une réservation annulée ou expirée n'ouvre plus de nouvelle conversation.
CLOSED_STATUSES = ('CANCELLED', 'EXPIRED')


def my_conversations(user_id):
    """Les conversations où je suis le passager OU le conducteur, et seulement elles."""
    return Conversation.objects.filter(Q(passenger_id=user_id) | Q(driver_id=user_id))


class ConversationListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(ConversationSerializer(my_conversations(request.user.id), many=True).data)

    def post(self, request):
        s = ConversationCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        reservation_id = s.validated_data['reservation_id']
        uid = str(request.user.id)

        # Déjà ouverte ? On la renvoie (l'ouverture est « idempotente »), sans appeler le Booking Service.
        existing = Conversation.objects.filter(reservation_id=reservation_id).first()
        if existing:
            if not existing.has_participant(uid):
                return Response({'detail': 'Réservation introuvable.'}, status=404)
            return Response(ConversationSerializer(existing).data)

        try:
            res = booking_client.get_reservation(reservation_id)
        except ReservationNotFound:
            return Response({'detail': 'Réservation introuvable.'}, status=404)
        except BookingServiceUnavailable:
            return Response({'detail': 'Service des réservations indisponible.'}, status=503)

        # Un étranger reçoit 404, comme si la réservation n'existait pas : on ne confirme rien.
        if uid not in (str(res['passenger_id']), str(res['driver_id'])):
            return Response({'detail': 'Réservation introuvable.'}, status=404)
        if res['status'] in CLOSED_STATUSES:
            return Response({'detail': 'Cette réservation est terminée ou annulée.'}, status=409)

        try:
            with transaction.atomic():
                conversation = Conversation.objects.create(
                    reservation_id=reservation_id, trip_id=res['trip_id'],
                    passenger_id=res['passenger_id'], driver_id=res['driver_id'])
        except IntegrityError:
            # Les deux participants ont ouvert la conversation au même instant : l'autre a gagné.
            conversation = Conversation.objects.get(reservation_id=reservation_id)
            return Response(ConversationSerializer(conversation).data)

        return Response(ConversationSerializer(conversation).data, status=status.HTTP_201_CREATED)


class MessageListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def _conversation(self, request, pk):
        # On cherche parmi MES conversations : celle d'un autre est introuvable (404).
        return my_conversations(request.user.id).filter(pk=pk).first()

    def get(self, request, pk):
        conversation = self._conversation(request, pk)
        if conversation is None:
            return Response({'detail': 'Conversation introuvable.'}, status=404)
        return Response(MessageSerializer(conversation.messages.all(), many=True).data)

    def post(self, request, pk):
        conversation = self._conversation(request, pk)
        if conversation is None:
            return Response({'detail': 'Conversation introuvable.'}, status=404)
        s = MessageCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        # L'expéditeur vient du jeton, jamais du corps de la requête.
        message = Message.objects.create(
            conversation=conversation, sender_id=request.user.id, body=s.validated_data['body'])
        return Response(MessageSerializer(message).data, status=status.HTTP_201_CREATED)