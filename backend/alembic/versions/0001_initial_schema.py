"""initial schema for smart trade order assistant

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-10 17:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "sys_users",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=64), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("dept_id", sa.String(length=64), nullable=False),
        sa.Column("dept_name", sa.String(length=128), nullable=False),
        sa.Column("email", sa.String(length=128), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("oidc_subject", sa.String(length=255), nullable=True),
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
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("oidc_subject"),
    )
    op.create_index("ix_sys_users_dept_id", "sys_users", ["dept_id"], unique=False)
    op.create_index("ix_sys_users_role", "sys_users", ["role"], unique=False)
    op.create_index("ix_sys_users_username", "sys_users", ["username"], unique=True)

    op.create_table(
        "contracts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("contract_no", sa.String(length=64), nullable=False),
        sa.Column("contract_type", sa.String(length=16), nullable=False),
        sa.Column("dept_id", sa.String(length=64), nullable=False),
        sa.Column("dept_name", sa.String(length=128), nullable=False),
        sa.Column("counterparty", sa.String(length=255), nullable=False),
        sa.Column("project_name", sa.String(length=255), nullable=False),
        sa.Column("delivery_address", sa.String(length=255), nullable=False),
        sa.Column("contact_name", sa.String(length=64), nullable=True),
        sa.Column("contact_phone", sa.String(length=32), nullable=True),
        sa.Column("total_amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column(
            "used_amount",
            sa.Numeric(precision=18, scale=2),
            nullable=False,
            server_default=sa.text("0.00"),
        ),
        sa.Column("max_order_count", sa.Integer(), nullable=False),
        sa.Column(
            "used_order_count", sa.Integer(), nullable=False, server_default=sa.text("0")
        ),
        sa.Column(
            "status", sa.String(length=32), nullable=False, server_default=sa.text("'active'")
        ),
        sa.Column("signed_date", sa.Date(), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=True),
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
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_contracts_contract_no", "contracts", ["contract_no"], unique=True)
    op.create_index("ix_contracts_contract_type", "contracts", ["contract_type"], unique=False)
    op.create_index("ix_contracts_dept_id", "contracts", ["dept_id"], unique=False)

    op.create_table(
        "materials",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("std_code", sa.String(length=64), nullable=False),
        sa.Column("std_name", sa.String(length=128), nullable=False),
        sa.Column("spec", sa.String(length=128), nullable=False),
        sa.Column("unit", sa.String(length=32), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=True),
        sa.Column(
            "aliases",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("fair_price", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column(
            "price_tolerance_pct",
            sa.Numeric(precision=5, scale=2),
            nullable=False,
            server_default=sa.text("15.00"),
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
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
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_materials_std_code", "materials", ["std_code"], unique=True)
    op.create_index("ix_materials_std_name", "materials", ["std_name"], unique=False)

    op.create_table(
        "orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_no", sa.String(length=64), nullable=True),
        sa.Column("order_type", sa.String(length=16), nullable=False),
        sa.Column(
            "status", sa.String(length=32), nullable=False, server_default=sa.text("'draft'")
        ),
        sa.Column(
            "biz_name",
            sa.String(length=64),
            nullable=False,
            server_default=sa.text("'国内传统贸易'"),
        ),
        sa.Column(
            "purchase_mode",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'直发'"),
        ),
        sa.Column(
            "biz_tag",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'传统贸易'"),
        ),
        sa.Column("creator_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("operator_name", sa.String(length=64), nullable=False),
        sa.Column("dept_id", sa.String(length=64), nullable=False),
        sa.Column("dept_name", sa.String(length=128), nullable=False),
        sa.Column("contract_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("contract_no", sa.String(length=64), nullable=True),
        sa.Column("counterparty", sa.String(length=255), nullable=True),
        sa.Column("project_name", sa.String(length=255), nullable=True),
        sa.Column("delivery_address", sa.String(length=255), nullable=True),
        sa.Column("contact_name", sa.String(length=64), nullable=True),
        sa.Column("contact_phone", sa.String(length=32), nullable=True),
        sa.Column("delivery_date", sa.Date(), nullable=True),
        sa.Column(
            "total_amount",
            sa.Numeric(precision=18, scale=2),
            nullable=False,
            server_default=sa.text("0.00"),
        ),
        sa.Column("is_over_quota", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "over_quota_amount",
            sa.Numeric(precision=18, scale=2),
            nullable=False,
            server_default=sa.text("0.00"),
        ),
        sa.Column("over_quota_reason", sa.Text(), nullable=True),
        sa.Column(
            "missing_fields",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "field_warnings",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "source_type",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'chat'"),
        ),
        sa.Column("source_task_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("reviewer_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reviewer_name", sa.String(length=64), nullable=True),
        sa.Column("review_comment", sa.Text(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("remark", sa.Text(), nullable=True),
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
        sa.ForeignKeyConstraint(["contract_id"], ["contracts.id"]),
        sa.ForeignKeyConstraint(["creator_id"], ["sys_users.id"]),
        sa.ForeignKeyConstraint(["reviewer_id"], ["sys_users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_orders_contract_id", "orders", ["contract_id"], unique=False)
    op.create_index("ix_orders_contract_no", "orders", ["contract_no"], unique=False)
    op.create_index("ix_orders_creator_id", "orders", ["creator_id"], unique=False)
    op.create_index("ix_orders_dept_id", "orders", ["dept_id"], unique=False)
    op.create_index("ix_orders_idempotency_key", "orders", ["idempotency_key"], unique=True)
    op.create_index("ix_orders_order_no", "orders", ["order_no"], unique=True)
    op.create_index("ix_orders_order_type", "orders", ["order_type"], unique=False)
    op.create_index("ix_orders_status", "orders", ["status"], unique=False)

    op.create_table(
        "order_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("line_no", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("material_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("std_code", sa.String(length=64), nullable=True),
        sa.Column("std_name", sa.String(length=128), nullable=True),
        sa.Column("spec", sa.String(length=128), nullable=True),
        sa.Column("raw_material_text", sa.String(length=255), nullable=True),
        sa.Column("is_corrected", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "quantity",
            sa.Numeric(precision=18, scale=4),
            nullable=False,
            server_default=sa.text("0.0000"),
        ),
        sa.Column("unit", sa.String(length=32), nullable=False, server_default=sa.text("'吨'")),
        sa.Column("tax_price", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column(
            "line_amount",
            sa.Numeric(precision=18, scale=2),
            nullable=False,
            server_default=sa.text("0.00"),
        ),
        sa.Column("source_bbox", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "warnings",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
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
        sa.ForeignKeyConstraint(["material_id"], ["materials.id"]),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_order_items_order_id", "order_items", ["order_id"], unique=False)

    op.create_table(
        "chat_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("dept_id", sa.String(length=64), nullable=False),
        sa.Column(
            "title",
            sa.String(length=255),
            nullable=False,
            server_default=sa.text("'新提单会话'"),
        ),
        sa.Column("draft_order_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "status", sa.String(length=32), nullable=False, server_default=sa.text("'active'")
        ),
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
        sa.ForeignKeyConstraint(["draft_order_id"], ["orders.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["sys_users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_chat_sessions_dept_id", "chat_sessions", ["dept_id"], unique=False)
    op.create_index("ix_chat_sessions_user_id", "chat_sessions", ["user_id"], unique=False)

    op.create_table(
        "chat_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["session_id"], ["chat_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_chat_messages_session_id", "chat_messages", ["session_id"], unique=False)

    op.create_table(
        "parse_tasks",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("task_type", sa.String(length=32), nullable=False),
        sa.Column(
            "status", sa.String(length=32), nullable=False, server_default=sa.text("'pending'")
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("dept_id", sa.String(length=64), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("storage_object_key", sa.String(length=512), nullable=False),
        sa.Column("file_sha256", sa.String(length=64), nullable=False),
        sa.Column("mime_type", sa.String(length=128), nullable=True),
        sa.Column("file_size", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("celery_task_id", sa.String(length=128), nullable=True),
        sa.Column(
            "vlm_fallback_used", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column("raw_result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("extracted_result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("target_order_id", postgresql.UUID(as_uuid=True), nullable=True),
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
        sa.ForeignKeyConstraint(["target_order_id"], ["orders.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["sys_users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_parse_tasks_dept_id", "parse_tasks", ["dept_id"], unique=False)
    op.create_index("ix_parse_tasks_file_sha256", "parse_tasks", ["file_sha256"], unique=False)
    op.create_index("ix_parse_tasks_status", "parse_tasks", ["status"], unique=False)
    op.create_index("ix_parse_tasks_task_type", "parse_tasks", ["task_type"], unique=False)
    op.create_index("ix_parse_tasks_user_id", "parse_tasks", ["user_id"], unique=False)

    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("operator_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("operator_name", sa.String(length=64), nullable=False),
        sa.Column("dept_id", sa.String(length=64), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("raw_input_text", sa.Text(), nullable=True),
        sa.Column("file_sha256", sa.String(length=64), nullable=True),
        sa.Column("target_order_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("target_order_no", sa.String(length=64), nullable=True),
        sa.Column(
            "over_quota_flag", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column(
            "detail",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["operator_id"], ["sys_users.id"]),
        sa.ForeignKeyConstraint(["target_order_id"], ["orders.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"], unique=False)
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"], unique=False)
    op.create_index("ix_audit_logs_dept_id", "audit_logs", ["dept_id"], unique=False)
    op.create_index("ix_audit_logs_file_sha256", "audit_logs", ["file_sha256"], unique=False)
    op.create_index("ix_audit_logs_operator_id", "audit_logs", ["operator_id"], unique=False)
    op.create_index("ix_audit_logs_target_order_id", "audit_logs", ["target_order_id"], unique=False)
    op.create_index("ix_audit_logs_target_order_no", "audit_logs", ["target_order_no"], unique=False)

    op.create_table(
        "outbox_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("aggregate_type", sa.String(length=64), nullable=False),
        sa.Column("aggregate_id", sa.String(length=64), nullable=False),
        sa.Column(
            "payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "status", sa.String(length=32), nullable=False, server_default=sa.text("'pending'")
        ),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("last_error", sa.Text(), nullable=True),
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
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_outbox_events_aggregate_id", "outbox_events", ["aggregate_id"], unique=False)
    op.create_index("ix_outbox_events_event_type", "outbox_events", ["event_type"], unique=False)
    op.create_index("ix_outbox_events_status", "outbox_events", ["status"], unique=False)

    op.create_table(
        "system_configs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("config_key", sa.String(length=128), nullable=False),
        sa.Column(
            "config_value",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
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
        sa.ForeignKeyConstraint(["updated_by"], ["sys_users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_system_configs_category", "system_configs", ["category"], unique=False)
    op.create_index("ix_system_configs_config_key", "system_configs", ["config_key"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_system_configs_config_key", table_name="system_configs")
    op.drop_index("ix_system_configs_category", table_name="system_configs")
    op.drop_table("system_configs")

    op.drop_index("ix_outbox_events_status", table_name="outbox_events")
    op.drop_index("ix_outbox_events_event_type", table_name="outbox_events")
    op.drop_index("ix_outbox_events_aggregate_id", table_name="outbox_events")
    op.drop_table("outbox_events")

    op.drop_index("ix_audit_logs_target_order_no", table_name="audit_logs")
    op.drop_index("ix_audit_logs_target_order_id", table_name="audit_logs")
    op.drop_index("ix_audit_logs_operator_id", table_name="audit_logs")
    op.drop_index("ix_audit_logs_file_sha256", table_name="audit_logs")
    op.drop_index("ix_audit_logs_dept_id", table_name="audit_logs")
    op.drop_index("ix_audit_logs_created_at", table_name="audit_logs")
    op.drop_index("ix_audit_logs_action", table_name="audit_logs")
    op.drop_table("audit_logs")

    op.drop_index("ix_parse_tasks_user_id", table_name="parse_tasks")
    op.drop_index("ix_parse_tasks_task_type", table_name="parse_tasks")
    op.drop_index("ix_parse_tasks_status", table_name="parse_tasks")
    op.drop_index("ix_parse_tasks_file_sha256", table_name="parse_tasks")
    op.drop_index("ix_parse_tasks_dept_id", table_name="parse_tasks")
    op.drop_table("parse_tasks")

    op.drop_index("ix_chat_messages_session_id", table_name="chat_messages")
    op.drop_table("chat_messages")

    op.drop_index("ix_chat_sessions_user_id", table_name="chat_sessions")
    op.drop_index("ix_chat_sessions_dept_id", table_name="chat_sessions")
    op.drop_table("chat_sessions")

    op.drop_index("ix_order_items_order_id", table_name="order_items")
    op.drop_table("order_items")

    op.drop_index("ix_orders_status", table_name="orders")
    op.drop_index("ix_orders_order_type", table_name="orders")
    op.drop_index("ix_orders_order_no", table_name="orders")
    op.drop_index("ix_orders_idempotency_key", table_name="orders")
    op.drop_index("ix_orders_dept_id", table_name="orders")
    op.drop_index("ix_orders_creator_id", table_name="orders")
    op.drop_index("ix_orders_contract_no", table_name="orders")
    op.drop_index("ix_orders_contract_id", table_name="orders")
    op.drop_table("orders")

    op.drop_index("ix_materials_std_name", table_name="materials")
    op.drop_index("ix_materials_std_code", table_name="materials")
    op.drop_table("materials")

    op.drop_index("ix_contracts_dept_id", table_name="contracts")
    op.drop_index("ix_contracts_contract_type", table_name="contracts")
    op.drop_index("ix_contracts_contract_no", table_name="contracts")
    op.drop_table("contracts")

    op.drop_index("ix_sys_users_username", table_name="sys_users")
    op.drop_index("ix_sys_users_role", table_name="sys_users")
    op.drop_index("ix_sys_users_dept_id", table_name="sys_users")
    op.drop_table("sys_users")
