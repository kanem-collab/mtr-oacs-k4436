import uuid
from dataclasses import dataclass
from datetime import timedelta

from pydantic import BaseModel

from oacs.core.signed_links import LinkSigner
from oacs.models.alarms import MediaFile

MEDIA_URL = "/api/v1/media/{id}/content"


def media_subject(media_id: uuid.UUID) -> str:
    """What a link to this file is signed for."""
    return f"media:{media_id}"


@dataclass(frozen=True, slots=True)
class MediaLinks:
    """Makes the short-lived links in responses."""

    signer: LinkSigner
    lifetime: timedelta

    def url(self, media_id: uuid.UUID) -> str:
        query = self.signer.query(media_subject(media_id), self.lifetime)
        return f"{MEDIA_URL.format(id=media_id)}?{query}"


class MediaOut(BaseModel):
    id: uuid.UUID
    kind: str
    camera: str
    spectrum: str
    variant: str
    content_type: str
    size_bytes: int
    duration_ms: int | None
    width: int | None
    height: int | None
    # Streams the file, with Range support. Opens it for a few minutes without a session;
    # after that it needs the session cookie, or fetch the alarm again for a new link.
    url: str

    @classmethod
    def build(cls, media: MediaFile, links: MediaLinks) -> "MediaOut":
        return cls(
            id=media.id,
            kind=media.kind,
            camera=media.camera,
            spectrum=media.spectrum,
            variant=media.variant,
            content_type=media.content_type,
            size_bytes=media.size_bytes,
            duration_ms=media.duration_ms,
            width=media.width,
            height=media.height,
            url=links.url(media.id),
        )
