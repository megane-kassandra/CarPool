"""Moteur de reconnaissance faciale du User Service.

Repris de Simba-KYC (app/infrastructure/external/aws_liveness.py), réduit à
ce dont CarPool a besoin :
  - check_photo : la photo contient-elle UN visage net ?  (inscription, remplacement)
  - compare     : deux visages correspondent-ils ? (connexion, vérification CNI/permis)

Deux moteurs, choisis par le réglage FACE_ENGINE :
  - "fake" : sans réseau, pour les tests et la démo ;
  - "aws"  : AWS Rekognition (clés AWS nécessaires).
"""
import io
from dataclasses import dataclass


@dataclass
class PhotoCheck:
    ok: bool
    reason: str = ""          # "", no_face, multiple_faces, too_blurry, too_dark, invalid_image


@dataclass
class MatchResult:
    match: bool
    similarity: float = 0.0   # 0 à 100
    reason: str = ""          # "", no_face, invalid_image


class FaceEngineError(Exception):
    """Le moteur est injoignable (réseau, clés AWS...)."""


class FakeFaceEngine:
    """Moteur de test : une « image » est un texte FACE:<nom>.

    FACE:alice et FACE:alice se correspondent, FACE:alice et FACE:bob non.
    FACE:alice+bob simule une photo avec deux visages, FACE:flou une photo floue.
    """

    def check_photo(self, image_bytes):
        if not image_bytes.startswith(b"FACE:"):
            return PhotoCheck(False, "no_face")
        name = image_bytes[5:].decode(errors="ignore")
        if "+" in name:
            return PhotoCheck(False, "multiple_faces")
        if name == "flou":
            return PhotoCheck(False, "too_blurry")
        return PhotoCheck(True)

    def compare(self, capture_bytes, reference_bytes, threshold=None):
        for data in (capture_bytes, reference_bytes):
            if not data.startswith(b"FACE:"):
                return MatchResult(False, 0.0, "no_face")
        same = capture_bytes == reference_bytes
        return MatchResult(same, 99.0 if same else 10.0)


class AwsFaceEngine:
    """AWS Rekognition, comme dans Simba-KYC (detect_faces + compare_faces)."""

    def __init__(self, region, access_key=None, secret_key=None,
                 threshold=90.0, min_sharpness=40.0, min_brightness=30.0):
        import boto3
        from botocore.config import Config

        kwargs = {
            "region_name": region,
            "config": Config(connect_timeout=10, read_timeout=30,
                             retries={"max_attempts": 3, "mode": "standard"}),
        }
        if access_key and secret_key:
            kwargs["aws_access_key_id"] = access_key
            kwargs["aws_secret_access_key"] = secret_key
        self.client = boto3.client("rekognition", **kwargs)
        self.threshold = threshold
        self.min_sharpness = min_sharpness
        self.min_brightness = min_brightness

    @staticmethod
    def _prepare(image_bytes, max_dim=1280):
        """Recode en JPEG réduit (comme _prepare_image_bytes de Simba-KYC)."""
        from PIL import Image, ImageOps
        img = Image.open(io.BytesIO(image_bytes))
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail((max_dim, max_dim))
        out = io.BytesIO()
        img.save(out, format="JPEG", quality=85)
        return out.getvalue()

    def _detect(self, image_bytes):
        try:
            return self.client.detect_faces(
                Image={"Bytes": image_bytes}, Attributes=["ALL"]
            ).get("FaceDetails", [])
        except Exception as exc:
            raise FaceEngineError(str(exc)) from exc

    def check_photo(self, image_bytes):
        try:
            data = self._prepare(image_bytes)
        except Exception:
            return PhotoCheck(False, "invalid_image")
        faces = self._detect(data)
        if not faces:
            return PhotoCheck(False, "no_face")
        if len(faces) > 1:
            return PhotoCheck(False, "multiple_faces")
        quality = faces[0].get("Quality", {})
        if quality.get("Sharpness", 100) < self.min_sharpness:
            return PhotoCheck(False, "too_blurry")
        if quality.get("Brightness", 100) < self.min_brightness:
            return PhotoCheck(False, "too_dark")
        return PhotoCheck(True)

    def compare(self, capture_bytes, reference_bytes, threshold=None):
        threshold = threshold or self.threshold
        try:
            source = self._prepare(capture_bytes)
            target = self._prepare(reference_bytes)
        except Exception:
            return MatchResult(False, 0.0, "invalid_image")
        if len(self._detect(source)) != 1:
            return MatchResult(False, 0.0, "no_face")
        try:
            resp = self.client.compare_faces(
                SourceImage={"Bytes": source},
                TargetImage={"Bytes": target},
                SimilarityThreshold=threshold,
            )
        except Exception as exc:
            raise FaceEngineError(str(exc)) from exc
        matches = resp.get("FaceMatches", [])
        if not matches:
            return MatchResult(False, 0.0)
        best = max(m["Similarity"] for m in matches)
        return MatchResult(best >= threshold, round(best, 1))


def get_engine():
    """Choisit le moteur selon les réglages Django."""
    from django.conf import settings
    if settings.FACE_ENGINE == "aws":
        return AwsFaceEngine(
            region=settings.AWS_REGION,
            access_key=settings.AWS_ACCESS_KEY_ID or None,
            secret_key=settings.AWS_SECRET_ACCESS_KEY or None,
            threshold=settings.FACE_MATCH_THRESHOLD,
        )
    return FakeFaceEngine()