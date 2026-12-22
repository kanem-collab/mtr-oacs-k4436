"""Choosing verified alarms for training [architecture §7.1].

An administrator sees how many verified alarms each class has, and decides per alarm: send it to
Label Studio for boxes (training), keep it for testing, hold it until there are similar ones, or
skip it. Training and test are final, so no alarm is ever in both sets.
"""

import contextlib
import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import timedelta
from xml.sax.saxutils import quoteattr

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from oacs.core.errors import AppError
from oacs.core.signed_links import LinkSigner
from oacs.models.alarms import Alarm, MediaFile
from oacs.models.training import TrainingPick, TrainingTask
from oacs.models.verification import AlarmClass, Label
from oacs.schemas.alarms.media import MediaLinks
from oacs.services.alarms.operating_day import HONG_KONG
from oacs.services.alarms.queries import get_alarms
from oacs.services.audit.record import Actor, record_change
from oacs.services.training.label_studio import LabelStudio, LabelStudioError
from oacs.services.verification.classes import active_list, current_codes
from oacs.services.verification.reviews import current_label, current_labels
from oacs.services.verification.status import lock_alarm

# Kodifly's rule for each class: about 25 examples to learn from and 5 to test with.
TARGETS = {"training": 25, "test": 5}
# The row for verified false alarms with no class: frames with nothing to box.
FALSE_ALARM = "false_alarm"
VERIFIED = ("verified", "follow_up", "closed")
FINAL = ("training", "test")
INSTRUCTIONS = (
    "Draw a box around each class you see, on the frames where it shows. "
    "If there is nothing of any class, submit with no box."
)


@dataclass(frozen=True, slots=True)
class Sender:
    """What sending to Label Studio needs besides the database."""

    label_studio: LabelStudio
    project_title: str
    signer: LinkSigner
    # Label Studio keeps the link in its task, so it must last until someone draws the boxes.
    link_lifetime: timedelta
    # Where the browser that opens the task reaches this API, such as http://localhost:8000.
    media_base: str


@dataclass(slots=True)
class Outcome:
    done: list[uuid.UUID] = field(default_factory=list)
    failed: list[tuple[uuid.UUID, str]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class Verified:
    label: Label
    codes: frozenset[str]  # its classes in the class list in use


async def verified_labels(session: AsyncSession) -> dict[uuid.UUID, Verified]:
    """The current label of each verified alarm, by alarm, with its classes as they are now."""
    labels = await current_labels(session)
    alarms = {a.id: a for a in await get_alarms(session, [x.alarm_id for x in labels])}
    labels = [
        x
        for x in labels
        if x.alarm_id in alarms
        and alarms[x.alarm_id].verification_status in VERIFIED
        and x.verdict != "uncertain"
    ]
    now = await current_codes(session, {c.class_id for x in labels for c in x.classes})
    return {
        x.alarm_id: Verified(x, frozenset(code for c in x.classes for code in now[c.class_id]))
        for x in labels
    }


def in_group(verified: Verified, group: str) -> bool:
    if group == FALSE_ALARM:
        return verified.label.verdict == "false_alarm" and not verified.codes
    return group in verified.codes


async def picks_of(
    session: AsyncSession, alarm_ids: Sequence[uuid.UUID]
) -> dict[uuid.UUID, TrainingPick]:
    query = (
        select(TrainingPick)
        .where(TrainingPick.alarm_id.in_(alarm_ids))
        .options(selectinload(TrainingPick.tasks))
    )
    return {p.alarm_id: p for p in await session.scalars(query)}


def boxed(pick: TrainingPick) -> bool:
    """Whether every camera sent has a submitted annotation."""
    return bool(pick.tasks) and all(t.result is not None for t in pick.tasks)


@dataclass(frozen=True, slots=True)
class CoverageRow:
    group: str
    name: str
    colour: str | None
    verified: int
    counts: dict[str, int]  # by purpose
    boxed: int


async def coverage(session: AsyncSession) -> list[CoverageRow]:
    """For each class, and for false alarms with no class: how many verified alarms there are,
    and what has been decided about them."""
    verified = await verified_labels(session)
    picks = await picks_of(session, list(verified))
    classes = (await active_list(session)).classes
    groups: list[tuple[str, str, str | None]] = [(c.code, c.name, c.colour) for c in classes]
    groups.append((FALSE_ALARM, "False alarm, no class", None))
    rows = []
    for group, name, colour in groups:
        members = [a for a, v in verified.items() if in_group(v, group)]
        counts = Counter(picks[a].purpose for a in members if a in picks)
        rows.append(
            CoverageRow(
                group=group,
                name=name,
                colour=colour,
                verified=len(members),
                counts={p: counts[p] for p in ("training", "test", "hold", "skip")},
                boxed=sum(1 for a in members if a in picks and boxed(picks[a])),
            )
        )
    return rows


@dataclass(frozen=True, slots=True)
class Candidate:
    alarm: Alarm
    verified: Verified
    pick: TrainingPick | None


async def candidates(session: AsyncSession, group: str) -> list[Candidate]:
    """The verified alarms of a class (or false alarms with no class), newest first."""
    if group != FALSE_ALARM and group not in {c.code for c in (await active_list(session)).classes}:
        raise AppError(f"No class {group!r} in the class list", code="invalid_class")
    verified = {a: v for a, v in (await verified_labels(session)).items() if in_group(v, group)}
    alarms = await get_alarms(session, list(verified))
    picks = await picks_of(session, list(verified))
    return [Candidate(a, verified[a.id], picks.get(a.id)) for a in alarms]


def label_config(classes: Sequence[AlarmClass]) -> str:
    """The project's labelling screen: the video, a box tool, and the classes in use."""
    labels = "\n".join(
        f"    <Label value={quoteattr(c.name)} background={quoteattr(c.colour)}/>" for c in classes
    )
    return f"""<View>
  <Header value={quoteattr(INSTRUCTIONS)}/>
  <Text name="alarm" value="$alarm"/>
  <Text name="verified" value="$verified"/>
  <Text name="arcs" value="$arcs"/>
  <Video name="video" value="$video" framerate="$fps"/>
  <Labels name="class" toName="video">
{labels}
  </Labels>
  <VideoRectangle name="box" toName="video"/>
</View>"""


def _video(alarm: Alarm, camera: str) -> MediaFile | None:
    files = [m for m in alarm.media if m.kind == "video" and m.camera == camera]
    # The browser copy, where there is one, plays in every browser.
    return next((m for m in files if m.variant == "browser"), files[0] if files else None)


def _task_data(alarm: Alarm, label: Label, camera: str, video_url: str) -> dict[str, object]:
    classes = sorted((c.alarm_class for c in label.classes), key=lambda c: c.position)
    verdict = "True alarm" if label.verdict == "true_alarm" else "False alarm"
    arcs = [
        f"{s.start_ms / 1000:.2f} to {s.end_ms / 1000:.2f} s"
        for s in label.segments
        if s.camera == camera
    ]
    place = alarm.fault_section or ""
    return {
        "video": video_url,
        "fps": 25,
        "alarm": f"Alarm {alarm.source_alarm_id} · {camera} camera · "
        f"{alarm.occurred_at.astimezone(HONG_KONG):%d %b %Y %H:%M} · {place}".rstrip(" ·"),
        "verified": f"Verified: {verdict}"
        + (f" — {', '.join(c.name for c in classes)}" if classes else ""),
        "arcs": f"Arcs marked on this camera: {', '.join(arcs)}"
        if arcs
        else "No arc marked on this camera",
        "oacs_alarm_id": str(alarm.id),
        "camera": camera,
    }


async def decide(
    session: AsyncSession,
    actor: Actor,
    sender: Sender,
    alarm_ids: Sequence[uuid.UUID],
    purpose: str,
    cameras: Sequence[str],
) -> Outcome:
    """Record one decision for each of these alarms. ``purpose`` "clear" undoes a hold or skip.

    Each alarm succeeds or fails by itself. One sent for training gets a Label Studio task per
    camera; if any cannot be made, none is kept and nothing is recorded for that alarm.
    """
    outcome = Outcome()
    project: int | None = None
    for alarm_id in dict.fromkeys(alarm_ids):
        try:
            async with session.begin_nested():
                if purpose == "training" and project is None:
                    project = await sender.label_studio.ensure_project(
                        sender.project_title, label_config((await active_list(session)).classes)
                    )
                await _decide_one(session, actor, sender, alarm_id, purpose, cameras, project)
            outcome.done.append(alarm_id)
        except AppError as error:
            outcome.failed.append((alarm_id, error.message))
    return outcome


async def _decide_one(
    session: AsyncSession,
    actor: Actor,
    sender: Sender,
    alarm_id: uuid.UUID,
    purpose: str,
    cameras: Sequence[str],
    project: int | None,
) -> None:
    alarm = await lock_alarm(session, alarm_id)  # two administrators take turns
    label = await current_label(session, alarm_id)
    if alarm.verification_status not in VERIFIED or label is None or label.verdict == "uncertain":
        raise AppError("Not verified yet", code="not_verified")
    pick = (await picks_of(session, [alarm_id])).get(alarm_id)
    before = pick.purpose if pick else None
    if pick and pick.purpose in FINAL:
        raise AppError(
            "Already sent for training" if pick.purpose == "training" else "Kept for testing",
            code="decided",
        )
    if purpose == "clear":
        if pick:
            await session.delete(pick)
    else:
        if actor.user_id is None:
            raise AppError("Only a person decides about training data", code="not_a_person")
        tasks = []
        if purpose == "training":
            if project is None:
                raise LabelStudioError("No Label Studio project to send to")
            tasks = await _send(
                sender, project, (await get_alarms(session, [alarm_id]))[0], label, cameras
            )
        if pick is None:
            pick = TrainingPick(
                alarm_id=alarm_id, label_id=label.id, purpose=purpose, decided_by=actor.user_id
            )
            session.add(pick)
        else:
            pick.purpose, pick.label_id, pick.decided_by = purpose, label.id, actor.user_id
        pick.tasks.extend(tasks)
    await session.flush()
    await record_change(
        session,
        actor,
        "training.decided",
        entity=("alarm", alarm_id),
        before={"purpose": before},
        after={
            "purpose": None if purpose == "clear" else purpose,
            "label_id": label.id,
            "tasks": {t.camera: t.task_id for t in pick.tasks}
            if pick and purpose == "training"
            else {},
        },
    )


async def _send(
    sender: Sender, project: int, alarm: Alarm, label: Label, cameras: Sequence[str]
) -> list[TrainingTask]:
    if not sender.media_base:
        raise AppError(
            "Set OACS_LABEL_STUDIO_MEDIA_BASE to the address at which Label Studio's users "
            "reach this API",
            code="label_studio_error",
        )
    found = {camera: _video(alarm, camera) for camera in dict.fromkeys(cameras)}
    if missing := [c for c, v in found.items() if v is None]:
        raise AppError(f"No {' or '.join(missing)} camera video", code="no_video")
    videos = {c: v for c, v in found.items() if v is not None}
    links = MediaLinks(sender.signer, sender.link_lifetime)
    made: list[TrainingTask] = []
    try:
        for camera, video in videos.items():
            url = sender.media_base.rstrip("/") + links.url(video.id)
            task_id = await sender.label_studio.create_task(
                project, _task_data(alarm, label, camera, url)
            )
            made.append(
                TrainingTask(media_id=video.id, camera=camera, project_id=project, task_id=task_id)
            )
    except LabelStudioError:
        for task in made:  # best effort: an orphan task only wastes a row in Label Studio
            with contextlib.suppress(LabelStudioError):
                await sender.label_studio.delete_task(task.task_id)
        raise
    return made


async def refresh(session: AsyncSession, label_studio: LabelStudio) -> int:
    """Read the boxes submitted in Label Studio. Returns how many tasks changed."""
    tasks = list(await session.scalars(select(TrainingTask)))
    changed = 0
    for project in {t.project_id for t in tasks}:
        found = await label_studio.annotations(project)
        for task in (t for t in tasks if t.project_id == project and t.task_id in found):
            annotation = found[task.task_id]
            if (task.result, task.annotated_by, task.annotated_at) != (
                annotation.result,
                annotation.by,
                annotation.at,
            ):
                task.result, task.annotated_by, task.annotated_at = (
                    annotation.result,
                    annotation.by,
                    annotation.at,
                )
                changed += 1
    return changed
