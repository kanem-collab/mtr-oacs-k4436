"""Create the verification tables and the activity log, with the first class list.

The class list is the 20 classes of the ML documents (ai/oacs_taxonomy.py) until MTR approves
the final one [Input 14]. Its systems and its 0.5 thresholds are placeholders.

Revision ID: e3d90b7c41f8
Revises: a94b6e02c7d1
Create Date: 2026-12-22 20:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e3d90b7c41f8"
down_revision: str | None = "a94b6e02c7d1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Never changed or deleted [PS §5.4.1.2].
APPEND_ONLY = (
    "labels",
    "label_classes",
    "label_segments",
    "label_tags",
    "detection_reviews",
)
# Must match the retention of auth_events [PS §5.3.3].
AUDIT_RETENTION = "180 days"

# (code, name, group, colour)
CLASSES = [
    ("normal_spark", "Normal spark", "spark", "#FFC107"),
    ("spark", "Spark", "spark", "#FF9800"),
    ("excessive_spark", "Excessive spark", "spark", "#F44336"),
    ("yellow_flame", "Yellow flame", "spark", "#FFEB3B"),
    ("arc_short_duration", "Arc, short duration", "spark", "#FF7043"),
    ("arc_long_duration", "Arc, long duration", "spark", "#BF360C"),
    ("arc_other", "Arc, other", "spark", "#8D6E63"),
    ("section_insulator", "Section insulator", "equipment", "#9C27B0"),
    ("overlap", "Overlap", "equipment", "#3F51B5"),
    ("phase_break_neutral_section", "Phase break (neutral section)", "equipment", "#2196F3"),
    ("tunnel_paint_label", "Tunnel paint / label", "false_alarm", "#5D4037"),
    ("ceiling_grid", "Ceiling grid", "false_alarm", "#607D8B"),
    ("black", "Black", "false_alarm", "#212121"),
    ("lighting", "Lighting", "false_alarm", "#009688"),
    ("star", "Star", "false_alarm", "#00BCD4"),
    ("cloud", "Cloud", "false_alarm", "#90A4AE"),
    ("sky", "Sky", "false_alarm", "#4FC3F7"),
    ("building", "Building", "false_alarm", "#795548"),
    ("glare_reflection", "Glare / reflection", "false_alarm", "#CDDC39"),
    ("other_false_positive", "Other false positive", "false_alarm", "#9E9E9E"),
]

PERMISSIONS = {
    "alarms.close": ("Close the follow-up of a true alarm", ["maintenance_engineer"]),
    "classes.manage": ("Change the class list", []),
}


def upgrade() -> None:
    op.create_table(
        "class_lists",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("note", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("version > 0", name=op.f("ck_class_lists_version_positive")),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_class_lists_created_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_class_lists")),
        sa.UniqueConstraint("version", name=op.f("uq_class_lists_version")),
    )
    op.create_index(
        "uq_class_lists_active",
        "class_lists",
        ["is_active"],
        unique=True,
        postgresql_where=sa.text("is_active"),
    )
    op.create_table(
        "alarm_classes",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("class_list_id", sa.UUID(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("system", sa.Text(), nullable=False),
        sa.Column("class_group", sa.Text(), nullable=False),
        sa.Column("colour", sa.Text(), nullable=False),
        sa.Column("threshold", sa.Float(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "class_group IN ('spark', 'equipment', 'false_alarm')",
            name=op.f("ck_alarm_classes_class_group"),
        ),
        sa.CheckConstraint("code ~ '^[a-z][a-z0-9_]{0,63}$'", name=op.f("ck_alarm_classes_code")),
        sa.CheckConstraint("colour ~ '^#[0-9A-F]{6}$'", name=op.f("ck_alarm_classes_colour")),
        sa.CheckConstraint(
            "system IN ('ocs', 'rigid', 'both')", name=op.f("ck_alarm_classes_system")
        ),
        sa.CheckConstraint(
            "char_length(name) BETWEEN 1 AND 100", name=op.f("ck_alarm_classes_name_len")
        ),
        sa.CheckConstraint("threshold BETWEEN 0 AND 1", name=op.f("ck_alarm_classes_threshold")),
        sa.ForeignKeyConstraint(
            ["class_list_id"],
            ["class_lists.id"],
            name=op.f("fk_alarm_classes_class_list_id_class_lists"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_alarm_classes")),
        sa.UniqueConstraint("class_list_id", "code", name="uq_alarm_classes_class_list_id"),
    )
    op.create_table(
        "audit_records",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("system_id", sa.UUID(), nullable=True),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("entity_type", sa.Text(), nullable=False),
        sa.Column("entity_id", sa.Text(), nullable=False),
        sa.Column(
            "before", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True
        ),
        sa.Column(
            "after", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True
        ),
        sa.Column("request_id", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "char_length(action) BETWEEN 1 AND 64", name=op.f("ck_audit_records_action_len")
        ),
        sa.CheckConstraint(
            "char_length(request_id) <= 64", name=op.f("ck_audit_records_request_id_len")
        ),
        sa.CheckConstraint(
            "num_nonnulls(user_id, system_id) = 1", name=op.f("ck_audit_records_one_actor")
        ),
        sa.ForeignKeyConstraint(
            ["system_id"],
            ["connected_systems.id"],
            name=op.f("fk_audit_records_system_id_connected_systems"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_audit_records_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_records")),
    )
    op.create_index(
        "ix_audit_records_entity",
        "audit_records",
        ["entity_type", "entity_id", sa.literal_column("id DESC")],
        unique=False,
    )
    op.create_index(
        "ix_audit_records_occurred_at_brin",
        "audit_records",
        ["occurred_at"],
        unique=False,
        postgresql_using="brin",
    )
    op.create_index(
        "ix_audit_records_user_id_occurred_at",
        "audit_records",
        ["user_id", sa.literal_column("occurred_at DESC")],
        unique=False,
    )
    op.create_table(
        "class_remaps",
        sa.Column("from_class_id", sa.UUID(), nullable=False),
        sa.Column("to_class_id", sa.UUID(), nullable=False),
        sa.CheckConstraint("from_class_id <> to_class_id", name=op.f("ck_class_remaps_different")),
        sa.ForeignKeyConstraint(
            ["from_class_id"],
            ["alarm_classes.id"],
            name=op.f("fk_class_remaps_from_class_id_alarm_classes"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["to_class_id"],
            ["alarm_classes.id"],
            name=op.f("fk_class_remaps_to_class_id_alarm_classes"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("from_class_id", "to_class_id", name=op.f("pk_class_remaps")),
    )
    op.create_table(
        "suggestions",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("alarm_id", sa.UUID(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("model_name", sa.Text(), nullable=False),
        sa.Column("model_version", sa.Text(), nullable=False),
        sa.Column("model_type", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "model_type IN ('frame', 'video')", name=op.f("ck_suggestions_model_type")
        ),
        sa.CheckConstraint(
            "source IN ('internal', 'external')", name=op.f("ck_suggestions_source")
        ),
        sa.CheckConstraint(
            "char_length(model_name) BETWEEN 1 AND 100", name=op.f("ck_suggestions_model_name_len")
        ),
        sa.CheckConstraint(
            "char_length(model_version) BETWEEN 1 AND 100",
            name=op.f("ck_suggestions_model_version_len"),
        ),
        sa.ForeignKeyConstraint(
            ["alarm_id"],
            ["alarms.id"],
            name=op.f("fk_suggestions_alarm_id_alarms"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_suggestions")),
    )
    op.create_index(
        "ix_suggestions_alarm_id_created_at",
        "suggestions",
        ["alarm_id", sa.literal_column("created_at DESC")],
        unique=False,
    )
    op.create_table(
        "detections",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("suggestion_id", sa.UUID(), nullable=False),
        sa.Column("class_id", sa.UUID(), nullable=False),
        sa.Column("camera", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("frame_start", sa.Integer(), nullable=False),
        sa.Column("frame_end", sa.Integer(), nullable=False),
        sa.Column("start_ms", sa.Integer(), nullable=False),
        sa.Column("end_ms", sa.Integer(), nullable=False),
        sa.Column("box_x", sa.Float(), nullable=False),
        sa.Column("box_y", sa.Float(), nullable=False),
        sa.Column("box_width", sa.Float(), nullable=False),
        sa.Column("box_height", sa.Float(), nullable=False),
        sa.CheckConstraint("camera IN ('left', 'right')", name=op.f("ck_detections_camera")),
        sa.CheckConstraint(
            "box_x BETWEEN 0 AND 1 AND box_y BETWEEN 0 AND 1 "
            "AND box_width > 0 AND box_width <= 1 AND box_height > 0 AND box_height <= 1",
            name=op.f("ck_detections_box"),
        ),
        sa.CheckConstraint("confidence BETWEEN 0 AND 1", name=op.f("ck_detections_confidence")),
        sa.CheckConstraint(
            "frame_start BETWEEN 0 AND frame_end", name=op.f("ck_detections_frames")
        ),
        sa.CheckConstraint("start_ms BETWEEN 0 AND end_ms", name=op.f("ck_detections_times")),
        sa.ForeignKeyConstraint(
            ["class_id"],
            ["alarm_classes.id"],
            name=op.f("fk_detections_class_id_alarm_classes"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["suggestion_id"],
            ["suggestions.id"],
            name=op.f("fk_detections_suggestion_id_suggestions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_detections")),
    )
    op.create_index("ix_detections_suggestion_id", "detections", ["suggestion_id"], unique=False)
    op.create_table(
        "labels",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("alarm_id", sa.UUID(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("verdict", sa.Text(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("accepted_suggestion_id", sa.UUID(), nullable=True),
        sa.Column("created_by", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "source IN ('review', 'label_studio', 'bulk')", name=op.f("ck_labels_source")
        ),
        sa.CheckConstraint(
            "verdict IN ('true_alarm', 'false_alarm', 'uncertain')", name=op.f("ck_labels_verdict")
        ),
        sa.CheckConstraint("char_length(note) BETWEEN 1 AND 2000", name=op.f("ck_labels_note_len")),
        sa.ForeignKeyConstraint(
            ["accepted_suggestion_id"],
            ["suggestions.id"],
            name=op.f("fk_labels_accepted_suggestion_id_suggestions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["alarm_id"], ["alarms.id"], name=op.f("fk_labels_alarm_id_alarms"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_labels_created_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_labels")),
    )
    op.create_index(
        "ix_labels_accepted_suggestion_id", "labels", ["accepted_suggestion_id"], unique=False
    )
    op.create_index(
        "ix_labels_alarm_id_id", "labels", ["alarm_id", sa.literal_column("id DESC")], unique=False
    )
    op.create_table(
        "suggestion_classes",
        sa.Column("suggestion_id", sa.UUID(), nullable=False),
        sa.Column("class_id", sa.UUID(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.CheckConstraint(
            "confidence BETWEEN 0 AND 1", name=op.f("ck_suggestion_classes_confidence")
        ),
        sa.ForeignKeyConstraint(
            ["class_id"],
            ["alarm_classes.id"],
            name=op.f("fk_suggestion_classes_class_id_alarm_classes"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["suggestion_id"],
            ["suggestions.id"],
            name=op.f("fk_suggestion_classes_suggestion_id_suggestions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("suggestion_id", "class_id", name=op.f("pk_suggestion_classes")),
    )
    op.create_table(
        "detection_reviews",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("detection_id", sa.UUID(), nullable=False),
        sa.Column("label_id", sa.BigInteger(), nullable=True),
        sa.Column("verdict", sa.Text(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_by", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "verdict IN ('correct', 'incorrect')", name=op.f("ck_detection_reviews_verdict")
        ),
        sa.CheckConstraint(
            "char_length(note) BETWEEN 1 AND 2000", name=op.f("ck_detection_reviews_note_len")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_detection_reviews_created_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["detection_id"],
            ["detections.id"],
            name=op.f("fk_detection_reviews_detection_id_detections"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["label_id"],
            ["labels.id"],
            name=op.f("fk_detection_reviews_label_id_labels"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_detection_reviews")),
    )
    op.create_index(
        "ix_detection_reviews_detection_id_id",
        "detection_reviews",
        ["detection_id", sa.literal_column("id DESC")],
        unique=False,
    )
    op.create_index(
        "ix_detection_reviews_label_id", "detection_reviews", ["label_id"], unique=False
    )
    op.create_table(
        "label_classes",
        sa.Column("label_id", sa.BigInteger(), nullable=False),
        sa.Column("class_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["class_id"],
            ["alarm_classes.id"],
            name=op.f("fk_label_classes_class_id_alarm_classes"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["label_id"],
            ["labels.id"],
            name=op.f("fk_label_classes_label_id_labels"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("label_id", "class_id", name=op.f("pk_label_classes")),
    )
    op.create_table(
        "label_segments",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("label_id", sa.BigInteger(), nullable=False),
        sa.Column("camera", sa.Text(), nullable=False),
        sa.Column("start_ms", sa.Integer(), nullable=False),
        sa.Column("end_ms", sa.Integer(), nullable=False),
        sa.CheckConstraint("camera IN ('left', 'right')", name=op.f("ck_label_segments_camera")),
        sa.CheckConstraint(
            "start_ms >= 0 AND end_ms > start_ms", name=op.f("ck_label_segments_times")
        ),
        sa.ForeignKeyConstraint(
            ["label_id"],
            ["labels.id"],
            name=op.f("fk_label_segments_label_id_labels"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_label_segments")),
    )
    op.create_index("ix_label_segments_label_id", "label_segments", ["label_id"], unique=False)
    op.create_table(
        "label_tags",
        sa.Column("label_id", sa.BigInteger(), nullable=False),
        sa.Column("tag", sa.Text(), nullable=False),
        sa.CheckConstraint("char_length(tag) BETWEEN 1 AND 40", name=op.f("ck_label_tags_tag_len")),
        sa.ForeignKeyConstraint(
            ["label_id"],
            ["labels.id"],
            name=op.f("fk_label_tags_label_id_labels"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("label_id", "tag", name=op.f("pk_label_tags")),
    )
    _create_triggers()
    _add_first_class_list()
    _add_permissions()


def _create_triggers() -> None:
    op.execute(
        """
        CREATE FUNCTION oacs_append_only() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION '% is append-only', TG_TABLE_NAME
                USING ERRCODE = 'restrict_violation';
        END
        $$
        """
    )
    for table in APPEND_ONLY:
        op.execute(
            f"CREATE TRIGGER {table}_append_only BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION oacs_append_only()"
        )
    op.execute(
        f"""
        CREATE FUNCTION audit_records_append_only() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'UPDATE' THEN
                RAISE EXCEPTION 'audit_records is append-only'
                    USING ERRCODE = 'restrict_violation';
            END IF;
            IF OLD.occurred_at >= now() - interval '{AUDIT_RETENTION}' THEN
                RAISE EXCEPTION 'audit_records rows are kept for {AUDIT_RETENTION}'
                    USING ERRCODE = 'restrict_violation';
            END IF;
            RETURN OLD;
        END
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER audit_records_append_only BEFORE UPDATE OR DELETE ON audit_records "
        "FOR EACH ROW EXECUTE FUNCTION audit_records_append_only()"
    )
    # TRUNCATE skips row triggers.
    for table in (*APPEND_ONLY, "audit_records"):
        op.execute(
            f"CREATE TRIGGER {table}_reject_truncate BEFORE TRUNCATE ON {table} "
            "FOR EACH STATEMENT EXECUTE FUNCTION oacs_append_only()"
        )


def _add_first_class_list() -> None:
    list_id = (
        op.get_bind()
        .execute(
            sa.text(
                "INSERT INTO class_lists (version, note, is_active) "
                "VALUES (1, 'From the ML documents; not yet approved by MTR', true) RETURNING id"
            )
        )
        .scalar_one()
    )
    classes = sa.table(
        "alarm_classes",
        sa.column("class_list_id", sa.UUID()),
        *(sa.column(c) for c in ("code", "name", "system", "class_group", "colour")),
        sa.column("threshold", sa.Float()),
        sa.column("position", sa.Integer()),
    )
    op.bulk_insert(
        classes,
        [
            {
                "class_list_id": list_id,
                "code": code,
                "name": name,
                "system": "both",
                "class_group": group,
                "colour": colour,
                "threshold": 0.5,
                "position": position,
            }
            for position, (code, name, group, colour) in enumerate(CLASSES)
        ],
    )


def _add_permissions() -> None:
    op.bulk_insert(
        sa.table("permissions", sa.column("code"), sa.column("description")),
        [{"code": code, "description": text} for code, (text, _) in PERMISSIONS.items()],
    )
    # Administrators may have deleted any role but superadmin.
    for code, (_, roles) in PERMISSIONS.items():
        op.get_bind().execute(
            sa.text(
                "INSERT INTO role_permissions (role_code, permission_code) "
                "SELECT code, :code FROM roles WHERE code = ANY(:roles)"
            ),
            {"code": code, "roles": ["superadmin", "admin", *roles]},
        )


def downgrade() -> None:
    """Every label, detection review, suggestion and activity record is lost."""
    codes = ", ".join(f"'{code}'" for code in PERMISSIONS)
    op.execute("ALTER TABLE role_permissions DISABLE TRIGGER role_permissions_protect")
    op.execute(f"DELETE FROM role_permissions WHERE permission_code IN ({codes})")  # noqa: S608
    op.execute("ALTER TABLE role_permissions ENABLE TRIGGER role_permissions_protect")
    op.execute(f"DELETE FROM permissions WHERE code IN ({codes})")  # noqa: S608
    op.drop_table("label_tags")
    op.drop_index("ix_label_segments_label_id", table_name="label_segments")
    op.drop_table("label_segments")
    op.drop_table("label_classes")
    op.drop_index("ix_detection_reviews_label_id", table_name="detection_reviews")
    op.drop_index("ix_detection_reviews_detection_id_id", table_name="detection_reviews")
    op.drop_table("detection_reviews")
    op.drop_table("suggestion_classes")
    op.drop_index("ix_labels_alarm_id_id", table_name="labels")
    op.drop_index("ix_labels_accepted_suggestion_id", table_name="labels")
    op.drop_table("labels")
    op.drop_index("ix_detections_suggestion_id", table_name="detections")
    op.drop_table("detections")
    op.drop_index("ix_suggestions_alarm_id_created_at", table_name="suggestions")
    op.drop_table("suggestions")
    op.drop_table("class_remaps")
    op.drop_index("ix_audit_records_user_id_occurred_at", table_name="audit_records")
    op.drop_index(
        "ix_audit_records_occurred_at_brin", table_name="audit_records", postgresql_using="brin"
    )
    op.drop_index("ix_audit_records_entity", table_name="audit_records")
    op.drop_table("audit_records")
    op.drop_table("alarm_classes")
    op.drop_index(
        "uq_class_lists_active", table_name="class_lists", postgresql_where=sa.text("is_active")
    )
    op.drop_table("class_lists")
    # The tables' triggers went with them.
    op.execute("DROP FUNCTION audit_records_append_only()")
    op.execute("DROP FUNCTION oacs_append_only()")
