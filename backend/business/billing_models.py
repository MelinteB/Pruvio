"""Merchant-owned billing records, isolated from Core customer memberships."""
from datetime import datetime
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from .db import Base
from .models import utcnow


class BusinessBillingPlan(Base):
    __tablename__ = 'merchant_billing_plans'
    key = Column(String(24), primary_key=True)
    name = Column(String(60), nullable=False)
    price_minor = Column(Integer, nullable=False)
    currency = Column(String(3), nullable=False, default='ron')
    locations = Column(Integer, nullable=False)
    staff = Column(Integer, nullable=False)
    programs = Column(Integer, nullable=False)
    ai_credits = Column(Integer, nullable=False)
    description = Column(Text, nullable=False)
    stripe_price_id = Column(String(128), unique=True, nullable=True)
    version = Column(Integer, nullable=False, default=1)


class BusinessBillingAccount(Base):
    __tablename__ = 'merchant_billing_accounts'
    merchant_id = Column(String(36), ForeignKey('merchants.id'), primary_key=True)
    customer_id = Column(String(128), unique=True, nullable=True)
    subscription_id = Column(String(128), unique=True, nullable=True)
    price_id = Column(String(128), nullable=True)
    plan = Column(String(24), nullable=True)
    status = Column(String(32), nullable=False, default='none')
    paid_through = Column(DateTime(timezone=True), nullable=True)
    cancel_at_period_end = Column(Boolean, nullable=False, default=False)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class BusinessBillingCheckout(Base):
    __tablename__ = 'merchant_billing_checkouts'
    session_id = Column(String(160), primary_key=True)
    merchant_id = Column(String(36), ForeignKey('merchants.id'), nullable=False, index=True)
    staff_id = Column(String(36), ForeignKey('merchant_staff.id'), nullable=False)
    customer_id = Column(String(128), nullable=False)
    price_id = Column(String(128), nullable=False)
    plan = Column(String(24), nullable=False)
    subscription_id = Column(String(128), unique=True, nullable=True)
    state = Column(String(20), nullable=False, default='open')
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class BusinessBillingEvent(Base):
    __tablename__ = 'merchant_billing_events'
    event_id = Column(String(160), primary_key=True)
    event_type = Column(String(100), nullable=False)
    processed_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class BusinessBillingInvoice(Base):
    __tablename__ = 'merchant_billing_invoices'
    invoice_id = Column(String(128), primary_key=True)
    merchant_id = Column(String(36), ForeignKey('merchants.id'), nullable=False, index=True)
    subscription_id = Column(String(128), nullable=False)
    plan = Column(String(24), nullable=False)
    amount_paid = Column(Integer, nullable=False)
    currency = Column(String(3), nullable=False)
    paid_at = Column(DateTime(timezone=True), nullable=False)
    hosted_invoice_url = Column(Text, nullable=True)
    stripe_balance_ids_json = Column(Text, nullable=True)
    settlement_currency = Column(String(3), nullable=True)
    stripe_fee_minor = Column(Integer, nullable=True)
    stripe_net_minor = Column(Integer, nullable=True)
    reconciliation_status = Column(String(32), nullable=False, default='pending')
    fiscal_status = Column(String(32), nullable=False, default='not_configured')


class BusinessBillingEmail(Base):
    __tablename__ = 'merchant_billing_email_outbox'
    id = Column(String(160), primary_key=True)
    invoice_id = Column(String(128), ForeignKey('merchant_billing_invoices.invoice_id'), nullable=False)
    recipient = Column(String(320), nullable=False)
    recipient_role = Column(String(20), nullable=False)
    status = Column(String(20), nullable=False, default='pending')
    attempts = Column(Integer, nullable=False, default=0)
    sent_at = Column(DateTime(timezone=True), nullable=True)


class BusinessPlanDetails(Base):
    __tablename__ = 'merchant_billing_plan_details'
    key = Column(String(24), ForeignKey('merchant_billing_plans.key'), primary_key=True)
    name_ro = Column(String(60), nullable=False)
    description_ro = Column(Text, nullable=False)
    interval = Column(String(12), nullable=False, default='month')
    interval_count = Column(Integer, nullable=False, default=1)
    features_en = Column(Text, nullable=False, default='[]')
    features_ro = Column(Text, nullable=False, default='[]')


class BusinessAIUsage(Base):
    __tablename__ = 'merchant_billing_ai_usage'
    id = Column(String(36), primary_key=True)
    merchant_id = Column(String(36), ForeignKey('merchants.id'), nullable=False, index=True)
    month_key = Column(String(7), nullable=False)
    kind = Column(String(24), nullable=False)
    credits = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
