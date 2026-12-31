"""Pharmacy inventory stock movement audit logging and invoice-cancel restoration."""

import re
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import User
from app.modules.pharmacy.model import InventoryBatch, PharmacyStockLog

_BATCH_DESC_RE = re.compile(
    r"^(?P<name>.+?)\s*\(Batch:?\s*(?P<batch>[^,)]+)",
    re.IGNORECASE,
)


def record_stock_log(
    db: AsyncSession,
    *,
    batch: InventoryBatch,
    action: str,
    qty_before: int,
    qty_after: int,
    performed_by_id: Optional[UUID] = None,
    reference_type: Optional[str] = None,
    reference_id: Optional[str] = None,
    notes: Optional[str] = None,
) -> PharmacyStockLog:
    """Attach an immutable stock movement audit entry to the current transaction."""
    log = PharmacyStockLog(
        tenant_id=batch.tenant_id,
        branch_id=batch.branch_id,
        batch_id=batch.id,
        item_code=batch.item_code or "",
        item_name=batch.item_name or "",
        batch_number=batch.batch_number or "",
        action=action,
        qty_delta=int(qty_after) - int(qty_before),
        qty_before=int(qty_before),
        qty_after=int(qty_after),
        reference_type=reference_type,
        reference_id=str(reference_id) if reference_id is not None else None,
        notes=notes,
        performed_by_id=performed_by_id,
    )
    db.add(log)
    return log


async def list_stock_logs(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    branch_id: Optional[UUID] = None,
    batch_id: Optional[UUID] = None,
    item_code: Optional[str] = None,
    batch_number: Optional[str] = None,
    search: Optional[str] = None,
    action: Optional[str] = None,
    limit: int = 100,
) -> List[Dict[str, Any]]:
    """Query tenant-isolated pharmacy stock audit logs with performer names."""
    stmt = (
        select(PharmacyStockLog, User.name.label("performed_by_name"))
        .outerjoin(User, User.id == PharmacyStockLog.performed_by_id)
        .where(PharmacyStockLog.tenant_id == tenant_id)
    )
    if branch_id:
        stmt = stmt.where(
            or_(PharmacyStockLog.branch_id == branch_id, PharmacyStockLog.branch_id.is_(None))
        )
    if batch_id:
        stmt = stmt.where(PharmacyStockLog.batch_id == batch_id)
    if item_code:
        stmt = stmt.where(PharmacyStockLog.item_code == item_code.strip())
    if batch_number:
        stmt = stmt.where(func.lower(PharmacyStockLog.batch_number) == batch_number.strip().lower())
    if action:
        stmt = stmt.where(PharmacyStockLog.action == action.strip().upper())
    if search:
        s = f"%{search.strip().lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(PharmacyStockLog.item_name).like(s),
                func.lower(PharmacyStockLog.item_code).like(s),
                func.lower(PharmacyStockLog.batch_number).like(s),
                func.lower(PharmacyStockLog.reference_id).like(s),
            )
        )

    stmt = stmt.order_by(PharmacyStockLog.created_at.desc()).limit(min(max(limit, 1), 500))
    rows = (await db.execute(stmt)).all()

    return [
        {
            "id": log.id,
            "batch_id": log.batch_id,
            "item_code": log.item_code,
            "item_name": log.item_name,
            "batch_number": log.batch_number,
            "action": log.action,
            "qty_delta": log.qty_delta,
            "qty_before": log.qty_before,
            "qty_after": log.qty_after,
            "reference_type": log.reference_type,
            "reference_id": log.reference_id,
            "notes": log.notes,
            "performed_by_id": log.performed_by_id,
            "performed_by_name": performed_by_name,
            "created_at": log.created_at,
        }
        for log, performed_by_name in rows
    ]


def is_pharmacy_invoice(invoice: Any) -> bool:
    """Return True if an invoice originated from pharmacy dispensing."""
    source = (getattr(invoice, "appointment_source", None) or "").lower()
    src_mod = (getattr(invoice, "source_module", None) or "").lower()
    inv_num = (getattr(invoice, "invoice_number", None) or "").upper()
    return source == "pharmacy" or src_mod == "pharmacy" or inv_num.startswith("INV-PHARM")


async def restore_stock_for_cancelled_invoice(
    db: AsyncSession,
    *,
    invoice: Any,
    cancelled_by: Optional[UUID] = None,
    reason: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Restore batch quantities and record audit entries when a pharmacy invoice is cancelled."""
    if not is_pharmacy_invoice(invoice):
        return []

    restored: List[Dict[str, Any]] = []
    tenant_id = getattr(invoice, "tenant_id", None)
    if not tenant_id:
        return []

    for item in (getattr(invoice, "items", None) or []):
        qty = int(item.get("quantity") or 0)
        if qty <= 0:
            continue

        desc = str(item.get("description") or "").strip()
        match = _BATCH_DESC_RE.match(desc)
        if not match:
            continue

        parsed_name = match.group("name").strip()
        parsed_batch = match.group("batch").strip()
        service_code = str(item.get("service_code") or "").strip()

        stmt = select(InventoryBatch).where(
            InventoryBatch.tenant_id == tenant_id,
            func.lower(func.trim(InventoryBatch.batch_number)) == parsed_batch.lower(),
            func.lower(func.trim(InventoryBatch.item_name)) == parsed_name.lower(),
        )
        if getattr(invoice, "branch_id", None):
            stmt = stmt.where(
                or_(InventoryBatch.branch_id == invoice.branch_id, InventoryBatch.branch_id.is_(None))
            )
        if service_code:
            stmt = stmt.where(InventoryBatch.item_code == service_code)

        batch = (await db.execute(stmt.limit(1))).scalar_one_or_none()
        if not batch:
            continue

        qty_before = int(batch.quantity_available or 0)
        qty_after = qty_before + qty
        batch.quantity_available = qty_after

        note_parts = [f"Auto-restored from cancelled invoice {invoice.invoice_number}"]
        if reason:
            note_parts.append(f"Reason: {reason}")
        record_stock_log(
            db,
            batch=batch,
            action="INVOICE_CANCEL_RESTORE",
            qty_before=qty_before,
            qty_after=qty_after,
            performed_by_id=cancelled_by,
            reference_type="invoice",
            reference_id=invoice.invoice_number,
            notes=" | ".join(note_parts),
        )
        restored.append({
            "batch_id": str(batch.id),
            "item_name": batch.item_name,
            "batch_number": batch.batch_number,
            "quantity_restored": qty,
        })

    return restored
