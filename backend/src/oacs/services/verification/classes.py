"""The class list [architecture §9.1]. Changing it makes a new version; the labels already made
keep their classes, and ``current_codes`` says what those are called now."""

import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass

from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from oacs.core.errors import AppError, ConflictError
from oacs.models.verification import AlarmClass, ClassList, ClassRemap
from oacs.services.audit.record import Actor, record_change

# Two people changing the list at once take turns.
_LOCK = text("SELECT pg_advisory_xact_lock(hashtext('oacs.class_lists'))")


class InvalidClassError(AppError):
    code = "invalid_class"


@dataclass(frozen=True, slots=True)
class NewClass:
    code: str
    name: str
    system: str
    class_group: str
    colour: str
    threshold: float
    # Classes of the current version this one takes over from. One with the same code always does.
    replaces: tuple[str, ...] = ()


async def active_list(session: AsyncSession) -> ClassList:
    query = select(ClassList).where(ClassList.is_active).options(selectinload(ClassList.classes))
    return (await session.execute(query)).scalar_one()


async def resolve_classes(session: AsyncSession, codes: Collection[str]) -> dict[str, AlarmClass]:
    """These classes of the active list, by code. Raises InvalidClassError if one is not in it."""
    wanted = set(codes)
    if not wanted:
        return {}
    query = (
        select(AlarmClass).join(ClassList).where(ClassList.is_active, AlarmClass.code.in_(wanted))
    )
    found = {c.code: c for c in await session.scalars(query)}
    if unknown := sorted(wanted - found.keys()):
        raise InvalidClassError(f"Not in the class list: {', '.join(unknown)}")
    return found


async def create_version(
    session: AsyncSession,
    actor: Actor,
    *,
    based_on: int,
    classes: Sequence[NewClass],
    retired: Collection[str] = (),
    note: str = "",
) -> ClassList:
    """Make a new version of the list and use it from now on.

    ``based_on`` is the version the caller started from. Every class of it must be kept, replaced
    or named in ``retired``, so none disappears by mistake.
    """
    await session.execute(_LOCK)
    old = await active_list(session)
    if old.version != based_on:
        raise ConflictError(
            f"The class list is now version {old.version}; start again from it",
            code="class_list_changed",
        )
    old_ids = {c.code: c.id for c in old.classes}
    codes = [c.code for c in classes]
    if len(set(codes)) != len(codes):
        raise InvalidClassError("A class code appears twice")
    replaced = {code for c in classes for code in c.replaces} | (old_ids.keys() & set(codes))
    gone = set(retired)
    if unknown := sorted((replaced | gone) - old_ids.keys()):
        raise InvalidClassError(f"Not in version {old.version}: {', '.join(unknown)}")
    if both := sorted(replaced & gone):
        raise InvalidClassError(f"Both kept or replaced, and retired: {', '.join(both)}")
    if missing := sorted(old_ids.keys() - replaced - gone):
        raise InvalidClassError(f"Keep, replace or retire: {', '.join(missing)}")

    await session.execute(update(ClassList).where(ClassList.id == old.id).values(is_active=False))
    new = ClassList(
        version=old.version + 1,
        note=note,
        is_active=True,
        created_by=actor.user_id,
        classes=[
            AlarmClass(
                code=c.code,
                name=c.name,
                system=c.system,
                class_group=c.class_group,
                colour=c.colour,
                threshold=c.threshold,
                position=position,
            )
            for position, c in enumerate(classes)
        ],
    )
    session.add(new)
    await session.flush()
    new_ids = {c.code: c.id for c in new.classes}
    session.add_all(
        ClassRemap(from_class_id=old_ids[source], to_class_id=new_ids[c.code])
        for c in classes
        for source in {*c.replaces, *({c.code} & old_ids.keys())}
    )
    await record_change(
        session,
        actor,
        "class_list.created",
        entity=("class_list", new.version),
        before={"version": old.version, "classes": [_summary(c) for c in old.classes]},
        after={
            "version": new.version,
            "classes": [_summary(c) for c in new.classes],
            "replaces": {c.code: list(c.replaces) for c in classes if c.replaces},
            "retired": sorted(gone),
            "note": note,
        },
    )
    return new


async def current_codes(
    session: AsyncSession, class_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, list[str]]:
    """What each class, of any version, is in the active list: usually one code, more after a
    split, none once retired."""
    result: dict[uuid.UUID, set[str]] = {class_id: set() for class_id in class_ids}
    # (the class asked about, the class it has become so far)
    step = {(class_id, class_id) for class_id in result}
    while step:
        now = {class_id for _, class_id in step}
        active = {
            class_id: code
            for class_id, code in await session.execute(
                select(AlarmClass.id, AlarmClass.code)
                .join(ClassList)
                .where(ClassList.is_active, AlarmClass.id.in_(now))
            )
        }
        following: dict[uuid.UUID, list[uuid.UUID]] = {}
        for source, target in await session.execute(
            select(ClassRemap.from_class_id, ClassRemap.to_class_id).where(
                ClassRemap.from_class_id.in_(now - active.keys())
            )
        ):
            following.setdefault(source, []).append(target)
        for asked, class_id in step:
            if class_id in active:
                result[asked].add(active[class_id])
        step = {(asked, target) for asked, c in step for target in following.get(c, [])}
    return {class_id: sorted(codes) for class_id, codes in result.items()}


def _summary(c: AlarmClass) -> dict[str, object]:
    return {
        "code": c.code,
        "name": c.name,
        "system": c.system,
        "group": c.class_group,
        "colour": c.colour,
        "threshold": c.threshold,
    }
