from rest_framework import serializers

from .models import Profile


class MyProfileSerializer(serializers.ModelSerializer):
    """Ce que l'utilisateur voit de LUI-MÊME. Seuls 4 champs sont modifiables."""
    display_name = serializers.CharField(read_only=True)
    rating_average = serializers.FloatField(read_only=True)
    has_photo = serializers.SerializerMethodField()

    class Meta:
        model = Profile
        fields = [
            'user_id', 'account_type', 'first_name', 'last_name', 'city', 'bio',
            'display_name', 'rating_average', 'rating_count',
            'verification_status', 'face_login_enabled', 'has_photo',
        ]
        read_only_fields = [
            'user_id', 'account_type', 'rating_count',
            'verification_status', 'face_login_enabled',
        ]

    def get_has_photo(self, obj):
        return bool(obj.photo)


class PublicProfileSerializer(serializers.ModelSerializer):
    """Ce que les AUTRES voient : jamais le statut de vérification ni les réglages."""
    display_name = serializers.CharField(read_only=True)
    rating_average = serializers.FloatField(read_only=True)

    class Meta:
        model = Profile
        fields = ['user_id', 'display_name', 'city', 'bio', 'rating_average', 'rating_count']
        
        
ALLOWED_IMAGE_TYPES = ('image/jpeg', 'image/png')
MAX_IMAGE_SIZE = 5 * 1024 * 1024  # 5 Mo


def _check_image(f):
    if f.size > MAX_IMAGE_SIZE:
        raise serializers.ValidationError('Image trop lourde (5 Mo maximum).')
    if f.content_type not in ALLOWED_IMAGE_TYPES:
        raise serializers.ValidationError('Format accepté : JPEG ou PNG.')
    return f


class PhotoUploadSerializer(serializers.Serializer):
    """La photo de profil + l'image du document (CNI, ou permis pour un conducteur)."""
    photo = serializers.FileField()
    document = serializers.FileField()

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
        return bool(obj.photo) and obj.is_verified
