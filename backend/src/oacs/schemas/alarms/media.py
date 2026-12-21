import uuid

from pydantic import BaseModel

from oacs.models.alarms import MediaFile

MEDIA_URL = "/api/v1/media/{id}/content"


def media_url(media_id: uuid.UUID) -> str:
    return MEDIA_URL.format(id=media_id)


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
    # Streams the file, with Range support. Needs the session cookie, which the browser sends
    # for <video> and <img> on the same site.
    url: str

    @classmethod
    def build(cls, media: MediaFile) -> "MediaOut":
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
            url=media_url(media.id),
        )
