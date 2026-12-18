from django.shortcuts import get_object_or_404, render
from django.conf import settings

from django.utils import timezone
from django.utils.dateparse import parse_date
from django.db.models import Q

from .models import Locality, Trip, Vehicle


def home(request):
    return render(request, 'trips/home.html', {'active_nav': 'search'})


def search_results(request):
    origin_query = request.GET.get('origin', '').strip()
    destination_query = request.GET.get('destination', '').strip()
    actual_trips = []
    if origin_query and destination_query:
        try:
            minimum_seats = max(1, int(request.GET.get('seats', '1') or '1'))
        except ValueError:
            minimum_seats = 1
        queryset = Trip.objects.filter(
            status=Trip.Status.PUBLISHED,
            departure_at__gt=timezone.now(),
            seats_available__gte=minimum_seats,
        ).select_related('origin', 'destination')
        date_filter = parse_date(request.GET.get('date', ''))
        if date_filter:
            queryset = queryset.filter(departure_at__date=date_filter)

        def match_trip_point(query, field):
            """Recherche une ville ou un point de rendez-vous enregistré sur un trajet."""
            meeting_field = f'{field}_meeting_point'
            locality = Locality.objects.filter(name__iexact=query, is_active=True).first()
            matches = (
                Q(**{f'{meeting_field}__iexact': query})
                | Q(**{f'{field}__name__iexact': query})
                | Q(**{f'{meeting_field}__icontains': query})
                | Q(**{f'{field}__name__icontains': query})
            )
            if locality:
                locality_ids = {locality.id}
                if request.GET.get('neighbors') == 'on':
                    locality_ids.update(locality.neighbor_ids())
                matches |= Q(**{f'{field}_id__in': locality_ids})
            return matches

        queryset = queryset.filter(
            match_trip_point(origin_query, 'origin'),
            match_trip_point(destination_query, 'destination'),
        )
        for item in queryset[:30]:
            vehicle = Vehicle.objects.filter(pk=item.vehicle_id).first() if item.vehicle_id else None
            actual_trips.append({
                'time': item.departure_at.strftime('%H:%M'),
                'arrival': '—', 'duration': 'Voir la carte',
                'origin_display': item.origin_meeting_point or item.origin.name,
                'destination_display': item.destination_meeting_point or item.destination.name,
                'driver': 'Compagnie' if item.publisher_account_type == 'COMPANY' else 'Conducteur particulier',
                'badge': 'Compagnie' if item.publisher_account_type == 'COMPANY' else 'Conducteur',
                'vehicle': f'{vehicle.make}{f" {vehicle.model_name}" if vehicle.model_name else ""} · {vehicle.capacity} places' if vehicle else 'Véhicule non renseigné',
                'price': f'{item.price_per_seat:,}'.replace(',', ' ') + ' FCFA',
                'available': f'{item.seats_available} places restantes',
                'url': f'/trips/{item.id}/',
                'full': False,
            })
    context = {
        'active_nav': 'search',
        'show_profile': True,
        'search': {
            'origin': origin_query,
            'destination': destination_query,
            'date': request.GET.get('date', ''),
            'seats': request.GET.get('seats', '1'),
            'neighbors': request.GET.get('neighbors') == 'on',
        },
        'trips': actual_trips,
    }
    context['trip_count'] = len(actual_trips)
    return render(request, 'trips/search_results.html', context)


def trip_detail(request, trip_id=None):
    trip = get_object_or_404(
        Trip.objects.select_related('origin', 'destination'),
        pk=trip_id, status__in=[
            Trip.Status.PUBLISHED, Trip.Status.IN_PROGRESS,
            Trip.Status.COMPLETED, Trip.Status.CANCELLED,
        ],
    ) if trip_id else None
    if trip is None:
        from django.http import HttpResponseNotFound
        return HttpResponseNotFound('Ouvrez un trajet depuis les résultats de recherche.')
    origin_name = trip.origin_meeting_point or trip.origin.name
    destination_name = trip.destination_meeting_point or trip.destination.name
    known_coordinates = {
        'yaoundé': (3.8480, 11.5021),
        'yaounde': (3.8480, 11.5021),
        'douala': (4.0511, 9.7679),
    }
    origin_coordinates = (
        (float(trip.origin_latitude), float(trip.origin_longitude))
        if trip.origin_latitude is not None and trip.origin_longitude is not None
        else known_coordinates.get(trip.origin.name.casefold())
    )
    destination_coordinates = (
        (float(trip.destination_latitude), float(trip.destination_longitude))
        if trip.destination_latitude is not None and trip.destination_longitude is not None
        else known_coordinates.get(trip.destination.name.casefold())
    )
    vehicle = Vehicle.objects.filter(pk=trip.vehicle_id).first() if trip.vehicle_id else None
    context = {
        'active_nav': 'search',
        'show_profile': True,
        'trip': trip,
        'vehicle': vehicle,
        'trip_id': str(trip.id),
        'origin_name': origin_name,
        'destination_name': destination_name,
        'departure_time': trip.departure_at.strftime('%H:%M'),
        'departure_date': trip.departure_at.strftime('%A %d %B %Y'),
        'price': f'{trip.price_per_seat:,}'.replace(',', ' '),
        'unit_price': trip.price_per_seat,
        'seats': trip.seats_available,
        'seat_options': range(1, trip.seats_available + 1),
        'origin_lat': origin_coordinates[0] if origin_coordinates else '',
        'origin_lon': origin_coordinates[1] if origin_coordinates else '',
        'destination_lat': destination_coordinates[0] if destination_coordinates else '',
        'destination_lon': destination_coordinates[1] if destination_coordinates else '',
    }
    return render(request, 'trips/trip_detail.html', context)


def publish_trip(request):
    return render(request, 'trips/publish.html', {
        'active_nav': 'publish', 'show_profile': True,
        # Transmet le taux configuré pour que le navigateur affiche le tarif estimé.
        'price_per_km': settings.TRIP_PRICE_PER_KM,
    })


def company_dashboard(request):
    return render(request, 'trips/company_dashboard.html', {
        'active_nav': 'my-trips', 'show_profile': True,
    })
