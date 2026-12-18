from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .face_engine import FaceEngineError, get_engine
from datetime import timedelta

from .models import FaceAttempt, Profile, RatingEvent
from .permissions import HasInternalKey
from .serializers import (
    CaptureSerializer, FaceLoginSerializer, MyProfileSerializer,
    PhotoUploadSerializer, PublicProfileSerializer,
    InternalCardSerializer
)
from .identity_verification import IdentityVerificationUnavailable, verify_identity


class MyProfileView(generics.RetrieveUpdateAPIView):
    """GET/PATCH /api/v1/users/me/ : le profil est créé vide à la première consultation."""
    serializer_class = MyProfileSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ['get', 'patch', 'head', 'options']

    def get_object(self):
        account_type = (self.request.auth or {}).get('account_type', 'INDIVIDUAL')
        profile, _ = Profile.objects.get_or_create(
            user_id=self.request.user.id,
            defaults={'account_type': account_type},
        )
        return profile


class ProfileDetailView(generics.RetrieveAPIView):
    """GET /api/v1/users/<id>/ : le profil public d'un autre utilisateur."""
    serializer_class = PublicProfileSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return get_object_or_404(Profile, user_id=self.kwargs['user_id'])
    

PHOTO_ERRORS = {
    'document_unreadable': "Le recto de la CNI est illisible ou ne contient pas de visage détectable.",
    'document_mismatch': "Le visage du selfie ne correspond pas au portrait de la CNI.",
    'document_expired': "La CNI semble expirée. Vérifiez la date ou demandez une revue manuelle.",
}


class MyPhotoView(APIView):
    """Enregistre selfie et CNI uniquement après une comparaison faciale réussie."""
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser]

    def get(self, request):
        profile = Profile.objects.filter(user_id=request.user.id).first()
        if not profile or not profile.photo:
            return Response({'detail': 'Aucune photo.'}, status=404)
        response = HttpResponse(bytes(profile.photo), content_type=profile.photo_content_type)
        response['Cache-Control'] = 'private, no-store'
        return response

    def put(self, request):
        s = PhotoUploadSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        photo = s.validated_data['photo']
        document = s.validated_data.get('document')
        photo_bytes = photo.read()
        document_bytes = document.read() if document else None
        try:
            result = verify_identity(
                selfie=photo_bytes,
                document_front=document_bytes,
            )
        except IdentityVerificationUnavailable as exc:
            return Response({'detail': str(exc)}, status=503)
        if result.status != Profile.VERIF_VERIFIED:
            return Response({
                'detail': 'La photo de profil et le portrait de la CNI ne correspondent pas. Choisissez deux images où votre visage est visible.',
                'verification_status': result.status,
                'reason': result.reason,
            }, status=422)

        account_type = (request.auth or {}).get('account_type', 'INDIVIDUAL')
        profile, _ = Profile.objects.get_or_create(
            user_id=request.user.id, defaults={'account_type': account_type})

        now = timezone.now()
        profile.photo = photo_bytes
        profile.photo_content_type = photo.content_type
        profile.photo_updated_at = now
        profile.identity_document = document_bytes
        profile.identity_document_content_type = document.content_type
        profile.identity_document_updated_at = now
        profile.verification_status = Profile.VERIF_VERIFIED
        profile.verification_score = result.similarity
        profile.verified_at = now
        profile.save()
        return Response({'verification_status': Profile.VERIF_VERIFIED}, status=200)


class MyIdentityDocumentView(APIView):
    """GET /api/v1/users/me/identity-document/ : pièce d'identité privée du titulaire."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        profile = Profile.objects.filter(user_id=request.user.id).first()
        if not profile or not profile.identity_document:
            return Response({'detail': 'Aucune pièce d’identité enregistrée.'}, status=404)
        response = HttpResponse(bytes(profile.identity_document), content_type=profile.identity_document_content_type)
        response['Cache-Control'] = 'private, no-store'
        return response
    
    
LOCK_AFTER_FAILURES = 5
FAILURE_WINDOW = timedelta(minutes=10)
LOCK_DURATION = timedelta(minutes=15)


class FaceLoginSettingView(APIView):
    """PUT /api/v1/users/me/face-login/ : activer (avec consentement) ou désactiver."""
    permission_classes = [IsAuthenticated]

    def put(self, request):
        s = FaceLoginSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        profile = Profile.objects.filter(user_id=request.user.id).first()

        if not s.validated_data['enabled']:
            if profile:
                profile.face_login_enabled = False
                profile.face_consent_at = None
                profile.save(update_fields=['face_login_enabled', 'face_consent_at', 'updated_at'])
            return Response({'face_login_enabled': False})

        if not s.validated_data['consent']:
            return Response({'detail': 'Le consentement explicite est nécessaire.'}, status=400)
        if not profile or not profile.photo:
            return Response({'detail': 'Ajoutez une photo de profil pour activer cette option facultative.'}, status=409)
        profile.face_login_enabled = True
        profile.face_consent_at = timezone.now()
        profile.save(update_fields=['face_login_enabled', 'face_consent_at', 'updated_at'])
        return Response({'face_login_enabled': True})


def is_locked(user_id):
    """Bloqué si les 5 dernières tentatives (des 15 dernières minutes) ont toutes échoué en moins de 10 minutes."""
    since = timezone.now() - LOCK_DURATION
    recent = list(FaceAttempt.objects.filter(user_id=user_id, created_at__gte=since)[:LOCK_AFTER_FAILURES])
    if len(recent) < LOCK_AFTER_FAILURES or any(a.success for a in recent):
        return False
    return recent[0].created_at - recent[-1].created_at <= FAILURE_WINDOW


class InternalFaceVerifyView(APIView):
    """POST /internal/users/<id>/face-verify/ : appelée par l'Auth Service, jamais par l'application.

    Répond toujours 200 avec {match, reason}. Le score n'est jamais renvoyé.
    """
    authentication_classes = []
    permission_classes = [HasInternalKey]
    parser_classes = [MultiPartParser]

    def post(self, request, user_id):
        s = CaptureSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        capture_bytes = s.validated_data['capture'].read()

        profile = Profile.objects.filter(user_id=user_id).first()
        # L'option reste explicite et facultative; une photo suffit pour la démonstration.
        if not (profile and profile.face_login_enabled and profile.photo):
            return Response({'match': False, 'reason': 'not_enabled'})
        if is_locked(user_id):
            return Response({'match': False, 'reason': 'locked'})

        try:
            result = get_engine().compare(
                capture_bytes, bytes(profile.photo), threshold=settings.FACE_MATCH_THRESHOLD)
        except FaceEngineError:
            return Response({'detail': 'Service de reconnaissance faciale indisponible.'}, status=503)

        if result.reason:
            # Pas de visage exploitable dans la capture : l'utilisateur recadre, ce n'est pas un échec.
            return Response({'match': False, 'reason': result.reason})

        FaceAttempt.objects.create(user_id=user_id, success=result.match, similarity=result.similarity)
        if result.match:
            return Response({'match': True, 'reason': ''})
        return Response({'match': False, 'reason': 'no_match'})
    
    
class InternalCardView(APIView):
    """GET /internal/users/<id>/card/ : nom, ville, note et présence d'une photo."""
    authentication_classes = []
    permission_classes = [HasInternalKey]

    def get(self, request, user_id):
        profile = Profile.objects.filter(user_id=user_id).first()
        if profile is None:
            return Response({'detail': 'Profil introuvable.'}, status=404)
        return Response(InternalCardSerializer(profile).data)


class InternalPhotoView(APIView):
    """GET /internal/users/<id>/photo/ : sert la photo au Booking Service.

    Le Booking Service décide qui peut la voir et pendant quelle période; ici on
    ne sert la photo qu'à un appel interne authentifié.
    """
    authentication_classes = []
    permission_classes = [HasInternalKey]

    def get(self, request, user_id):
        profile = Profile.objects.filter(user_id=user_id).first()
        if not profile or not profile.photo:
            return Response({'detail': 'Aucune photo.'}, status=404)
        response = HttpResponse(bytes(profile.photo), content_type=profile.photo_content_type)
        response['Cache-Control'] = 'private, no-store'
        return response


class InternalRatingView(APIView):
    """Incrémente la note d'un profil une fois par identifiant d'avis."""
    authentication_classes = []
    permission_classes = [HasInternalKey]

    def post(self, request, user_id):
        from rest_framework import serializers

        class RatingInputSerializer(serializers.Serializer):
            review_id = serializers.UUIDField()
            rating = serializers.IntegerField(min_value=1, max_value=5)

        serializer = RatingInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        review_id = serializer.validated_data['review_id']
        rating = serializer.validated_data['rating']
        with transaction.atomic():
            existing = RatingEvent.objects.filter(review_id=review_id).first()
            if existing:
                if str(existing.user_id) != str(user_id) or existing.rating != rating:
                    return Response({'detail': 'Identifiant d’avis déjà utilisé.'}, status=409)
                return Response({'updated': False, 'duplicate': True})
            profile, _ = Profile.objects.get_or_create(user_id=user_id)
            RatingEvent.objects.create(review_id=review_id, user_id=user_id, rating=rating)
            Profile.objects.filter(pk=profile.pk).update(
                rating_sum=F('rating_sum') + rating,
                rating_count=F('rating_count') + 1,
                updated_at=timezone.now(),
            )
        return Response({'updated': True})
