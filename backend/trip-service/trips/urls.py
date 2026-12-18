from django.urls import path

from . import views
from .pages import company_dashboard, publish_trip, search_results, trip_detail

urlpatterns = [
    path('search/', search_results, name='search-results-page'),
    path('trip-detail/', trip_detail, name='trip-detail-page'),
    path('trips/<uuid:trip_id>/', trip_detail, name='trip-detail-page-id'),
    path('publish/', publish_trip, name='publish-page'),
    path('company/', company_dashboard, name='company-dashboard-page'),
    path('api/v1/locations/', views.LocalityListView.as_view(), name='locality-list'),
    path('api/v1/vehicles/', views.VehicleListCreateView.as_view(), name='vehicle-list-create'),
    path('api/v1/company-drivers/', views.CompanyDriverListCreateView.as_view(), name='company-driver-list-create'),
    path('api/v1/geocode/', views.PlaceSearchView.as_view(), name='place-search'),
    path('api/v1/reverse-geocode/', views.PlaceReverseView.as_view(), name='place-reverse-geocode'),
    path('api/v1/directions/', views.DirectionsView.as_view(), name='directions'),
    path('api/v1/road-reports/', views.RoadReportListCreateView.as_view(), name='road-report-list-create'),
    path('api/v1/trips/suggestions/', views.TripLocationSuggestionsView.as_view(), name='trip-location-suggestions'),
    path('api/v1/trips/', views.TripListCreateView.as_view(), name='trip-list'),
    path('api/v1/trips/mine/', views.MyTripsView.as_view(), name='trip-mine'),
    path('api/v1/trips/<uuid:pk>/', views.TripDetailView.as_view(), name='trip-detail'),
    path('api/v1/trips/<uuid:pk>/cancel/', views.TripCancelView.as_view(), name='trip-cancel'),
    path('api/v1/trips/<uuid:pk>/<str:action>/', views.TripLifecycleView.as_view(), name='trip-lifecycle'),
    path('api/v1/trips/<uuid:pk>/gps/sharing/', views.TripGpsSharingView.as_view(), name='trip-gps-sharing'),
    path('api/v1/trips/<uuid:pk>/gps/location/', views.TripLocationView.as_view(), name='trip-gps-location'),
    path('api/v1/trips/<uuid:pk>/assign-driver/', views.TripAssignCompanyDriverView.as_view(), name='trip-assign-driver'),
        # Internes (service à service)
    path('internal/trips/<uuid:pk>/reserve/', views.SeatsReserveView.as_view(), name='seats-reserve'),
    path('internal/trips/<uuid:pk>/release/', views.SeatsReleaseView.as_view(), name='seats-release'),
    path('internal/trips/<uuid:trip_id>/assigned-driver-card/', views.InternalCompanyDriverCardView.as_view(), name='internal-assigned-driver-card'),
    path('internal/trips/<uuid:trip_id>/express-pickup-check/', views.InternalExpressPickupCheckView.as_view(), name='internal-express-pickup-check'),
]
