"""Comparaison faciale du selfie avec le portrait du recto de la CNI."""

from dataclasses import dataclass

from django.conf import settings

from .face_engine import FaceEngineError, get_engine


@dataclass
class IdentityResult:
    status: str
    similarity: float
    reason: str = ""


class IdentityVerificationUnavailable(Exception):
    """Le moteur de comparaison n'est pas configuré ou joignable."""


def verify_identity(*, selfie, document_front):
    """Compare uniquement les visages présents dans les deux images fournies."""
    try:
        engine = get_engine()
        comparison = engine.compare(
            selfie,
            document_front,
            threshold=settings.DOCUMENT_MATCH_THRESHOLD,
        )
    except FaceEngineError as exc:
        raise IdentityVerificationUnavailable(
            str(exc) or "Le moteur de comparaison faciale est indisponible."
        ) from exc

    if comparison.reason:
        return IdentityResult("REJECTED", comparison.similarity, comparison.reason)
    if not comparison.match:
        return IdentityResult("REJECTED", comparison.similarity, "document_mismatch")
    return IdentityResult("VERIFIED", comparison.similarity)
