"""Détection et comparaison faciale du User Service.

Le flux suit les étapes de Simba KYC (normalisation, détection, alignement,
comparaison avec un score), avec des modèles exécutés localement via OpenCV.
Les poids SFace et YuNet sont téléchargés une fois depuis OpenCV Zoo puis
vérifiés par SHA-256. Aucun compte AWS ni appel cloud n'est nécessaire.
"""
import hashlib
import io
import os
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path


@dataclass
class PhotoCheck:
    ok: bool
    reason: str = ""          # "", no_face, multiple_faces, too_blurry, too_dark, invalid_image
    quality_score: float = 0.0


@dataclass
class MatchResult:
    match: bool
    similarity: float = 0.0   # 0 à 100
    reason: str = ""          # "", no_face, invalid_image


class FaceEngineError(Exception):
    """Le moteur local ou ses modèles ne sont pas disponibles."""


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


class LocalFaceEngine:
    """Vérification locale YuNet + SFace, sans identifiants cloud.

    Le selfie doit contenir un visage. Pour une photo de CNI complète, le plus
    grand visage détecté est aligné puis comparé à l'aide de SFace.
    """

    MODELS_DIR = Path(__file__).resolve().parent / "models"
    MODELS = {
        "yunet": {
            "filename": "face_detection_yunet_2023mar.onnx",
            "url": "https://media.githubusercontent.com/media/opencv/opencv_zoo/refs/heads/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
            "sha256": "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
        },
        "sface": {
            "filename": "face_recognition_sface_2021dec_int8.onnx",
            "url": "https://media.githubusercontent.com/media/opencv/opencv_zoo/refs/heads/main/models/face_recognition_sface/face_recognition_sface_2021dec_int8.onnx",
            "sha256": "2b0e941e6f16cc048c20aee0c8e31f569118f65d702914540f7bfdc14048d78a",
        },
    }

    def __init__(self, threshold=0.363, min_face_confidence=0.75):
        try:
            import cv2
            import numpy as np
        except ImportError as exc:
            raise FaceEngineError(
                "OpenCV manque dans le User Service. Réinstallez ses dépendances avec pip install -r requirements.txt."
            ) from exc

        self.cv2 = cv2
        self.np = np
        self.threshold = float(threshold)
        self.min_face_confidence = float(min_face_confidence)
        yunet_path = self._ensure_model("yunet")
        sface_path = self._ensure_model("sface")
        try:
            self.detector = cv2.FaceDetectorYN_create(
                str(yunet_path), "", (320, 320), self.min_face_confidence, 0.3, 5000
            )
            self.recognizer = cv2.FaceRecognizerSF_create(str(sface_path), "")
        except Exception as exc:
            raise FaceEngineError(
                "OpenCV ne peut pas charger les modèles faciaux locaux. Réinstallez opencv-contrib-python-headless."
            ) from exc

    @classmethod
    def _ensure_model(cls, model_name):
        spec = cls.MODELS[model_name]
        cls.MODELS_DIR.mkdir(parents=True, exist_ok=True)
        destination = cls.MODELS_DIR / spec["filename"]

        def valid_file(path):
            if not path.is_file():
                return False
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(block)
            return digest.hexdigest() == spec["sha256"]

        if valid_file(destination):
            return destination

        temporary_path = None
        try:
            request = urllib.request.Request(
                spec["url"], headers={"User-Agent": "CarPool local face verification"}
            )
            with urllib.request.urlopen(request, timeout=90) as response:
                with tempfile.NamedTemporaryFile(
                    mode="wb", dir=cls.MODELS_DIR, prefix=f".{model_name}-", delete=False
                ) as output:
                    temporary_path = Path(output.name)
                    digest = hashlib.sha256()
                    while True:
                        block = response.read(1024 * 1024)
                        if not block:
                            break
                        output.write(block)
                        digest.update(block)
            if digest.hexdigest() != spec["sha256"]:
                raise FaceEngineError(f"La vérification d'intégrité du modèle {model_name} a échoué.")
            os.replace(temporary_path, destination)
            return destination
        except FaceEngineError:
            raise
        except Exception as exc:
            raise FaceEngineError(
                f"Modèle facial local {model_name} indisponible. Vérifiez l'espace disque et la connexion Internet, puis réessayez."
            ) from exc
        finally:
            if temporary_path and temporary_path.exists():
                temporary_path.unlink(missing_ok=True)

    def _decode(self, image_bytes):
        from PIL import Image, ImageOps

        try:
            image = ImageOps.exif_transpose(Image.open(io.BytesIO(image_bytes))).convert("RGB")
            image.thumbnail((1600, 1600))
            rgb = self.np.asarray(image)
            return self.cv2.cvtColor(rgb, self.cv2.COLOR_RGB2BGR)
        except Exception:
            return None

    def _detect(self, image):
        height, width = image.shape[:2]
        try:
            self.detector.setInputSize((width, height))
            _, faces = self.detector.detect(image)
        except Exception as exc:
            raise FaceEngineError("La détection faciale locale a échoué.") from exc
        if faces is None:
            return []
        return [face for face in faces if float(face[14]) >= self.min_face_confidence]

    @staticmethod
    def _largest(faces):
        return max(faces, key=lambda face: float(face[2]) * float(face[3]))

    def check_photo(self, image_bytes):
        image = self._decode(image_bytes)
        if image is None:
            return PhotoCheck(False, "invalid_image")
        faces = self._detect(image)
        if not faces:
            return PhotoCheck(False, "no_face")
        if len(faces) > 1:
            return PhotoCheck(False, "multiple_faces")
        face = self._largest(faces)
        x, y, width, height = [int(round(v)) for v in face[:4]]
        x, y = max(0, x), max(0, y)
        crop = image[y:min(image.shape[0], y + height), x:min(image.shape[1], x + width)]
        if crop.size == 0:
            return PhotoCheck(False, "invalid_image")
        gray = self.cv2.cvtColor(crop, self.cv2.COLOR_BGR2GRAY)
        sharpness = float(self.cv2.Laplacian(gray, self.cv2.CV_64F).var())
        brightness = float(gray.mean())
        if sharpness < 12:
            return PhotoCheck(False, "too_blurry")
        if brightness < 18:
            return PhotoCheck(False, "too_dark")
        score = min(1.0, float(face[14]) * 0.7 + min(sharpness / 100, 1.0) * 0.2 + min(brightness / 255, 1.0) * 0.1)
        return PhotoCheck(True, quality_score=score)

    def compare(self, capture_bytes, reference_bytes, threshold=None):
        capture = self._decode(capture_bytes)
        reference = self._decode(reference_bytes)
        if capture is None or reference is None:
            return MatchResult(False, 0.0, "invalid_image")
        capture_faces = self._detect(capture)
        reference_faces = self._detect(reference)
        if not capture_faces or not reference_faces:
            return MatchResult(False, 0.0, "no_face")
        if len(capture_faces) > 1:
            return MatchResult(False, 0.0, "multiple_faces")
        capture_face = self._largest(capture_faces)
        reference_face = self._largest(reference_faces)
        try:
            capture_aligned = self.recognizer.alignCrop(capture, capture_face)
            reference_aligned = self.recognizer.alignCrop(reference, reference_face)
            capture_features = self.recognizer.feature(capture_aligned)
            reference_features = self.recognizer.feature(reference_aligned)
            cosine = float(self.recognizer.match(
                capture_features, reference_features, self.cv2.FaceRecognizerSF_FR_COSINE
            ))
        except Exception as exc:
            raise FaceEngineError("La comparaison faciale locale a échoué.") from exc
        cutoff = self.threshold if threshold is None else float(threshold)
        # Le score persisté conserve l'échelle 0–100 utilisée avant le moteur local.
        similarity = round(max(0.0, min(100.0, (cosine + 1.0) * 50.0)), 1)
        return MatchResult(cosine >= cutoff, similarity)


def get_engine():
    """Retourne le moteur local; le faux moteur reste réservé aux tests."""
    from django.conf import settings
    if settings.FACE_ENGINE == "local":
        return LocalFaceEngine(
            threshold=settings.FACE_MATCH_THRESHOLD,
            min_face_confidence=settings.LOCAL_FACE_MIN_CONFIDENCE,
        )
    if settings.FACE_ENGINE == "fake":
        return FakeFaceEngine()
    raise FaceEngineError("FACE_ENGINE doit être configuré sur local.")
