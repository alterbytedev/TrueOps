from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app_db.base import db
from app_db.user_roles import normalize_role


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(32), nullable=False, default="viewer")

    def set_password(self, password):
        if password is None or not isinstance(password, str) or not password.strip():
            raise ValueError("Password must be a non-empty string")
        self.password = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password, password)

    def set_role(self, role: str):
        normalized = normalize_role(role)
        self.role = normalized


class ChangeRequest(db.Model):
    __tablename__ = "change_requests"
    __table_args__ = (
        db.Index("ix_change_requests_updated_at_id", "updated_at", "id"),
    )

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    background = db.Column(db.Text, nullable=True)
    current_state = db.Column(db.Text, nullable=True)
    planned_changes = db.Column(db.Text, nullable=True)
    rollback_plan = db.Column(db.Text, nullable=True)
    execute_at = db.Column(db.DateTime(timezone=True), nullable=True)
    severity = db.Column(db.String(20), nullable=False)
    attachment_filename = db.Column(db.String(255), nullable=True)
    status = db.Column(db.String(32), nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True),
        server_default=db.func.now(),
        onupdate=db.func.now(),
        nullable=False,
    )
    approved_by_1 = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    approved_by_2 = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    rejection_reason = db.Column(db.Text, nullable=True)
    rejected_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    rejected_at = db.Column(db.DateTime(timezone=True), nullable=True)
    completion_notes = db.Column(db.Text, nullable=True)

    @property
    def display_id(self) -> str:
        """Human-readable ID, e.g. CR-001."""
        return f"CR-{self.id:03d}"


class DocumentationPage(db.Model):
    __tablename__ = "documentation_pages"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    slug = db.Column(db.String(220), nullable=False, unique=True, index=True)
    summary = db.Column(db.String(320), nullable=True)
    content_html = db.Column(db.Text, nullable=False)
    tags_csv = db.Column(db.String(500), nullable=True)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now(), nullable=False)
    updated_at = db.Column(
        db.DateTime(timezone=True),
        server_default=db.func.now(),
        onupdate=db.func.now(),
        nullable=False,
        index=True,
    )
