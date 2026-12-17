"""Auth routes: sign-in, sign-out and the current user.

Each file in this package defines a ``router`` for one resource; include it here.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/auth", tags=["auth"])

# Route files are added with the login endpoints:
#   from oacs.api.auth import login, me
#   router.include_router(login.router)
#   router.include_router(me.router)
