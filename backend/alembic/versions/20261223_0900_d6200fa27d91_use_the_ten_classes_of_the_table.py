"""Use the ten classes of the classification table, and retire the causes of false alarms.

A new version of the class list, made from the one in use: the ten classes keep their codes (the
names the models use), their colours and thresholds, and take the table's names. Every other class
is retired. Labels already made keep their classes; those of the ten still count as the same class.

Revision ID: d6200fa27d91
Revises: e3d90b7c41f8
Create Date: 2026-12-23 09:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d6200fa27d91"
down_revision: str | None = "e3d90b7c41f8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOTE = "The ten classes of the classification table; causes of false alarms retired"

# (code, name, group, colour if the class is new), in the table's order.
CLASSES = [
    ("normal_spark", "Normal spark", "spark", "#FFC107"),
    ("spark", "Spark", "spark", "#FF9800"),
    ("excessive_spark", "Excessive spark", "spark", "#F44336"),
    ("yellow_flame", "Yellow flame", "spark", "#FFEB3B"),
    ("section_insulator", "Section insulator", "equipment", "#9C27B0"),
    ("overlap", "Overlap", "equipment", "#3F51B5"),
    ("phase_break_neutral_section", "Neutral section / phase break", "equipment", "#2196F3"),
    ("arc_short_duration", "Short-duration arc", "spark", "#FF7043"),
    ("arc_long_duration", "Long-duration arc", "spark", "#BF360C"),
    ("arc_other", "Other arc", "spark", "#8D6E63"),
]


def upgrade() -> None:
    db = op.get_bind()
    old = db.execute(sa.text("SELECT id, version FROM class_lists WHERE is_active")).one()
    kept = {
        row.code: row
        for row in db.execute(
            sa.text(
                "SELECT id, code, system, colour, threshold FROM alarm_classes "
                "WHERE class_list_id = :id"
            ),
            {"id": old.id},
        )
    }
    db.execute(sa.text("UPDATE class_lists SET is_active = false WHERE id = :id"), {"id": old.id})
    new_id = db.execute(
        sa.text(
            "INSERT INTO class_lists (version, note, is_active) "
            "VALUES (:version, :note, true) RETURNING id"
        ),
        {"version": old.version + 1, "note": NOTE},
    ).scalar_one()
    for position, (code, name, group, colour) in enumerate(CLASSES):
        before = kept.get(code)
        class_id = db.execute(
            sa.text(
                "INSERT INTO alarm_classes "
                "(class_list_id, code, name, system, class_group, colour, threshold, position) "
                "VALUES (:list, :code, :name, :system, :group, :colour, :threshold, :position) "
                "RETURNING id"
            ),
            {
                "list": new_id,
                "code": code,
                "name": name,
                "system": before.system if before else "both",
                "group": group,
                "colour": before.colour if before else colour,
                "threshold": before.threshold if before else 0.5,
                "position": position,
            },
        ).scalar_one()
        if before:
            db.execute(
                sa.text("INSERT INTO class_remaps (from_class_id, to_class_id) VALUES (:a, :b)"),
                {"a": before.id, "b": class_id},
            )


def downgrade() -> None:
    """Back to the list before. Refused once a label or model result uses the new one."""
    db = op.get_bind()
    new = db.execute(
        sa.text("SELECT id, version FROM class_lists WHERE is_active AND note = :note"),
        {"note": NOTE},
    ).one_or_none()
    if new is None:
        raise RuntimeError("The class list in use is not this migration's: change it back first")
    used = db.execute(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM label_classes WHERE class_id IN "
            "(SELECT id FROM alarm_classes WHERE class_list_id = :id)) "
            "OR EXISTS (SELECT 1 FROM detections WHERE class_id IN "
            "(SELECT id FROM alarm_classes WHERE class_list_id = :id)) "
            "OR EXISTS (SELECT 1 FROM suggestion_classes WHERE class_id IN "
            "(SELECT id FROM alarm_classes WHERE class_list_id = :id))"
        ),
        {"id": new.id},
    ).scalar_one()
    if used:
        raise RuntimeError("Labels or model results use the ten classes: they cannot be undone")
    db.execute(
        sa.text(
            "DELETE FROM class_remaps WHERE to_class_id IN "
            "(SELECT id FROM alarm_classes WHERE class_list_id = :id)"
        ),
        {"id": new.id},
    )
    db.execute(sa.text("DELETE FROM alarm_classes WHERE class_list_id = :id"), {"id": new.id})
    db.execute(sa.text("DELETE FROM class_lists WHERE id = :id"), {"id": new.id})
    db.execute(
        sa.text("UPDATE class_lists SET is_active = true WHERE version = :v"),
        {"v": new.version - 1},
    )
