"""Command-line tools for operators of the OACS backend.

    oacs create-user --username jdoe --display-name "Jane Doe" [--email ...]
    oacs seed-alarms [--catalog PATH | --dummy N] [--reset] [--seed N]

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
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from oacs.core.db import create_session_factory, session_scope
from oacs.core.errors import AppError
from oacs.services.alarms.seed import (
    SeedResult,
    delete_demo_alarms,
    seed_dummy,
    seed_from_catalog,
)
from oacs.services.auth.users import create_user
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
        return f"Created user {user.username} ({user.id})"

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
        help="make the user choose a new password at first sign-in",
    )
    create.add_argument(
        "--password-stdin", action="store_true", help="read the password from standard input"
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
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "create-user":
            password = _read_password(args.password_stdin)
            print(asyncio.run(_create_user(args, password)))
        elif args.command == "seed-alarms":
            print(asyncio.run(_seed_alarms(args)))
    except AppError as exc:
        print(f"error: {exc.message}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
