import json
import logging
import os
import re
from datetime import datetime
from difflib import SequenceMatcher

from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.receipt_item import ReceiptItem
from app.models.external_ocr_request import ExternalOCRRequest
from app.models.split_bill_item_assignment import SplitBillItemAssignment
from app.services.ocr_providers.azure_receipt_provider import AzureReceiptOCRProvider
from app.services.receipt_translation_service import translate_receipt_item_names


MONEY_TOLERANCE = 0.05

LINE_DISCOUNT_KEYWORDS = [
    "reducere",
    "reduceri",
    "discount",
    "promo",
    "promotie",
    "promotion",
    "rabatt",
]

BASKET_DISCOUNT_KEYWORDS = [
    "voucher",
    "coupon",
    "cupon",
    "cod promo",
    "promo code",
    "discount total",
    "reducere totala",
    "reducere total",
    "loyalty",
    "fidelitate",
]

SURCHARGE_KEYWORDS = [
    "service charge",
    "taxa serviciu",
    "serviciu",
    "bacsis",
    "tip",
    "ambalaj",
    "packaging",
    "deposit",
    "garantie",
]



logger = logging.getLogger(__name__)


def _openai_receipt_fallback_enabled() -> bool:
    return os.getenv(
        "OPENAI_RECEIPT_FALLBACK_ENABLED",
        "false",
    ).strip().lower() in {"1", "true", "yes", "on"}


def _run_openai_receipt_fallback(
    db: Session,
    document_id: int,
    azure_error: Exception | str,
) -> dict:
    logger.warning(
        "Azure receipt OCR failed for document_id=%s; trying OpenAI fallback. "
        "Azure error: %s",
        document_id,
        azure_error,
    )

    try:
        # Lazy import avoids a circular import: the OpenAI direct service
        # deliberately reuses this module's existing normalization helpers.
        from app.services.openai_receipt_direct_service import (
            process_document_with_openai_receipt_direct,
        )

        result = process_document_with_openai_receipt_direct(
            db=db,
            document_id=document_id,
            reason="azure_receipt_ocr_fallback",
        )
        result["primary_provider"] = "azure_receipt"
        result["fallback_used"] = True
        return result

    except Exception as openai_error:
        raise ValueError(
            "Azure Receipt OCR failed and OpenAI fallback also failed. "
            f"Azure: {azure_error}; OpenAI: {openai_error}"
        ) from openai_error

def model_to_dict(model):
    if hasattr(model, "model_dump"):
        return model.model_dump(mode="json")

    if hasattr(model, "dict"):
        return model.dict()

    return model


def normalize_text(value: str | None) -> str:
    if not value:
        return ""

    return (
        str(value)
        .strip()
        .lower()
        .replace("ă", "a")
        .replace("â", "a")
        .replace("î", "i")
        .replace("ș", "s")
        .replace("ş", "s")
        .replace("ț", "t")
        .replace("ţ", "t")
    )


def safe_float(value, default: float = 0.0) -> float:
    if value is None:
        return default

    try:
        return float(value)
    except Exception:
        return default


def parse_money_from_text(text: str | None) -> float | None:
    """
    Extract the last money-like number from a raw OCR line.

    Examples:
        "REDUCERE 21,41" -> 21.41
        "Discount - 5.00 RON" -> -5.00
    """
    if not text:
        return None

    matches = re.findall(r"[-+]?\s*\d+(?:[.,]\d{1,2})?", str(text))

    if not matches:
        return None

    candidate = matches[-1].replace(" ", "").replace(",", ".")

    try:
        return float(candidate)
    except ValueError:
        return None


def classify_receipt_line(
    name: str | None,
    total_price: float | None = None,
    unit_price: float | None = None,
) -> str:
    """
    Classify a structured/raw receipt line without assuming that every
    adjustment belongs to the previous item.

    Returns:
        product
        line_discount
        basket_discount
        surcharge
        unknown_adjustment
    """
    normalized = normalize_text(name)

    # Receipt-level VAT/tax breakdowns are normally *informational*, already
    # included in product prices. They must never become extra split items.
    if re.match(r"^(?:tva|vat|tax\s+included|taxe\s+incluse|total\s+tva)(?:\b|\s*[:=])", normalized):
        return "tax_summary"

    # Refundable bottle deposits are real payable receipt lines (e.g. Romania's
    # SGR "GARANTIE PET"), not VAT or proportional adjustments.
    if re.match(r"^(?:garantie\s+(?:pet|sgr|ambalaj)|sgr\s+(?:garantie|deposit)|pet\s+deposit|bottle\s+deposit|pfand)(?:\b|\s*[:=])", normalized):
        return "product"

    # Match *entire adjustment labels*, not substrings inside product names.
    # In particular "tip", "serviciu", and "ambalaj" as bare substrings led
    # to normal purchased lines being reclassified as service charges.
    if re.match(r"^(?:service\s+charge|taxa\s+(?:de\s+)?serviciu|bacsis|tip|gratuity|taxa\s+ambalaj|packaging\s+fee|service\s+fee|deposit\s+fee|garantie\s+ambalaj)(?:\b|\s*[:=])", normalized):
        return "surcharge"
    if re.match(r"^(?:voucher|coupon|cupon|cod\s+promo|promo\s+code|discount\s+total|reducere\s+totala|reducere\s+total|loyalty\s+discount|reducere\s+fidelitate)(?:\b|\s*[:=])", normalized):
        return "basket_discount"
    if re.match(r"^(?:reducere|reduceri|reduc\.?|reducer\.?|discount|promo(?:tie|tion)?|rabatt)(?:\b|\s*[:=])", normalized):
        return "line_discount"

    numeric_total = safe_float(total_price, 0.0)
    numeric_unit = (
        safe_float(unit_price, 0.0)
        if unit_price is not None
        else None
    )

    # A negative amount with no descriptive keyword is an adjustment,
    # but we do not guess whether it is item-level or basket-level.
    if numeric_total < 0 or (
        numeric_unit is not None and numeric_unit < 0
    ):
        return "unknown_adjustment"

    return "product"


def adjustment_amount(
    total_price: float | None,
    unit_price: float | None,
    adjustment_type: str,
) -> float:
    """
    Normalize an adjustment sign:
      discounts -> negative
      surcharges -> positive
    """
    source = safe_float(total_price, 0.0)

    if source == 0 and unit_price is not None:
        source = safe_float(unit_price, 0.0)

    if adjustment_type in {
        "line_discount",
        "basket_discount",
        "unknown_adjustment",
    }:
        return -abs(source)

    if adjustment_type == "surcharge":
        return abs(source)

    return source


def can_attach_line_adjustment(
    item: dict | None,
    amount: float,
) -> bool:
    """
    Only attach a line-level discount when it is financially plausible.

    We still require explicit line-discount evidence elsewhere; this function
    is only the numeric safety check.
    """
    if not item:
        return False

    original_total = abs(
        safe_float(item.get("original_total_price"), 0.0)
    )

    if original_total <= 0:
        return False

    discount = abs(amount)

    if discount <= MONEY_TOLERANCE:
        return False

    # A line discount should not make the product negative.
    if discount > original_total + MONEY_TOLERANCE:
        return False

    return True


def _format_item_name(item: dict) -> str:
    """Product identity is never polluted by prorated taxes/adjustments.

    Price effects from verified discount/service-charge lines remain in the
    monetary fields and audit metadata, not in a fabricated product label.
    """
    return str(item["base_name"]).strip()


def _apply_adjustment_to_item(
    item: dict,
    amount: float,
    *,
    source_name: str,
    source: str,
) -> None:
    item["line_adjustment_total"] = round(
        safe_float(item.get("line_adjustment_total"), 0.0)
        + amount,
        2,
    )

    item["total_price"] = round(
        safe_float(item.get("total_price"), 0.0)
        + amount,
        2,
    )

    quantity = safe_float(item.get("quantity"), 1.0)

    if quantity:
        item["unit_price"] = round(
            item["total_price"] / quantity,
            2,
        )

    item.setdefault("applied_adjustments", []).append(
        {
            "type": "line_discount" if amount < 0 else "line_adjustment",
            "name": source_name,
            "amount": round(amount, 2),
            "source": source,
        }
    )


def build_receipt_structure(
    raw_items: list,
    default_currency: str = "RON",
) -> dict:
    """
    Build split-bill friendly products while preserving adjustment semantics.

    Rules:
    - Explicit item-level discounts may be attached to the previous product.
    - Explicit voucher/coupon/global discounts are kept as basket adjustments.
    - Surcharges/tips/service charges are basket adjustments.
    - Unlabelled negative values are not guessed; they remain unresolved.
    """
    items: list[dict] = []
    basket_adjustments: list[dict] = []
    unresolved_adjustments: list[dict] = []
    applied_adjustments: list[dict] = []

    last_product_index: int | None = None

    for raw_item in raw_items:
        name = raw_item.name or "Unknown item"
        currency = raw_item.currency or default_currency or "RON"
        quantity = safe_float(raw_item.quantity, 1.0)
        unit_price = (
            safe_float(raw_item.unit_price)
            if raw_item.unit_price is not None
            else None
        )
        total_price = safe_float(raw_item.total_price, 0.0)

        line_type = classify_receipt_line(
            name=name,
            total_price=total_price,
            unit_price=unit_price,
        )

        if line_type == "tax_summary":
            continue

        if line_type == "product":
            items.append(
                {
                    "base_name": name,
                    "name": name,
                    "quantity": quantity,
                    "unit_price": unit_price,
                    "original_total_price": total_price,
                    "total_price": total_price,
                    "currency": currency,
                    "line_adjustment_total": 0.0,
                    "basket_adjustment_total": 0.0,
                    "applied_adjustments": [],
                }
            )
            last_product_index = len(items) - 1
            continue

        amount = adjustment_amount(
            total_price=total_price,
            unit_price=unit_price,
            adjustment_type=line_type,
        )

        if line_type == "line_discount":
            previous_item = (
                items[last_product_index]
                if last_product_index is not None
                else None
            )

            if can_attach_line_adjustment(previous_item, amount):
                _apply_adjustment_to_item(
                    previous_item,
                    amount,
                    source_name=name,
                    source="azure_structured",
                )

                applied_adjustments.append(
                    {
                        "type": "line_discount",
                        "name": name,
                        "amount": round(amount, 2),
                        "target_item": previous_item["base_name"],
                        "source": "azure_structured",
                    }
                )
            else:
                unresolved_adjustments.append(
                    {
                        "type": "line_discount",
                        "name": name,
                        "amount": round(amount, 2),
                        "reason": "No safe product association found.",
                        "source": "azure_structured",
                    }
                )

            continue

        if line_type in {"basket_discount", "surcharge"}:
            basket_adjustments.append(
                {
                    "type": line_type,
                    "name": name,
                    "amount": round(amount, 2),
                    "currency": currency,
                    "source": "azure_structured",
                }
            )
            continue

        unresolved_adjustments.append(
            {
                "type": "unknown_adjustment",
                "name": name,
                "amount": round(amount, 2),
                "reason": (
                    "Negative/unusual adjustment detected without enough "
                    "evidence to associate it safely."
                ),
                "source": "azure_structured",
            }
        )

    return {
        "items": items,
        "basket_adjustments": basket_adjustments,
        "unresolved_adjustments": unresolved_adjustments,
        "applied_adjustments": applied_adjustments,
    }


def _normalize_match_text(value: str | None) -> str:
    text = normalize_text(value)

    # Remove prices and punctuation that often appear in raw OCR lines.
    text = re.sub(r"[-+]?\d+(?:[.,]\d{1,2})?", " ", text)
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    return text


def _similarity(left: str, right: str) -> float:
    left_n = _normalize_match_text(left)
    right_n = _normalize_match_text(right)

    if not left_n or not right_n:
        return 0.0

    if left_n in right_n or right_n in left_n:
        return 1.0

    return SequenceMatcher(
        None,
        left_n,
        right_n,
    ).ratio()


def _raw_adjustment_candidates(raw_text: str) -> list[dict]:
    candidates = []

    for index, raw_line in enumerate((raw_text or "").splitlines()):
        line = raw_line.strip()

        if not line:
            continue

        parsed_amount = parse_money_from_text(line)

        if parsed_amount is None:
            continue

        line_type = classify_receipt_line(
            name=line,
            total_price=parsed_amount,
            unit_price=None,
        )

        if line_type in {"product", "tax_summary"}:
            continue

        amount = adjustment_amount(
            total_price=parsed_amount,
            unit_price=None,
            adjustment_type=line_type,
        )

        candidates.append(
            {
                "raw_line_index": index,
                "raw_line": line,
                "type": line_type,
                "amount": round(amount, 2),
            }
        )

    return candidates


def _match_products_to_raw_lines(
    raw_text: str,
    items: list[dict],
) -> dict[int, int]:
    """
    Map product indexes to the most likely raw OCR line indexes.
    """
    raw_lines = [
        line.strip()
        for line in (raw_text or "").splitlines()
    ]

    result: dict[int, int] = {}
    used_line_indexes: set[int] = set()

    for item_index, item in enumerate(items):
        best_line_index = None
        best_score = 0.0

        for raw_index, raw_line in enumerate(raw_lines):
            if raw_index in used_line_indexes:
                continue

            score = _similarity(
                item.get("base_name", ""),
                raw_line,
            )

            if score > best_score:
                best_score = score
                best_line_index = raw_index

        # Conservative threshold: only use a mapping when the textual
        # evidence is reasonably strong.
        if best_line_index is not None and best_score >= 0.58:
            result[item_index] = best_line_index
            used_line_indexes.add(best_line_index)

    return result


def _has_matching_item_adjustment(
    item: dict,
    amount: float,
) -> bool:
    target = round(abs(amount), 2)

    for adjustment in item.get("applied_adjustments", []):
        existing = round(
            abs(safe_float(adjustment.get("amount"), 0.0)),
            2,
        )

        if abs(existing - target) <= MONEY_TOLERANCE:
            return True

    return False


def _has_matching_basket_adjustment(
    basket_adjustments: list[dict],
    amount: float,
    adjustment_type: str,
) -> bool:
    target = round(abs(amount), 2)

    for adjustment in basket_adjustments:
        if adjustment.get("type") != adjustment_type:
            continue

        existing = round(
            abs(safe_float(adjustment.get("amount"), 0.0)),
            2,
        )

        if abs(existing - target) <= MONEY_TOLERANCE:
            return True

    return False


def _find_raw_target_item(
    candidate_line: int,
    product_line_map: dict[int, int],
) -> int | None:
    possible_targets = []

    for item_index, product_line in product_line_map.items():
        if product_line >= candidate_line:
            continue

        distance = candidate_line - product_line

        # A line-level discount is normally directly below or close to
        # the product it modifies. Keep this deliberately conservative.
        if distance <= 3:
            possible_targets.append(
                (distance, item_index)
            )

    if not possible_targets:
        return None

    possible_targets.sort()
    return possible_targets[0][1]


def recover_missing_adjustments_from_raw_text(
    raw_text: str,
    structure: dict,
) -> None:
    """
    Recover explicit adjustments visible in raw Azure OCR text but missing
    from Azure's structured Items collection.

    Important:
    - We only recover when the raw text explicitly looks like an adjustment.
    - We do not infer an adjustment merely because totals differ.
    - Line discounts are de-duplicated against the adjustment already
      attached to the *same product*. This matters when two products have
      identical discount amounts.
    - Item-level recovery is attached only when a matching product line
      immediately precedes the discount within a small OCR distance.
    """
    if not raw_text:
        return

    items = structure["items"]
    applied_adjustments = structure["applied_adjustments"]
    basket_adjustments = structure["basket_adjustments"]
    unresolved_adjustments = structure["unresolved_adjustments"]

    candidates = _raw_adjustment_candidates(raw_text)
    product_line_map = _match_products_to_raw_lines(
        raw_text=raw_text,
        items=items,
    )

    for candidate in candidates:
        amount = candidate["amount"]
        candidate_type = candidate["type"]

        if candidate_type == "line_discount":
            target_index = _find_raw_target_item(
                candidate_line=candidate["raw_line_index"],
                product_line_map=product_line_map,
            )

            if target_index is not None:
                target_item = items[target_index]

                # If Azure structured Items already supplied the same
                # discount for this exact product, this raw line is only
                # corroborating evidence, not another discount.
                if _has_matching_item_adjustment(
                    target_item,
                    amount,
                ):
                    continue

                if can_attach_line_adjustment(
                    target_item,
                    amount,
                ):
                    _apply_adjustment_to_item(
                        target_item,
                        amount,
                        source_name=candidate["raw_line"],
                        source="azure_raw_text",
                    )

                    applied_adjustments.append(
                        {
                            "type": "line_discount",
                            "name": candidate["raw_line"],
                            "amount": round(amount, 2),
                            "target_item": target_item["base_name"],
                            "source": "azure_raw_text",
                        }
                    )
                    continue

            unresolved_adjustments.append(
                {
                    "type": "line_discount",
                    "name": candidate["raw_line"],
                    "amount": round(amount, 2),
                    "reason": (
                        "Explicit discount exists in raw OCR text, but no "
                        "safe product association was found."
                    ),
                    "source": "azure_raw_text",
                }
            )
            continue

        if candidate_type in {"basket_discount", "surcharge"}:
            if _has_matching_basket_adjustment(
                basket_adjustments=basket_adjustments,
                amount=amount,
                adjustment_type=candidate_type,
            ):
                continue

            basket_adjustments.append(
                {
                    "type": candidate_type,
                    "name": candidate["raw_line"],
                    "amount": round(amount, 2),
                    "currency": (
                        items[0]["currency"]
                        if items
                        else "RON"
                    ),
                    "source": "azure_raw_text",
                }
            )
            continue

        unresolved_adjustments.append(
            {
                "type": candidate_type,
                "name": candidate["raw_line"],
                "amount": round(amount, 2),
                "reason": (
                    "Adjustment exists in raw OCR text but could not be "
                    "classified or associated safely."
                ),
                "source": "azure_raw_text",
            }
        )

def apply_basket_adjustments_proportionally(
    structure: dict,
    receipt_total: float | None = None,
) -> None:
    """
    Apply only *explicitly classified* basket-level adjustments across
    products proportionally.

    This is different from using the receipt total difference as a discount:
    no adjustment is invented. It must already be present in structured or
    raw OCR evidence.
    """
    items = structure["items"]
    basket_adjustments = structure["basket_adjustments"]

    if not items or not basket_adjustments:
        return

    base_net = round(sum(safe_float(item.get("total_price"), 0.0) for item in items), 2)
    if receipt_total is not None:
        needed = round(float(receipt_total) - base_net, 2)
        if abs(needed) <= MONEY_TOLERANCE:
            # E.g. VAT breakdown and "service" text can be merely descriptive.
            # Totals already reconcile; never double-add the basket charges.
            structure["ignored_basket_adjustments"] = basket_adjustments[:]
            return
        # Only distribute an explicitly extracted set that *matches* the
        # receipt-level delta. Never invent a balancing amount or blindly add
        # every candidate (including repeated OCR lines).
        from itertools import combinations
        selected = None
        if len(basket_adjustments) <= 14:
            for n in range(1, len(basket_adjustments) + 1):
                for group in combinations(basket_adjustments, n):
                    if abs(sum(safe_float(a.get("amount")) for a in group) - needed) <= MONEY_TOLERANCE:
                        selected = list(group)
                        break
                if selected is not None:
                    break
        if selected is None:
            structure["unresolved_adjustments"].append({
                "type": "basket_reconciliation", "amount": needed,
                "reason": "No explicitly verified receipt adjustments reconcile to the payable total.",
                "source": "validation"})
            return
        structure["ignored_basket_adjustments"] = [a for a in basket_adjustments if a not in selected]
        basket_adjustments = selected
        structure["applied_basket_adjustments"] = selected

    # Receipt-level charges remain their OWN receipt line. Distributing them
    # into product prices fabricated "Taxa/Ajustare bon" prices and even
    # concealed missing SGR/PET deposits. Do not alter product identity/prices.
    # Basket discounts must similarly stay separate unless explicitly attached
    # to a particular product by the OCR parser above.
    for adjustment in basket_adjustments:
        amount = round(safe_float(adjustment.get("amount"), 0.0), 2)
        if abs(amount) <= MONEY_TOLERANCE:
            continue
        name = str(adjustment.get("name") or "Receipt adjustment").strip()
        items.append({
            "base_name": name, "name": name, "quantity": 1.0,
            "unit_price": amount, "original_total_price": amount,
            "total_price": amount,
            "currency": str(adjustment.get("currency") or items[0].get("currency") or "RON"),
            "line_adjustment_total": 0.0, "basket_adjustment_total": 0.0,
            "applied_adjustments": [],
        })


def finalize_receipt_items(structure: dict) -> list[dict]:
    finalized = []

    for item in structure["items"]:
        item["name"] = _format_item_name(item)

        finalized.append(
            {
                "name": item["name"],
                "quantity": item["quantity"],
                "unit_price": item["unit_price"],
                "total_price": item["total_price"],
                "currency": item["currency"],
                "original_total_price": item["original_total_price"],
                "line_adjustment_total": item["line_adjustment_total"],
                "basket_adjustment_total": item["basket_adjustment_total"],
                "applied_adjustments": item["applied_adjustments"],
            }
        )

    return finalized


def _validation_status(
    items_total: float,
    receipt_total: float,
    unresolved_adjustments: list[dict],
) -> str:
    difference = round(items_total - receipt_total, 2)

    if abs(difference) <= MONEY_TOLERANCE:
        if unresolved_adjustments:
            return "valid_with_unresolved_metadata"

        return "valid"

    if difference > 0:
        return "unresolved_discount_or_missing_adjustment"

    return "unresolved_charge_or_missing_item"


def process_document_with_azure_receipt_direct(
    db: Session,
    document_id: int,
    *, review_data: bytes | None = None,
) -> dict:
    document = (
        db.query(Document)
        .filter(Document.id == document_id)
        .first()
    )

    if not document:
        raise ValueError("Document not found.")

    if not document.case_id:
        raise ValueError("Document is not linked to a case.")

    provider = AzureReceiptOCRProvider()

    if not provider.is_configured():
        azure_error = (
            "Azure Receipt OCR provider is not configured. "
            "Check AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT and "
            "AZURE_DOCUMENT_INTELLIGENCE_KEY."
        )

        if _openai_receipt_fallback_enabled():
            return _run_openai_receipt_fallback(
                db=db,
                document_id=document_id,
                azure_error=azure_error,
            )

        raise ValueError(azure_error)

    external_request = ExternalOCRRequest(
        document_id=document.id,
        case_id=document.case_id,
        reason="direct_azure_receipt_ocr",
        provider_status="processing",
        preferred_provider="azure_receipt",
        local_confidence=None,
        local_name_quality=None,
        local_detected_total=None,
        local_receipt_total=None,
        error_message=None,
    )

    db.add(external_request)
    db.commit()
    db.refresh(external_request)

    started_at = datetime.utcnow()

    try:
        result = provider.process_document(
            document=document,
            request=external_request
        )

        result_dict = model_to_dict(result)
        raw_ocr_text = getattr(
            provider,
            "last_raw_content",
            "",
        ) or ""
        from app.services.receipt_identity import extract_from_text
        receipt_identity=extract_from_text(raw_ocr_text)

        existing_item_ids = [
            item_id
            for item_id, in db.query(ReceiptItem.id)
            .filter(ReceiptItem.document_id == document.id)
            .all()
        ]

        if existing_item_ids:
            db.query(SplitBillItemAssignment).filter(
                SplitBillItemAssignment.receipt_item_id.in_(
                    existing_item_ids
                )
            ).delete(synchronize_session=False)

        db.query(ReceiptItem).filter(
            ReceiptItem.document_id == document.id
        ).delete(synchronize_session=False)

        from app.services.receipt_recovery import cents, consistent, verified_replacement, has_discount, conflicting_rows

        def resolve(candidate, raw_text):
            structure = build_receipt_structure(
                raw_items=candidate.items,
                default_currency=candidate.currency or "RON",
            )

            # Azure may omit a visible discount/adjustment from structured Items.
            # Recover only adjustments explicitly present in raw OCR text.
            recover_missing_adjustments_from_raw_text(
                raw_text=raw_text,
                structure=structure,
            )

            # Explicit basket-level adjustments are allocated proportionally so
            # selectable split-bill items still reconcile to the receipt total.
            apply_basket_adjustments_proportionally(
                structure=structure, receipt_total=float(candidate.receipt_total or 0),
            )

            net_items = finalize_receipt_items(
                structure=structure,
            )

            return structure, net_items

        structure, net_items = resolve(result, raw_ocr_text)
        discount_detected = has_discount(structure)
        recovery = 'structured'
        target = result.receipt_total
        conflict = False
        first_pages = getattr(provider, 'last_pages', [])
        from app.services.receipt_checks import columns, checked_rows, photo_band
        evidence = band = None
        # Always compare the printed columns before accepting a balanced scan.
        # A second provider call is only needed if the first pass fails.
        for attempt in range(2):
            try:
                if attempt:
                    if review_data and result.provider == 'azure_receipt':
                        if conflict and checked_rows(evidence, target, result.currency or 'RON'):
                            # Already enough independent evidence for a manual comparison.
                            # Leave conflict set so the rows cannot silently become a saved bill.
                            logger.info('Core receipt review using checked printed amounts')
                            break
                        from app.services.receipt_vision import can_verify
                        if can_verify(review_data, target):
                            # offer_review checks printed evidence before any Vision request.
                            logger.info('Core receipt deferred to independent review')
                            break
                    candidate = provider.process_document(document=document, request=external_request, retry=True)
                    if cents(candidate.receipt_total) != cents(target) or candidate.currency != result.currency:
                        break
                    layout, items = resolve(candidate, provider.last_raw_content)
                else:
                    candidate, layout, items = result, structure, net_items
                try:
                    pages = getattr(provider, 'last_pages', [])
                    if not attempt:
                        band = photo_band(pages)
                    candidate_rows = columns(pages, target)
                    if candidate_rows and (not evidence or checked_rows(candidate_rows,target,result.currency)):
                        evidence = candidate_rows
                except (TypeError, ValueError, AttributeError, ArithmeticError, KeyError):
                    logger.info('Independent price column unavailable')
                try:
                    rows = verified_replacement(getattr(provider, 'last_pages', []), target,
                                                result.currency or 'RON', items, layout)
                except (TypeError, ValueError, AttributeError, ArithmeticError, KeyError) as exc:
                    logger.warning('Printed row check unavailable (%s)', type(exc).__name__)
                    rows = []
                if evidence and not rows and not consistent(items,target) and checked_rows(evidence,target,result.currency):
                    # Trust this only as a review proposal, never silently save it.
                    conflict = True
                    break
                if not rows and consistent(items, target):
                    if conflicting_rows(getattr(provider, 'last_pages', []), items, layout):
                        conflict = True
                        continue
                    # A second balanced sum alone cannot disprove conflicting
                    # printed details. Require a verified layout or manual review.
                    if conflict and attempt:
                        continue
                if rows or consistent(items, target):
                    conflict = False
                    discount_detected = has_discount(layout)
                    if attempt:
                        result_dict = model_to_dict(candidate)
                        raw_ocr_text = provider.last_raw_content
                    if rows:
                        net_items = rows
                        structure = build_receipt_structure([], result.currency or 'RON')
                        recovery = 'printed_retry' if attempt else 'printed'
                    elif attempt:
                        structure, net_items = layout, items
                        recovery = 'retry'
                    break
            except Exception as exc:
                logger.warning('Receipt verification pass %s unavailable (%s)', attempt+1, type(exc).__name__)
        # A partial correction must never authorize saving. If neither attempt
        # reconciles, keep the better printed evidence for manual review.
        if target and not consistent(net_items, target) and not discount_detected:
            from app.services.receipt_recovery import receipt_columns
            try:
                draft = receipt_columns(first_pages, result.currency or 'RON', net_items, structure)
                def gap(lines):
                    return abs(sum(cents(i['total_price']) for i in lines) - cents(target))
                if draft and 0 < gap(draft) < gap(net_items):
                    net_items = draft
                    conflict = True
                    recovery = 'columns_for_review'
            except (TypeError, ValueError, AttributeError, ArithmeticError, KeyError) as exc:
                logger.warning('Receipt column review unavailable (%s)', type(exc).__name__)
        logger.info('Receipt verification method=%s rows=%d balanced=%s',
                    recovery, len(net_items), consistent(net_items, target))

        saved_items = []

        receipt_total = round(float(result.receipt_total or 0), 2)
        is_valid = not conflict and consistent(net_items, receipt_total)
        translation = None
        if is_valid and net_items:
            translation = translate_receipt_item_names(list(dict.fromkeys(
                item["name"] for item in net_items
            )))
            if translation.error:
                logger.info('Receipt translation unavailable')

        for net_item in net_items:
            item = ReceiptItem(
                case_id=document.case_id,
                document_id=document.id,
                name=net_item["name"],
                translated_name=translation.translated_names.get(net_item["name"]) if translation else None,
                source_language=translation.source_language if translation else None,
                quantity=net_item["quantity"],
                unit_price=net_item["unit_price"],
                total_price=net_item["total_price"],
                currency=net_item["currency"],
                selected_by_user=False,
            )

            db.add(item)
            saved_items.append(item)

        items_total = round(
            sum(
                float(item.total_price or 0)
                for item in saved_items
            ),
            2,
        )

        signed_difference = round(
            items_total - receipt_total,
            2,
        )

        total_difference = round(
            abs(signed_difference),
            2,
        )

        validation_status = _validation_status(
            items_total=items_total,
            receipt_total=receipt_total,
            unresolved_adjustments=structure["unresolved_adjustments"],
        )

        warnings = []

        if conflict:
            validation_status = 'check_printed_items'
            warnings.append('Check merged descriptions, repeated items and printed unit prices.')
        elif not is_valid:
            warnings.append(
                "Receipt total does not match the sum of resolved items. "
                "Pruvs did not invent a missing discount or charge."
            )

        if structure["unresolved_adjustments"]:
            warnings.append(
                f"{len(structure['unresolved_adjustments'])} adjustment(s) "
                "could not be associated safely."
            )

        document.document_type = "receipt"
        document.ocr_text = "\n".join(
            f"{item.name} {item.total_price:+.2f} {item.currency}"
            for item in saved_items
        )

        audit_payload = {
            "recovery_method": recovery,
            "discount_detected": discount_detected,
            "provider_result": result_dict,
            "raw_ocr_text": raw_ocr_text,
            "adjustments": {
                "applied": structure["applied_adjustments"],
                "basket": structure.get("applied_basket_adjustments", []),
                "ignored_basket": structure.get("ignored_basket_adjustments", []),
                "unresolved": structure["unresolved_adjustments"],
            },
            "validation": {
                "receipt_total": receipt_total,
                "items_total": items_total,
                "signed_difference": signed_difference,
                "status": validation_status,
            },
        }

        external_request.provider_status = "completed"
        external_request.external_result_json = json.dumps(
            audit_payload,
            ensure_ascii=False,
            default=str,
        )
        external_request.error_message = None

        db.commit()

        for item in saved_items:
            db.refresh(item)

        duration_ms = int(
            (datetime.utcnow() - started_at).total_seconds() * 1000
        )

        return {
            "document_id": document.id,
            "case_id": document.case_id,
            "external_ocr_request_id": external_request.id,
            "provider": result.provider,
            "provider_status": external_request.provider_status,
            "duration_ms": duration_ms,
            "merchant_name": result.merchant_name,
            "receipt_identity":receipt_identity,
            "items_replaced": True,
            "_receipt_columns": evidence if not is_valid else None,
            "_photo_band": band if not is_valid else None,
            "discount_detected": discount_detected,
            "items_count": len(saved_items),
            "receipt_total": receipt_total,
            "items_total": items_total,
            "signed_difference": signed_difference,
            "total_difference": total_difference,
            "is_valid": is_valid,
            "validation_status": validation_status,
            "currency": result.currency or "RON",
            "provider_confidence": result.provider_confidence,
            "warnings": warnings,
            "adjustments": {
                "applied": structure["applied_adjustments"],
                "basket": structure.get("applied_basket_adjustments", []),
                "ignored_basket": structure.get("ignored_basket_adjustments", []),
                "unresolved": structure["unresolved_adjustments"],
            },
            "items": [
                {
                    "id": item.id,
                    "case_id": item.case_id,
                    "document_id": item.document_id,
                    "name": item.name,
                    "translated_name": item.translated_name,
                    "source_language": item.source_language,
                    "quantity": item.quantity,
                    "unit_price": item.unit_price,
                    "total_price": item.total_price,
                    "currency": item.currency,
                    "selected_by_user": item.selected_by_user,
                    "created_at": item.created_at,
                }
                for item in saved_items
            ],
        }

    except Exception as error:
        external_request.provider_status = "failed"
        external_request.error_message = str(error)

        db.commit()

        if _openai_receipt_fallback_enabled():
            return _run_openai_receipt_fallback(
                db=db,
                document_id=document_id,
                azure_error=error,
            )

        raise ValueError(f"Azure Receipt OCR failed: {error}")
