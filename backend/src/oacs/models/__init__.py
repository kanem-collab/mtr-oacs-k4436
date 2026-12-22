"""Every database table, grouped by domain (``models/<domain>/<table>.py``).

Alembic only sees tables whose packages have been imported. When a domain gains a models
package, import it in ``load_all_models`` so autogenerate picks it up.

A domain never queries another domain's tables; it calls that domain's service instead.
"""


def load_all_models() -> None:
    from oacs.models import alarms as _alarms  # noqa: F401
    from oacs.models import audit as _audit  # noqa: F401
    from oacs.models import auth as _auth  # noqa: F401
    from oacs.models import opms as _opms  # noqa: F401
    from oacs.models import training as _training  # noqa: F401
    from oacs.models import verification as _verification  # noqa: F401
