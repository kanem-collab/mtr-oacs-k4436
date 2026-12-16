"""Model registry for Alembic.

Alembic only sees tables whose modules have been imported. When a module gains a
``models.py``, import it in ``load_all_models`` so autogenerate picks it up.
"""


def load_all_models() -> None:
    # Example:
    #   from oacs.modules.verification import models as _verification
    pass
