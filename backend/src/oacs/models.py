"""Model registry for Alembic.

Alembic only sees tables whose modules have been imported. When a module gains a
``models`` package or ``models.py``, import it in ``load_all_models`` so autogenerate picks it up.
"""


def load_all_models() -> None:
    from oacs.modules.auth import models as _auth  # noqa: F401
