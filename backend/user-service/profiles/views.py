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
    'no_face': "Aucun visage détecté sur la photo.",
    'multiple_faces': "La photo doit montrer une seule personne.",
    'too_blurry': "La photo est trop floue.",
    'too_dark': "La photo est trop sombre.",
    'invalid_image': "Le fichier n'est pas une image valide.",
}


class MyPhotoView(APIView):
    """GET : je relis MA photo. PUT : j'envoie une photo + mon document pour la faire vérifier."""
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
        photo_bytes = photo.read()
        document_bytes = s.validated_data['document'].read()

        engine = get_engine()
        try:
            check = engine.check_photo(photo_bytes)
            if not check.ok:
                return Response(
                    {'code': check.reason, 'detail': PHOTO_ERRORS.get(check.reason, 'Photo refusée.')},
                    status=400)
            result = engine.compare(photo_bytes, document_bytes,
                                    threshold=settings.DOCUMENT_MATCH_THRESHOLD)
        except FaceEngineError:
            return Response({'detail': 'Service de reconnaissance faciale indisponible.'}, status=503)

        if result.reason:
            return Response({'code': 'document_unreadable',
                             'detail': "Le visage n'a pas pu être lu sur le document."}, status=400)

        account_type = (request.auth or {}).get('account_type', 'INDIVIDUAL')
        profile, _ = Profile.objects.get_or_create(
            user_id=request.user.id, defaults={'account_type': account_type})
        had_photo = bool(profile.photo)

        if result.match:
            new_status = Profile.VERIF_VERIFIED
        elif result.similarity >= settings.DOCUMENT_REVIEW_THRESHOLD and not had_photo:
            # Doute (vieille CNI, mauvaise lumière) : l'administrateur tranchera à la main.
            new_status = Profile.VERIF_REVIEW
        else:
            # Refusée. Si une photo vérifiée existe déjà, elle reste en place et son statut ne change pas.
            if not had_photo:
                profile.verification_status = Profile.VERIF_REJECTED
                profile.save(update_fields=['verification_status', 'updated_at'])
            return Response({'code': 'document_mismatch',
                             'detail': 'La photo ne correspond pas au visage du document.'}, status=422)

        now = timezone.now()
        profile.photo = photo_bytes
        profile.photo_content_type = photo.content_type
        profile.photo_updated_at = now
        profile.verification_status = new_status
        profile.verification_score = result.similarity
        profile.verified_at = now if new_status == Profile.VERIF_VERIFIED else None
        profile.save()
        code = 200 if new_status == Profile.VERIF_VERIFIED else 202
        return Response({'verification_status': new_status}, status=code)
    
    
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
        if not profile or not profile.photo or not profile.is_verified:
            return Response({'detail': 'Une photo 4x4 vérifiée est nécessaire.'}, status=409)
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
        # Compte inconnu, option désactivée ou photo non vérifiée : même réponse, on ne révèle rien de plus.
        if not (profile and profile.face_login_enabled and profile.photo and profile.is_verified):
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
    """GET /internal/users/<id>/card/ : nom, ville, note et présence d'une photo vérifiée."""
    authentication_classes = []
    permission_classes = [HasInternalKey]

    def get(self, request, user_id):
        profile = Profile.objects.filter(user_id=user_id).first()
        if profile is None:
            return Response({'detail': 'Profil introuvable.'}, status=404)
        return Response(InternalCardSerializer(profile).data)


class InternalPhotoView(APIView):
    """GET /internal/users/<id>/photo/ : la photo 4x4, seulement si elle est vérifiée.

    Le Booking Service décide QUI peut la voir et JUSQU'À QUAND ; ici on ne sert que la photo.
    """
    authentication_classes = []
    permission_classes = [HasInternalKey]

    def get(self, request, user_id):
        profile = Profile.objects.filter(user_id=user_id).first()
        if not profile or not profile.photo or not profile.is_verified:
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
