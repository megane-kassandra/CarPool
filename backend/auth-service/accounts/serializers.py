import re

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer


User = get_user_model()

# Format international final : + suivi de 8 à 15 chiffres (norme E.164)
PHONE_REGEX = re.compile(r"^\+\d{8,15}$")


def normalize_phone(raw):
    """
    Nettoie un numéro de téléphone :
      - retire espaces, points, tirets, parenthèses ;
      - '00237...' devient '+237...' ;
      - un numéro camerounais local à 9 chiffres (6xxxxxxxx ou 2xxxxxxxx)
        reçoit le préfixe +237.
    """
    value = re.sub(r"[\s.\-()]", "", raw or "")

    if value.startswith("00"):
        value = "+" + value[2:]

    if re.fullmatch(r"[62]\d{8}", value):
        value = "+237" + value

    return value


class RegisterSerializer(serializers.ModelSerializer):

    password = serializers.CharField(
        write_only=True,
        min_length=8
    )

    password_confirm = serializers.CharField(
        write_only=True
    )

    account_type = serializers.ChoiceField(
        choices=User.AccountType.choices
    )
    individual_role = serializers.ChoiceField(
        choices=User.IndividualRole.choices,
        required=False,
        allow_null=True,
    )

    class Meta:
        model = User

        fields = [
            "id",
            "phone_number",
            "account_type",
            "individual_role",
            "password",
            "password_confirm",
        ]

        read_only_fields = ["id"]

        # On gère nous-mêmes l'unicité (message en français ci-dessous)
        extra_kwargs = {"phone_number": {"validators": []}}

    def validate_phone_number(self, value):

        value = normalize_phone(value)

        if not PHONE_REGEX.fullmatch(value):
            raise serializers.ValidationError(
                "Numéro invalide. Exemple : +237699001122 ou 699001122."
            )

        if User.objects.filter(phone_number=value).exists():
            raise serializers.ValidationError(
                "Ce numéro de téléphone possède déjà un compte."
            )

        return value

    def validate_password(self, value):

        # Applique AUTH_PASSWORD_VALIDATORS (mot de passe courant, 100 % chiffres...)
        validate_password(value)

        return value

    def validate(self, attrs):

        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError({
                "password_confirm": "Les mots de passe ne correspondent pas."
            })

        if attrs["account_type"] == User.AccountType.INDIVIDUAL:
            if not attrs.get("individual_role"):
                raise serializers.ValidationError({
                    "individual_role": "Choisissez le parcours Passager ou Conducteur."
                })
        else:
            attrs["individual_role"] = None

        return attrs

    def create(self, validated_data):

        validated_data.pop("password_confirm")

        password = validated_data.pop("password")

        return User.objects.create_user(
            password=password,
            **validated_data
        )


class CarPoolTokenObtainPairSerializer(TokenObtainPairSerializer):

    @classmethod
    def get_token(cls, user):

        token = super().get_token(user)

        token["account_type"] = user.account_type
        token["individual_role"] = user.individual_role
        token["phone_verified"] = user.phone_verified

        return token

    def validate(self, attrs):

        # Même normalisation qu'à l'inscription : "699 00 11 22" == "+237699001122"
        attrs["phone_number"] = normalize_phone(attrs.get("phone_number"))

        data = super().validate(attrs)

        data["user"] = {
            "id": str(self.user.id),
            "phone_number": self.user.phone_number,
            "account_type": self.user.account_type,
            "individual_role": self.user.individual_role,
            "phone_verified": self.user.phone_verified,
        }

        return data
    
    
MAX_CAPTURE_SIZE = 5 * 1024 * 1024  # 5 Mo


class FaceLoginSerializer(serializers.Serializer):
    phone_number = serializers.CharField()
    capture = serializers.FileField()

    def validate_phone_number(self, value):
        return normalize_phone(value)

    def validate_capture(self, f):
        if f.size > MAX_CAPTURE_SIZE:
            raise serializers.ValidationError("Image trop lourde (5 Mo maximum).")
        if f.content_type not in ("image/jpeg", "image/png"):
            raise serializers.ValidationError("Format accepté : JPEG ou PNG.")
        return f
