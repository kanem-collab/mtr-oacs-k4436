"""Command-line tools for operators of the OACS backend.

    oacs create-user --username jdoe --display-name "Jane Doe" [--email ...]
                     [--role admin]
    oacs grant-role --username jdoe --role superadmin
    oacs revoke-role --username jdoe --role superadmin
    oacs set-lines --username jdoe --lines tml tcl
    oacs seed-alarms [--catalog PATH | --dummy N] [--reset] [--seed N]
    oacs set-line --code erl [--name "East Rail Line"] [--opms-line erl] [--trains T5]
                  [--cutoff 01:00] [--right-camera infrared]
    oacs import-chainages --line tml --file mapping.xlsx --stations mtr_lines_and_stations.csv
    oacs import-equipment --line tml --file mapping.xlsx
    oacs opms-ingest --line tml --from 2026-12-15 --to 2026-12-15 [--no-media]
                     [--limit 3] [--workers 8]
    oacs opms-collect --line tml --day 2026-12-15
    oacs opms-media --line tml --from 2026-12-15 --to 2026-12-21 [--limit 50]
                    [--workers 8]
    oacs demo sync-queue | clear-queue | validate-detections

The demo commands work on the demo files under OACS_DEMO_REPO_ROOT (default: the repository
root, when run from backend/), as the web app does.

The password is asked for twice at the terminal, or read from standard input with
``--password-stdin`` for scripts. It is never taken as an argument, where it would show in the
shell history and the process list. There is no default account: this is how the first one
is made.
"""

import argparse
import asyncio
import getpass
import sys
from collections.abc import Awaitable, Callable, Sequence
from datetime import date, time, timedelta
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from oacs.core.db import create_session_factory, session_scope
from oacs.core.errors import AppError, NotFoundError
from oacs.models.alarms._common import SPECTRUMS
from oacs.models.auth import User
from oacs.services.alarms.lines import set_line
from oacs.services.alarms.location import import_chainages, import_equipment
from oacs.services.alarms.seed import (
    SeedResult,
    delete_demo_alarms,
    seed_dummy,
    seed_from_catalog,
)
from oacs.services.auth.lines import set_user_lines
from oacs.services.auth.roles import grant_role, revoke_role
from oacs.services.auth.users import create_user, get_by_username
from oacs.services.demo import commands as demo_commands
from oacs.services.demo.paths import DemoPaths
from oacs.services.demo.store import DemoStore
from oacs.services.opms.client import OpmsClient
from oacs.services.opms.collection import collect_day, run_summary
from oacs.services.opms.ingest import fetch_media, ingest
from oacs.settings import get_settings

DEFAULT_CATALOG = Path("../data/curated/catalog/events.jsonl")


def _read_password(from_stdin: bool) -> str:
    if from_stdin:
        return sys.stdin.readline().rstrip("\n")
    first = getpass.getpass("Password: ")
    if getpass.getpass("Repeat password: ") != first:
        raise AppError("Passwords do not match", code="password_mismatch")
    return first


async def _in_transaction[T](work: Callable[[AsyncSession], Awaitable[T]]) -> T:
    """Run ``work`` in one transaction: committed if it succeeds, rolled back if not."""
    engine = create_async_engine(get_settings().database_url.get_secret_value(), poolclass=NullPool)
    try:
        async with session_scope(create_session_factory(engine)) as session:
            return await work(session)
    finally:
        await engine.dispose()


async def _create_user(args: argparse.Namespace, password: str) -> str:
    async def work(session: AsyncSession) -> str:
        user = await create_user(
            session,
            username=args.username,
            display_name=args.display_name,
            email=args.email,
            password=password,
            must_change_password=args.must_change_password,
        )
        for role in args.role:
            await grant_role(session, user, role)
        held = f"roles: {', '.join(args.role)}" if args.role else "no role, so no access yet"
        return f"Created user {user.username} ({user.id}), {held}"

    return await _in_transaction(work)


async def _find_user(session: AsyncSession, username: str) -> User:
    user = await get_by_username(session, username)
    if user is None or user.deleted_at is not None:
        raise NotFoundError(f"No user {username!r}")
    return user


async def _set_lines(args: argparse.Namespace) -> str:
    async def work(session: AsyncSession) -> str:
        user = await _find_user(session, args.username)
        lines = await set_user_lines(session, user, args.lines)
        if not lines:
            return f"{user.username} covers no particular line, so starts with all of them"
        return f"{user.username} covers: {', '.join(lines)}"

    return await _in_transaction(work)


async def _change_role(args: argparse.Namespace) -> str:
    async def work(session: AsyncSession) -> str:
        user = await _find_user(session, args.username)
        if args.command == "grant-role":
            await grant_role(session, user, args.role)
            return f"{user.username} now has the role {args.role}"
        await revoke_role(session, user, args.role)
        return f"{user.username} no longer has the role {args.role}"

    return await _in_transaction(work)


async def _seed_alarms(args: argparse.Namespace) -> str:
    async def work(session: AsyncSession) -> str:
        lines = []
        if args.reset:
            lines.append(f"Deleted {await delete_demo_alarms(session)} demo alarms")
        result: SeedResult
        if args.dummy is not None:
            result = await seed_dummy(session, args.dummy, seed=args.seed)
        else:
            result = await seed_from_catalog(session, args.catalog, seed=args.seed)
        lines.append(result.summary())
        return "\n".join(lines)

    return await _in_transaction(work)


async def _set_line(args: argparse.Namespace) -> str:
    async def work(session: AsyncSession) -> str:
        line, trains = await set_line(
            session,
            args.code,
            name=args.name,
            opms_line_id=args.opms_line,
            trains=args.trains,
            data_cutoff=args.cutoff,
            left_spectrum=args.left_camera,
            right_spectrum=args.right_camera,
        )
        return (
            f"{line.code}: {line.name}, OPMS line {line.opms_line_id}, "
            f"trains {', '.join(trains) or 'none'}, day ends {line.data_cutoff:%H:%M}, "
            f"cameras: left {line.left_spectrum}, right {line.right_spectrum}"
        )

    return await _in_transaction(work)


async def _import_mapping(args: argparse.Namespace) -> str:
    async def work(session: AsyncSession) -> str:
        if args.command == "import-equipment":
            return (await import_equipment(session, args.line, args.file)).summary()
        return (await import_chainages(session, args.line, args.file, args.stations)).summary()

    return await _in_transaction(work)


async def _opms_collect(args: argparse.Namespace) -> bool:
    settings = get_settings()
    engine = create_async_engine(settings.database_url.get_secret_value(), poolclass=NullPool)
    try:
        run = await collect_day(
            create_session_factory(engine),
            OpmsClient(settings),
            line_code=args.line,
            day=args.day,
            clip_minimum=settings.opms_daily_clip_minimum,
        )
    finally:
        await engine.dispose()
    print(run_summary(run))
    return run.status == "complete"


async def _opms(args: argparse.Namespace) -> bool:
    """Prints what was done. Returns whether all of it worked."""
    settings = get_settings()
    client = OpmsClient(settings)
    engine = create_async_engine(settings.database_url.get_secret_value(), poolclass=NullPool)
    sessions = create_session_factory(engine)
    failed = False
    only = None
    try:
        if args.command == "opms-ingest":
            saved = await ingest(
                sessions,
                client,
                line_code=args.line,
                first=args.first,
                last=args.last,
                limit=args.limit,
            )
            print(saved.summary(), flush=True)
            failed = bool(saved.failed)
            only = saved.alarm_ids
        if args.command == "opms-media" or not args.no_media:
            media = await fetch_media(
                sessions,
                client,
                settings.media_root,
                line_code=args.line,
                # OPMS goes by calendar day: the first hour belongs to the operating day before.
                first=args.first - timedelta(days=1) if only is not None else args.first,
                last=args.last,
                only=only,
                limit=args.limit,
                min_free_bytes=settings.opms_min_free_bytes,
                workers=args.workers or settings.opms_download_workers,
            )
            print(media.summary())
            failed = failed or bool(media.failed)
    finally:
        await engine.dispose()
    return not failed


def _positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="oacs", description="OACS backend tools")
    commands = parser.add_subparsers(dest="command", required=True)

    create = commands.add_parser("create-user", help="create a user account")
    create.add_argument("--username", required=True)
    create.add_argument("--display-name", required=True)
    create.add_argument("--email")
    create.add_argument(
        "--must-change-password",
        action="store_true",
        help="make the user choose their own password before they can do anything else",
    )
    create.add_argument(
        "--password-stdin", action="store_true", help="read the password from standard input"
    )
    create.add_argument(
        "--role",
        action="append",
        default=[],
        help="role to give the user, for example admin; repeat for several",
    )

    for name, text in (("grant-role", "give a user a role"), ("revoke-role", "take a role away")):
        change = commands.add_parser(name, help=text)
        change.add_argument("--username", required=True)
        change.add_argument("--role", required=True, help="for example superadmin or admin")

    cover = commands.add_parser(
        "set-lines", help="set the lines a user covers, replacing the ones they had"
    )
    cover.add_argument("--username", required=True)
    cover.add_argument(
        "--lines", nargs="*", required=True, metavar="CODE", help="for example tml tcl; none clears"
    )

    seed = commands.add_parser(
        "seed-alarms",
        help="load demo alarms (source 'demo') from the event catalog, or make dummy ones",
    )
    source = seed.add_mutually_exclusive_group()
    source.add_argument(
        "--catalog",
        type=Path,
        default=DEFAULT_CATALOG,
        help=f"event catalog to load (default {DEFAULT_CATALOG})",
    )
    source.add_argument(
        "--dummy", type=int, metavar="N", help="make N alarms without files instead"
    )
    seed.add_argument("--reset", action="store_true", help="delete all demo alarms first")
    seed.add_argument(
        "--seed", type=int, default=42, help="seed for the made-up values (default 42)"
    )
    line = commands.add_parser("set-line", help="add a line, or change its settings")
    line.add_argument("--code", required=True, help="OACS line code, for example erl")
    line.add_argument("--name", help="for example 'East Rail Line'; needed for a new line")
    line.add_argument("--opms-line", help="its OPMS line number; needed for a new line")
    line.add_argument("--trains", nargs="*", default=[], metavar="NO", help="trains to add")
    line.add_argument(
        "--cutoff", type=time.fromisoformat, help="when its operating day ends, Hong Kong time"
    )

    for side in ("left", "right"):
        line.add_argument(
            f"--{side}-camera", choices=SPECTRUMS, help=f"what its {side} camera records"
        )

    places = commands.add_parser(
        "import-chainages",
        help="load a line's station chainages from MTR's table, and work out its alarms' chainage",
    )
    equipment = commands.add_parser(
        "import-equipment",
        help="load a line's equipment from MTR's table, and find what is nearest to its alarms",
    )
    for command in (places, equipment):
        command.add_argument("--line", required=True, help="OACS line code, for example tml")
        command.add_argument("--file", type=Path, required=True, help="MTR's Excel mapping table")
    places.add_argument(
        "--stations", type=Path, required=True, help="MTR open data's mtr_lines_and_stations.csv"
    )

    opms = commands.add_parser(
        "opms-ingest", help="save a line's alarms from OPMS, then fetch their video and images"
    )
    opms.add_argument("--no-media", action="store_true", help="save the records only")
    media = commands.add_parser(
        "opms-media", help="fetch the files of saved alarms that have none, most serious first"
    )
    for command, limit in (
        (opms, "save only this many alarms"),
        (media, "fetch the files of only this many alarms"),
    ):
        command.add_argument("--line", required=True, help="OACS line code, for example tml")
        command.add_argument("--from", dest="first", type=date.fromisoformat, required=True)
        command.add_argument("--to", dest="last", type=date.fromisoformat, required=True)
        command.add_argument("--limit", type=_positive, help=limit)
        command.add_argument(
            "--workers",
            type=_positive,
            help="alarms to download at the same time (default: OACS_OPMS_DOWNLOAD_WORKERS, 8)",
        )

    collect = commands.add_parser(
        "opms-collect", help="save one operating day's records and compare the count with OPMS"
    )
    collect.add_argument("--line", required=True, help="OACS line code, for example tml")
    collect.add_argument("--day", type=date.fromisoformat, required=True)

    demo = commands.add_parser("demo", help="work on the demo alarm queue files")
    demo_actions = demo.add_subparsers(dest="action", required=True)
    demo_actions.add_parser(
        "sync-queue",
        help="put the five demo samples in the alarm queue (and only them), then list them",
    )
    demo_actions.add_parser("clear-queue", help="take every event out of the alarm queue")
    demo_actions.add_parser(
        "validate-detections",
        help="reset the demo queue, then check each sample's detections and playback videos",
    )
    return parser


_DEMO_ACTIONS = {
    "sync-queue": demo_commands.sync_queue,
    "clear-queue": demo_commands.clear_queue,
    "validate-detections": demo_commands.validate_detections,
}


def _run_demo(action: str) -> int:
    store = DemoStore(DemoPaths.from_settings(get_settings()))
    output, code = asyncio.run(_DEMO_ACTIONS[action](store))
    for to_stderr, line in output:
        print(line, file=sys.stderr if to_stderr else sys.stdout)
    return code


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "create-user":
            password = _read_password(args.password_stdin)
            print(asyncio.run(_create_user(args, password)))
        elif args.command in ("grant-role", "revoke-role"):
            print(asyncio.run(_change_role(args)))
        elif args.command == "set-lines":
            print(asyncio.run(_set_lines(args)))
        elif args.command == "seed-alarms":
            print(asyncio.run(_seed_alarms(args)))
        elif args.command == "set-line":
            print(asyncio.run(_set_line(args)))
        elif args.command in ("import-chainages", "import-equipment"):
            print(asyncio.run(_import_mapping(args)))
        elif args.command == "opms-collect":
            return 0 if asyncio.run(_opms_collect(args)) else 1
        elif args.command in ("opms-ingest", "opms-media"):
            return 0 if asyncio.run(_opms(args)) else 1
        elif args.command == "demo":
            return _run_demo(args.action)
    except AppError as exc:
        print(f"error: {exc.message}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
