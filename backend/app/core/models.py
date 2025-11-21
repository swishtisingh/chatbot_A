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
    Integer,
    Numeric,
    String,
    Text,
    text,
    BigInteger,
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    user_id = Column(String(191), primary_key=True)
    first_seen_utc = Column(DateTime, nullable=False, server_default=text("(utc_timestamp())"))
    last_seen_utc = Column(DateTime)
    email = Column(String(255), unique=True)
    auth_sub = Column(String(191), unique=True)

    sessions = relationship("Session", back_populates="user", cascade="all, delete-orphan")
    messages = relationship("Message", back_populates="user")
    project_memberships = relationship("ProjectMember", back_populates="added_by_user")


class ProjectMember(Base):
    __tablename__ = "project_members"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    name = Column(String(255), nullable=False)
    email = Column(String(320), nullable=False, unique=True)
    role = Column(Enum("super_admin", "admin", "member", name="project_role"), nullable=False, server_default="admin")
    is_active = Column(Boolean, nullable=False, server_default=text("1"))
    added_by = Column(String(191), ForeignKey("users.user_id"), nullable=False)
    added_utc = Column(DateTime, nullable=False, server_default=text("(utc_timestamp())"))
    chat_user_id = Column(String(128), unique=True)

    added_by_user = relationship("User", back_populates="project_memberships")


class Session(Base):
    __tablename__ = "sessions"

    session_id = Column(String(64), primary_key=True)
    user_id = Column(String(191), ForeignKey("users.user_id"), nullable=False)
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

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    session_id = Column(String(64), ForeignKey("sessions.session_id"), nullable=False)
    user_id = Column(String(191), ForeignKey("users.user_id"), nullable=False)
    role = Column(Enum("user", "bot", name="message_role"), nullable=False)
    message_text = Column(Text, nullable=False)
    message_html = Column(Text)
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

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    message_id = Column(BigInteger, ForeignKey("messages.id"), nullable=False)
    session_id = Column(String(64), ForeignKey("sessions.session_id"))
    user_id = Column(String(191), ForeignKey("users.user_id"), nullable=False)
    rating = Column(Integer, nullable=False)
    comments = Column(Text)
    created_utc = Column(DateTime, nullable=False, server_default=text("(utc_timestamp())"))

    message = relationship("Message", back_populates="feedback")
    session = relationship("Session")
    user = relationship("User")
