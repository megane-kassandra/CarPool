from django.shortcuts import render


def home(request):
    return confirmation(request)


def reservation_history(request):
    """Page qui liste tout l'historique du passager connecté."""
    return render(request, 'bookings/reservation_history.html', {
        'active_nav': 'bookings', 'show_profile': True,
    })


def confirmation(request, reservation_id=None):
    return render(request, 'bookings/home.html', {
        'active_nav': 'bookings', 'show_profile': True,
        'reservation_id': str(reservation_id or ''),
    })


def current_trip(request, reservation_id=None):
    return render(request, 'bookings/current_trip.html', {
        'active_nav': 'bookings', 'show_profile': True,
        'reservation_id': str(reservation_id or ''),
    })
