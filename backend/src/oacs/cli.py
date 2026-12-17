"""Command-line tools for operators of the OACS backend.

    oacs create-user --username jdoe --display-name "Jane Doe" [--email ...]

The password is asked for twice at the terminal, or read from standard input with
``--password-stdin`` for scripts. It is never taken as an argument, where it would show in the
shell history and the process list. There is no default account: this is how the first one
is made.
"""

import argparse
import asyncio
import getpass
import sys
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from oacs.core.db import create_session_factory, session_scope
from oacs.core.errors import AppError
from oacs.services.auth.users import create_user
from oacs.settings import get_settings


def _read_password(from_stdin: bool) -> str:
    if from_stdin:
        return sys.stdin.readline().rstrip("\n")
    first = getpass.getpass("Password: ")
    if getpass.getpass("Repeat password: ") != first:
        raise AppError("Passwords do not match", code="password_mismatch")
    return first


async def _create_user(args: argparse.Namespace, password: str) -> str:
    engine = create_async_engine(get_settings().database_url.get_secret_value(), poolclass=NullPool)
    message = ""
    try:
        # Let the loop finish: session_scope commits only when its generator resumes.
        async for session in session_scope(create_session_factory(engine)):
            user = await create_user(
                session,
                username=args.username,
                display_name=args.display_name,
                email=args.email,
                password=password,
                must_change_password=args.must_change_password,
            )
            message = f"Created user {user.username} ({user.id})"
    finally:
        await engine.dispose()
    return message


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
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "create-user":
            password = _read_password(args.password_stdin)
            print(asyncio.run(_create_user(args, password)))
    except AppError as exc:
        print(f"error: {exc.message}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
