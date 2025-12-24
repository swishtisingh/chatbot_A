"""
Central place for SQLAlchemy Base/metadata.

Define ORM models or Table objects in this module (or import here) so Alembic
can see the complete metadata via `Base.metadata`.
"""

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
    BigInteger,
)
from sqlalchemy.dialects.mysql import LONGTEXT, MEDIUMTEXT
from sqlalchemy.orm import declarative_base, relationship, foreign

Base = declarative_base()


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_users_userid"),
        UniqueConstraint("email", name="uq_users_email"),
        UniqueConstraint("auth_sub", name="uq_users_auth_sub"),
    )

    user_id = Column(String(191), primary_key=True)
    first_seen_utc = Column(DateTime, nullable=False, server_default=text("(utc_timestamp())"))
    last_seen_utc = Column(DateTime)
    email = Column(String(255))
    auth_sub = Column(String(191))

    sessions = relationship("Session", back_populates="user", cascade="all, delete-orphan")
    messages = relationship("Message", back_populates="user")
    project_memberships = relationship(
        "ProjectMember",
        primaryjoin="User.user_id==foreign(ProjectMember.added_by)",
        viewonly=True,
    )


class ProjectMember(Base):
    __tablename__ = "project_members"
    __table_args__ = (
        UniqueConstraint("email", name="uq_project_members_email"),
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    name = Column(String(255), nullable=False)
    email = Column(String(320), nullable=False)
    role = Column(Enum("super_admin", "admin", "member", name="project_role"), nullable=False, server_default="admin")
    is_active = Column(Boolean, nullable=False, server_default=text("1"))
    added_by = Column(String(191), nullable=False)
    added_utc = Column(DateTime, nullable=False, server_default=text("(utc_timestamp())"))
    chat_user_id = Column(String(128))

    added_by_user = relationship(
        "User",
        primaryjoin="User.user_id==foreign(ProjectMember.added_by)",
        viewonly=True,
    )


class Session(Base):
    __tablename__ = "sessions"
    __table_args__ = (Index("fk_sessions_user", "user_id"),)

    session_id = Column(String(64), primary_key=True)
    user_id = Column(
        String(191),
        ForeignKey("users.user_id", name="fk_sessions_user", ondelete="CASCADE", onupdate="CASCADE"),
        nullable=False,
    )
    title = Column(String(160))
    lang = Column(String(10))
    started_utc = Column(DateTime, nullable=False, server_default=text("(utc_timestamp())"))
    ended_utc = Column(DateTime)
    created_at = Column(DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    updated_at = Column(DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"), onupdate=text("CURRENT_TIMESTAMP"))
    last_activity_at = Column(DateTime)

    user = relationship("User", back_populates="sessions")
    messages = relationship("Message", back_populates="session")


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        Index("idx_msgs_session_time", "session_id", "created_utc"),
        Index("idx_msgs_user_time", "user_id", "created_utc"),
        Index("idx_failed_by_day", "is_failed", "created_utc"),
        Index("idx_intent_month", "intent", "created_utc"),
        Index("idx_messages_session_id", "session_id"),
        Index("idx_messages_session_role", "session_id", "role", "id"),
        Index("idx_messages_intent_time", "intent", "created_utc"),
        Index("idx_messages_failed_time", "is_failed", "created_utc"),
        Index("idx_messages_search_time", "search_time_ms"),
        Index("idx_messages_results_cnt", "results_count"),
        Index("ix_messages_role_ts_user", "role", "ts", "user_id"),
        Index("ftx_msgs_text", "message_text", mysql_prefix="FULLTEXT"),
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    session_id = Column(
        String(64),
        ForeignKey("sessions.session_id", name="fk_msgs_session", ondelete="CASCADE", onupdate="CASCADE"),
        nullable=False,
    )
    user_id = Column(
        String(191),
        ForeignKey("users.user_id", name="fk_msgs_user", ondelete="CASCADE", onupdate="CASCADE"),
        nullable=False,
    )
    role = Column(Enum("user", "bot", name="message_role"), nullable=False)
    message_text = Column(LONGTEXT, nullable=False)
    message_html = Column(MEDIUMTEXT)
    message_format = Column(String(16), nullable=False, server_default="html")
    answer_source = Column(String(255))
    confidence = Column(Numeric(5, 4))
    is_failed = Column(Boolean, nullable=False, server_default=text("0"))
    search_time_ms = Column(Integer)
    results_count = Column(Integer)
    intent = Column(String(255))
    created_utc = Column(DateTime, nullable=False, server_default=text("(utc_timestamp())"))
    ts = Column(DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"))

    session = relationship("Session", back_populates="messages")
    user = relationship("User", back_populates="messages")
    feedback = relationship("Feedback", back_populates="message", uselist=False, cascade="all, delete-orphan")


class Feedback(Base):
    __tablename__ = "feedback"
    __table_args__ = (
        Index("idx_fb_msg", "message_id"),
        Index("idx_feedback_session", "session_id"),
        Index("fk_fb_user", "user_id"),
    )

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    message_id = Column(
        BigInteger,
        ForeignKey("messages.id", name="fk_fb_msg", ondelete="CASCADE", onupdate="CASCADE"),
        nullable=False,
    )
    session_id = Column(
        String(64),
        ForeignKey("sessions.session_id", name="fk_feedback_session", ondelete="SET NULL", onupdate="CASCADE"),
    )
    user_id = Column(
        String(191),
        ForeignKey("users.user_id", name="fk_fb_user", ondelete="CASCADE", onupdate="CASCADE"),
        nullable=False,
    )
    rating = Column(Integer, nullable=False)
    comments = Column(LONGTEXT)
    created_utc = Column(DateTime, nullable=False, server_default=text("(utc_timestamp())"))

    message = relationship("Message", back_populates="feedback")
    session = relationship("Session")
    user = relationship("User")


class QnAIntent(Base):
    __tablename__ = "qna_intent"
    
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    canonical_question = Column(LONGTEXT, nullable=False)
    answer_html = Column(LONGTEXT, nullable=False)
    language_code = Column(String(10), nullable=False, index=True)


class BulkUploadJob(Base):
    __tablename__ = "bulk_upload_jobs"
    __table_args__ = (
        Index("idx_bulk_upload_jobs_status", "status"),
        Index("idx_bulk_upload_jobs_created", "created_at"),
    )
    
    job_id = Column(String(36), primary_key=True)  # UUID string
    status = Column(String(50), nullable=False, default="pending")  # pending, parsing, uploading_blob, uploading_qnas, deploying, completed, failed
    progress = Column(Integer, nullable=False, default=0)  # 0-100
    result = Column(LONGTEXT)  # JSON string of result
    error = Column(LONGTEXT)  # Error message if failed
    filename = Column(String(255))
    language = Column(String(10))  # en or ja
    created_at = Column(DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    updated_at = Column(DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"), onupdate=text("CURRENT_TIMESTAMP"))