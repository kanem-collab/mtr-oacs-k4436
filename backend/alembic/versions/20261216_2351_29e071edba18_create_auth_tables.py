"""Create the auth tables: users, sessions and auth_events.

Also installs the triggers that protect the audit trail (see oacs.modules.auth.models).

Revision ID: 29e071edba18
Revises:
Create Date: 2026-12-16 23:51:59.293377+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "29e071edba18"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("username", sa.Text(), nullable=False),
        sa.Column("email", sa.Text(), nullable=True),
        sa.Column("display_name", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column(
            "must_change_password", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("failed_login_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "email IS NULL OR (char_length(email) <= 254 "
            "AND email ~ '^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$')",
            name=op.f("ck_users_email_format"),
        ),
        sa.CheckConstraint(
            "password_hash LIKE '$argon2id$%'", name=op.f("ck_users_password_hash_argon2id")
        ),
        sa.CheckConstraint(
            "username ~ '^[A-Za-z0-9._-]{3,64}$'", name=op.f("ck_users_username_format")
        ),
        sa.CheckConstraint(
            "char_length(display_name) BETWEEN 1 AND 128 AND display_name = btrim(display_name)",
            name=op.f("ck_users_display_name_len"),
        ),
        sa.CheckConstraint(
            "deleted_at IS NULL OR deleted_at >= created_at",
            name=op.f("ck_users_deleted_after_created"),
        ),
        sa.CheckConstraint(
            "deleted_at IS NULL OR is_active = false", name=op.f("ck_users_deleted_is_inactive")
        ),
        sa.CheckConstraint(
            "failed_login_count >= 0", name=op.f("ck_users_failed_login_count_nonneg")
        ),
        sa.CheckConstraint("updated_at >= created_at", name=op.f("ck_users_updated_after_created")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )
    op.create_index(
        "uq_users_email_lower",
        "users",
        [sa.literal_column("lower(email)")],
        unique=True,
        postgresql_where=sa.text("email IS NOT NULL AND deleted_at IS NULL"),
    )
    op.create_index(
        "uq_users_username_lower", "users", [sa.literal_column("lower(username)")], unique=True
    )
    op.create_table(
        "auth_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("username_attempted", sa.Text(), nullable=True),
        sa.Column("session_id", sa.UUID(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("ip", postgresql.INET(), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("request_id", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "event_type IN ('login_succeeded', 'login_failed', 'account_locked', "
            "'logout', 'session_expired', 'password_changed')",
            name=op.f("ck_auth_events_event_type"),
        ),
        sa.CheckConstraint(
            "reason IS NULL OR reason IN ('bad_password', 'unknown_user', 'locked', "
            "'inactive', 'idle_timeout', 'max_age')",
            name=op.f("ck_auth_events_reason"),
        ),
        sa.CheckConstraint(
            "char_length(request_id) <= 64", name=op.f("ck_auth_events_request_id_len")
        ),
        sa.CheckConstraint(
            "char_length(user_agent) <= 512", name=op.f("ck_auth_events_user_agent_len")
        ),
        sa.CheckConstraint(
            "char_length(username_attempted) <= 128",
            name=op.f("ck_auth_events_username_attempted_len"),
        ),
        sa.CheckConstraint(
            "user_id IS NOT NULL OR username_attempted IS NOT NULL",
            name=op.f("ck_auth_events_has_subject"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_auth_events_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_auth_events")),
    )
    op.create_index(
        "ix_auth_events_occurred_at_brin",
        "auth_events",
        ["occurred_at"],
        unique=False,
        postgresql_using="brin",
    )
    op.create_index(
        "ix_auth_events_user_id_occurred_at",
        "auth_events",
        ["user_id", sa.literal_column("occurred_at DESC")],
        unique=False,
    )
    op.create_table(
        "sessions",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_reason", sa.Text(), nullable=True),
        sa.Column("ip", postgresql.INET(), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "revoked_reason IS NULL OR revoked_reason IN ('logout', 'idle_timeout', "
            "'max_age', 'password_changed', 'user_disabled', 'admin')",
            name=op.f("ck_sessions_revoked_reason"),
        ),
        sa.CheckConstraint(
            "(revoked_at IS NULL) = (revoked_reason IS NULL)", name=op.f("ck_sessions_revoked_pair")
        ),
        sa.CheckConstraint(
            "char_length(user_agent) <= 512", name=op.f("ck_sessions_user_agent_len")
        ),
        sa.CheckConstraint(
            "expires_at > created_at", name=op.f("ck_sessions_expires_after_created")
        ),
        sa.CheckConstraint(
            "last_seen_at >= created_at", name=op.f("ck_sessions_seen_after_created")
        ),
        sa.CheckConstraint(
            "octet_length(token_hash) = 32", name=op.f("ck_sessions_token_hash_len")
        ),
        sa.CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= created_at",
            name=op.f("ck_sessions_revoked_after_created"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_sessions_user_id_users"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sessions")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_sessions_token_hash")),
    )
    op.create_index("ix_sessions_expires_at", "sessions", ["expires_at"], unique=False)
    op.create_index(
        "ix_sessions_user_id_active",
        "sessions",
        ["user_id"],
        unique=False,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    _create_triggers()


# Triggers are hand-written: autogenerate cannot see them. They hold whatever code writes to
# these tables, because the audit trail is a contract requirement [PS §4.1.7].
AUTH_EVENTS_RETENTION = "180 days"  # PS §5.3.3


def _create_triggers() -> None:
    # Reusable: any table with an updated_at column can attach this.
    op.execute(
        """
        CREATE FUNCTION oacs_set_updated_at() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            NEW.updated_at := now();
            RETURN NEW;
        END
        $$
        """
    )
    # Reusable: for tables whose rows are soft-deleted and must never be removed.
    op.execute(
        """
        CREATE FUNCTION oacs_reject_delete() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION '% rows are never deleted; set deleted_at instead', TG_TABLE_NAME
                USING ERRCODE = 'restrict_violation';
        END
        $$
        """
    )
    op.execute(
        f"""
        CREATE FUNCTION auth_events_append_only() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'UPDATE' THEN
                RAISE EXCEPTION 'auth_events is append-only'
                    USING ERRCODE = 'restrict_violation';
            END IF;
            IF OLD.occurred_at >= now() - interval '{AUTH_EVENTS_RETENTION}' THEN
                RAISE EXCEPTION 'auth_events rows are kept for {AUTH_EVENTS_RETENTION}'
                    USING ERRCODE = 'restrict_violation';
            END IF;
            RETURN OLD;
        END
        $$
        """
    )

    op.execute(
        "CREATE TRIGGER users_set_updated_at BEFORE UPDATE ON users "
        "FOR EACH ROW EXECUTE FUNCTION oacs_set_updated_at()"
    )
    # TRUNCATE skips row triggers, so each protected table also gets a statement trigger.
    op.execute(
        "CREATE TRIGGER users_reject_delete BEFORE DELETE ON users "
        "FOR EACH ROW EXECUTE FUNCTION oacs_reject_delete()"
    )
    op.execute(
        "CREATE TRIGGER users_reject_truncate BEFORE TRUNCATE ON users "
        "FOR EACH STATEMENT EXECUTE FUNCTION oacs_reject_delete()"
    )
    op.execute(
        "CREATE TRIGGER auth_events_append_only BEFORE UPDATE OR DELETE ON auth_events "
        "FOR EACH ROW EXECUTE FUNCTION auth_events_append_only()"
    )
    op.execute(
        "CREATE TRIGGER auth_events_reject_truncate BEFORE TRUNCATE ON auth_events "
        "FOR EACH STATEMENT EXECUTE FUNCTION oacs_reject_delete()"
    )


def _drop_triggers() -> None:
    op.execute("DROP TRIGGER auth_events_reject_truncate ON auth_events")
    op.execute("DROP TRIGGER auth_events_append_only ON auth_events")
    op.execute("DROP TRIGGER users_reject_truncate ON users")
    op.execute("DROP TRIGGER users_reject_delete ON users")
    op.execute("DROP TRIGGER users_set_updated_at ON users")
    op.execute("DROP FUNCTION auth_events_append_only()")
    op.execute("DROP FUNCTION oacs_reject_delete()")
    op.execute("DROP FUNCTION oacs_set_updated_at()")


def downgrade() -> None:
    _drop_triggers()
    op.drop_index(
        "ix_sessions_user_id_active",
        table_name="sessions",
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.drop_index("ix_sessions_expires_at", table_name="sessions")
    op.drop_table("sessions")
    op.drop_index("ix_auth_events_user_id_occurred_at", table_name="auth_events")
    op.drop_index(
        "ix_auth_events_occurred_at_brin", table_name="auth_events", postgresql_using="brin"
    )
    op.drop_table("auth_events")
    op.drop_index("uq_users_username_lower", table_name="users")
    op.drop_index(
        "uq_users_email_lower",
        table_name="users",
        postgresql_where=sa.text("email IS NOT NULL AND deleted_at IS NULL"),
    )
    op.drop_table("users")
