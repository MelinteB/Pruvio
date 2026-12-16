"""Private chat scoped to an existing split session, independent of projects."""
from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, ForeignKey, Integer, Text, Index
from app.db.database import Base

class BillChatMessage(Base):
    __tablename__ = 'bill_chat_messages_v7201'
    id = Column(Integer, primary_key=True)
    session_id = Column(Integer, ForeignKey('split_bill_sessions.id', ondelete='CASCADE'), nullable=False)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    body = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    __table_args__ = (Index('ix_bill_chat_v7201_session_id', 'session_id', 'id'),)
