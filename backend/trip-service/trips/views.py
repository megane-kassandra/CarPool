from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticatedOrReadOnly,IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from django.db.models import F
from django.db.models.functions import Least


from .permissions import HasInternalKey
from .models import Locality, Trip
from .serializers import (
    LocalitySerializer, TripCreateSerializer, TripSerializer, TripUpdateSerializer, SeatsSerializer
)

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
        serializer = TripCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        trip = serializer.save(
            driver_id=request.user.id,
            publisher_account_type=request.auth.get('account_type', 'INDIVIDUAL'),
        )
        return Response(TripSerializer(trip).data, status=status.HTTP_201_CREATED)
    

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
        trip.status = Trip.Status.CANCELLED
        trip.save(update_fields=['status', 'updated_at'])
        # Plus tard : publier l'événement TripCancelled (RabbitMQ) pour prévenir les passagers.
        return Response(TripSerializer(trip).data)
    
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
        updated = Trip.objects.filter(
            pk=pk, status=Trip.Status.PUBLISHED,
            departure_at__gt=timezone.now(), seats_available__gte=n,
        ).update(seats_available=F('seats_available') - n)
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