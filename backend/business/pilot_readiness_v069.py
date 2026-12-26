"""Authenticated, read-only v0.6.9 receipt pilot readiness.

No migration is ever executed in an HTTP request. This diagnostic reveals
boolean readiness only, never connection strings, keys or customer data.
"""
import os

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .db import engine, get_db
from .models import Program, Staff
from .schema_readiness import check_schema
from .security import merchant_actor

router = APIRouter(tags=['Receipt pilot readiness'])


def _on(name):
    return os.getenv(name, '').strip().lower() == 'true'


def summarize_readiness(checks, *, receipts_enabled, codes_enabled,
                        merchant_allowed, evidence_required):
    checks = {name: bool(checks.get(name)) for name in (
        'campaign_media', 'customer_codes', 'discount_reconciliation',
        'program_scoped_pilot_approval'
    )}
    requirements = {
        'business_receipt_pilot': bool(receipts_enabled),
        'customer_claim_codes': bool(codes_enabled),
        'merchant_allowlisted': bool(merchant_allowed),
        'consented_receipt_review_required': bool(evidence_required),
        'campaign_media_migrated': checks['campaign_media'],
        'customer_codes_migrated': checks['customer_codes'],
        'reward_reconciliation_migrated': checks['discount_reconciliation'],
        'program_scoped_approval_migrated': checks['program_scoped_pilot_approval'],
    }
    blocked = [name for name, passed in requirements.items() if not passed]
    return {
        'status': 'ready' if not blocked else 'not_ready',
        'receipt_review_ready': not blocked,
        'requirements': requirements,
        'blocked_by': blocked,
        'notice': ('No database changes were made by this check. '
                   'Run and validate additive migrations only after staging backup.'),
    }


def require_reward_schema(db: Session):
    """Stop audited reward writes clearly until Business b10 is installed."""
    try:
        checks = check_schema(db.connection())
    except Exception:
        checks = {}
    if not checks.get('discount_reconciliation'):
        raise HTTPException(503,
            'Reward confirmation is unavailable: Business staging discount '
            'reconciliation migration is not ready.')


def merchant_receipt_report(db, merchant_id, program_id=None):
    from .pilot_enrollment_v0612 import (
        db_mode_enabled, tables_ready, merchant_pilot_allowed,
        program_scope_tables_ready, program_pilot_allowed,
    )
    try:
        flags = check_schema(db.connection())
        database_mode = db_mode_enabled()
        if database_mode and program_id:
            permission_schema_ready = tables_ready(db) and program_scope_tables_ready(db)
            program = db.get(Program, program_id)
            scope_matches = bool(program and program.merchant_id == merchant_id)
            allowed = (permission_schema_ready and scope_matches
                       and program_pilot_allowed(db, program))
        else:
            permission_schema_ready = tables_ready(db) if database_mode else True
            allowed = (permission_schema_ready and merchant_pilot_allowed(db, merchant_id)
                       if not database_mode else False)
    except Exception:
        flags = {}
        database_mode = db_mode_enabled()
        permission_schema_ready = False
        allowed = False
    report = summarize_readiness(
        flags, receipts_enabled=_on('PRUVS_BUSINESS_RECEIPT_PILOT_ENABLED'),
        codes_enabled=_on('PRUVS_BUSINESS_CUSTOMER_CODES_V12_ENABLED'),
        merchant_allowed=allowed, evidence_required=_on('PRUVS_BUSINESS_V06_REQUIRE_EVIDENCE'))
    report['enrollment_mode'] = 'database' if database_mode else 'legacy'
    report['merchant_pilot_schema_ready'] = permission_schema_ready
    report['program_id'] = program_id
    report['program_scoped'] = bool(program_id and database_mode)
    if database_mode and not program_id:
        report['blocked_by'] = list(dict.fromkeys(report['blocked_by'] + ['program_id_required']))
        report['status'] = 'not_ready'
        report['receipt_review_ready'] = False
    if database_mode and program_id and not allowed:
        report['blocked_by'] = list(dict.fromkeys(report['blocked_by'] + ['program_approval_required']))
        report['status'] = 'not_ready'
        report['receipt_review_ready'] = False
    if not permission_schema_ready:
        report['requirements']['merchant_pilot_migrated'] = False
        report['blocked_by'].append('merchant_pilot_migrated')
        report['status'] = 'not_ready'
        report['receipt_review_ready'] = False
    return report


def acquisition_gate_enabled():
    from .pilot_enrollment_v0612 import db_mode_enabled
    return db_mode_enabled() or _on('PRUVS_BUSINESS_RECEIPT_PILOT_ENABLED') or _on('PRUVS_BUSINESS_CUSTOMER_CODES_V12_ENABLED')


def merchant_acquisition_ready(db, merchant_id, program_id=None):
    return not acquisition_gate_enabled() or merchant_receipt_report(
        db, merchant_id, program_id)['receipt_review_ready']


def widget_location_bypass_allowed(db, merchant_id, program_id):
    """Home display only: ignore the exact program/location approval blocker.

    Do not bypass missing schema, global pilot configuration, evidence requirements
    or a legacy merchant-level allowlist. Never use this for transaction eligibility.
    """
    if not acquisition_gate_enabled():
        return True
    report = merchant_receipt_report(db, merchant_id, program_id)
    blockers = set(report['blocked_by'])
    return bool(report['program_scoped'] and report['merchant_pilot_schema_ready']
                and blockers and blockers <= {
                    'merchant_allowlisted', 'program_approval_required'
                })


@router.get('/v1/merchant/receipt-pilot/readiness')
def merchant_receipt_readiness(staff: Staff = Depends(merchant_actor),
                                program_id: str | None = None,
                                db: Session = Depends(get_db)):
    return merchant_receipt_report(db, staff.merchant_id, program_id)
