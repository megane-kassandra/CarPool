from rest_framework import serializers

from .models import Profile


class MyProfileSerializer(serializers.ModelSerializer):
    """Ce que l'utilisateur voit de LUI-MÊME. Seuls 4 champs sont modifiables."""
    display_name = serializers.CharField(read_only=True)
    rating_average = serializers.FloatField(read_only=True)
    has_photo = serializers.SerializerMethodField()
    has_identity_document = serializers.SerializerMethodField()

    class Meta:
        model = Profile
        fields = [
            'user_id', 'account_type', 'first_name', 'last_name', 'city', 'bio',
            'display_name', 'rating_average', 'rating_count',
            'verification_status', 'face_login_enabled', 'has_photo', 'has_identity_document',
        ]
        read_only_fields = [
            'user_id', 'account_type', 'rating_count',
            'verification_status', 'face_login_enabled',
        ]

    def get_has_photo(self, obj):
        return bool(obj.photo)

    def get_has_identity_document(self, obj):
        return bool(obj.identity_document)


class PublicProfileSerializer(serializers.ModelSerializer):
    """Ce que les AUTRES voient : jamais le statut de vérification ni les réglages."""
    display_name = serializers.CharField(read_only=True)
    rating_average = serializers.FloatField(read_only=True)

    class Meta:
        model = Profile
        fields = ['user_id', 'display_name', 'city', 'bio', 'rating_average', 'rating_count']
        
        
ALLOWED_IMAGE_TYPES = ('image/jpeg', 'image/png', 'image/webp')
MAX_IMAGE_SIZE = 10 * 1024 * 1024  # 10 Mo


def _check_image(f):
    if f.size > MAX_IMAGE_SIZE:
        raise serializers.ValidationError('Image trop lourde (10 Mo maximum).')
    if f.content_type not in ALLOWED_IMAGE_TYPES:
        raise serializers.ValidationError('Formats acceptés : JPEG, PNG ou WebP.')
    return f


class PhotoUploadSerializer(serializers.Serializer):
    """Selfie et CNI recto nécessaires à la comparaison faciale."""
    photo = serializers.FileField()
    document = serializers.FileField(allow_empty_file=False)

    def validate_photo(self, f):
        return _check_image(f)

    def validate_document(self, f):
        return _check_image(f)

class FaceLoginSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()
    consent = serializers.BooleanField(required=False, default=False)


class CaptureSerializer(serializers.Serializer):
    """Une image prise par la caméra au moment de la connexion."""
    capture = serializers.FileField()

    def validate_capture(self, f):
        return _check_image(f)
    
class InternalCardSerializer(PublicProfileSerializer):
    """Ce que le Booking Service demande pour afficher l'autre participant d'une réservation."""
    has_photo = serializers.SerializerMethodField()
    is_verified = serializers.BooleanField(read_only=True)

    class Meta(PublicProfileSerializer.Meta):
        fields = PublicProfileSerializer.Meta.fields + ['has_photo', 'is_verified']

    def get_has_photo(self, obj):
        return bool(obj.photo)
