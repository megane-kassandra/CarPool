import hmac

from django.conf import settings
from rest_framework.permissions import BasePermission


class HasInternalKey(BasePermission):
    """Routes réservées aux autres services : elles exigent l'en-tête X-Internal-Key."""

    def has_permission(self, request, view):
        key = request.headers.get('X-Internal-Key', '')
        expected = settings.INTERNAL_API_KEY or ''
        return bool(expected) and hmac.compare_digest(key, expected)