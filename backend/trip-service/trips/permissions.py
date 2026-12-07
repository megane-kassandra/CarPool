import hmac

from django.conf import settings
from rest_framework.permissions import BasePermission


class HasInternalKey(BasePermission):
    """Appels de service à service : en-tête X-Internal-Key = INTERNAL_API_KEY."""

    def has_permission(self, request, view):
        sent = request.headers.get('X-Internal-Key', '')
        return hmac.compare_digest(sent, settings.INTERNAL_API_KEY)