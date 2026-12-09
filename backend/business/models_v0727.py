"""Per-user campaign creative profiles, edit learning and monthly widget usage."""
from datetime import datetime
from sqlalchemy import String, ForeignKey, DateTime, Text, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from .db import Base
from .models import uid, utcnow


class CampaignAIProfile(Base):
    __tablename__ = 'merchant_campaign_ai_profiles_v0727'
    staff_id: Mapped[str] = mapped_column(
        String(36), ForeignKey('merchant_staff.id'), primary_key=True)
    script: Mapped[str] = mapped_column(Text, nullable=False, default='')
    updated_by_staff_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey('merchant_staff.id'), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False)


class CampaignAIEdit(Base):
    __tablename__ = 'merchant_campaign_ai_edits_v0727'
    __table_args__ = (Index('ix_campaign_ai_edits_v0727_staff_created', 'staff_id', 'created_at'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    staff_id: Mapped[str] = mapped_column(
        String(36), ForeignKey('merchant_staff.id'), nullable=False)
    generated_headline: Mapped[str] = mapped_column(String(100), nullable=False)
    edited_headline: Mapped[str] = mapped_column(String(100), nullable=False)
    generated_message: Mapped[str] = mapped_column(String(500), nullable=False)
    edited_message: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False)


class CampaignWidgetUsage(Base):
    __tablename__ = 'merchant_campaign_widget_usage_v0727'
    __table_args__ = (
        UniqueConstraint('promotion_id', name='uq_campaign_widget_usage_v0727_promotion'),
        Index('ix_campaign_widget_usage_v0727_merchant_month', 'merchant_id', 'month_key'),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    staff_id: Mapped[str] = mapped_column(
        String(36), ForeignKey('merchant_staff.id'), nullable=False)
    merchant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey('merchants.id'), nullable=False)
    promotion_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey('loyalty_promotions.id'), nullable=True)
    month_key: Mapped[str] = mapped_column(String(7), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False)
