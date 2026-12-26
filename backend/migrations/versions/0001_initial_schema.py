"""Initial DevConnect schema, including email OTP records."""
from alembic import op
import sqlalchemy as sa
revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    bind = op.get_bind(); inspector = sa.inspect(bind)
    if "users" not in inspector.get_table_names():
        op.create_table("users", sa.Column("id",sa.Integer(),primary_key=True),sa.Column("name",sa.String(100),nullable=False),sa.Column("email",sa.String(255),nullable=False),sa.Column("password_hash",sa.String(512),nullable=False),sa.Column("email_verified",sa.Boolean(),nullable=False,server_default=sa.false()),sa.Column("created_at",sa.DateTime(timezone=True),nullable=False))
        op.create_index("ix_users_email","users",["email"],unique=True)
    else:
        cols={c["name"] for c in inspector.get_columns("users")}
        if "email_verified" not in cols: op.add_column("users",sa.Column("email_verified",sa.Boolean(),nullable=False,server_default=sa.false()))
        if "password_hash" in cols:
            # Existing PBKDF2 hashes remain usable as dormant legacy credentials; new registrations use Argon2id.
            pass
    if "projects" not in inspector.get_table_names():
        op.create_table("projects",sa.Column("id",sa.Integer(),primary_key=True),sa.Column("name",sa.String(120),nullable=False),sa.Column("description",sa.Text(),nullable=False,server_default=""),sa.Column("color",sa.String(20),nullable=False,server_default="#6c63ff"),sa.Column("status",sa.String(20),nullable=False,server_default="active"),sa.Column("owner_id",sa.Integer(),sa.ForeignKey("users.id",ondelete="CASCADE"),nullable=False),sa.Column("created_at",sa.DateTime(timezone=True),nullable=False)); op.create_index("ix_projects_owner_id","projects",["owner_id"])
    if "tasks" not in inspector.get_table_names():
        op.create_table("tasks",sa.Column("id",sa.Integer(),primary_key=True),sa.Column("title",sa.String(180),nullable=False),sa.Column("description",sa.Text(),nullable=False,server_default=""),sa.Column("status",sa.String(20),nullable=False,server_default="todo"),sa.Column("priority",sa.String(20),nullable=False,server_default="medium"),sa.Column("due_date",sa.DateTime(timezone=True),nullable=True),sa.Column("project_id",sa.Integer(),sa.ForeignKey("projects.id",ondelete="CASCADE"),nullable=False),sa.Column("created_at",sa.DateTime(timezone=True),nullable=False)); op.create_index("ix_tasks_project_id","tasks",["project_id"])
    if "email_otps" not in inspector.get_table_names():
        op.create_table("email_otps",sa.Column("id",sa.Integer(),primary_key=True),sa.Column("email",sa.String(255),nullable=False),sa.Column("code_hash",sa.String(64),nullable=False),sa.Column("purpose",sa.String(20),nullable=False),sa.Column("expires_at",sa.DateTime(timezone=True),nullable=False),sa.Column("created_at",sa.DateTime(timezone=True),nullable=False),sa.Column("attempts",sa.Integer(),nullable=False,server_default="0"),sa.Column("consumed",sa.Boolean(),nullable=False,server_default=sa.false())); op.create_index("ix_email_otps_email","email_otps",["email"])

def downgrade():
    op.drop_table("email_otps"); op.drop_index("ix_tasks_project_id",table_name="tasks"); op.drop_table("tasks"); op.drop_index("ix_projects_owner_id",table_name="projects"); op.drop_table("projects")
    # Keep users table to avoid destructive downgrade of existing accounts.
