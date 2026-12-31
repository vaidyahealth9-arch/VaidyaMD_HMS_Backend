from pydantic import BaseModel, ConfigDict
from typing import Optional, Any, List
from uuid import UUID
from datetime import date, datetime

class IndentCreate(BaseModel):
    requesting_department: str = "OPD"
    requested_by_id: Optional[UUID] = None
    urgency: str = "Routine"
    items: List[dict[str, Any]]
    notes: Optional[str] = None
    branch_id: Optional[UUID] = None
    target_branch_id: Optional[UUID] = None
    indent_type: Optional[str] = "INTERNAL"

class IndentStatusUpdate(BaseModel):
    status: str

class PurchaseOrderCreate(BaseModel):
    vendor_name: str
    vendor_gst: Optional[str] = None
    vendor_contact: Optional[str] = None
    total_amount: float
    expected_delivery_date: Optional[date] = None
    items: List[dict[str, Any]]
    notes: Optional[str] = None
    branch_id: Optional[UUID] = None

class GRNCreate(BaseModel):
    invoice_number: str
    vendor_name: str
    total_amount: float
    po_id: Optional[UUID] = None
    invoice_date: Optional[date] = None
    items: List[dict[str, Any]]
    ocr_raw_data: Optional[dict[str, Any]] = None
    verified_by_id: Optional[UUID] = None
    branch_id: Optional[UUID] = None

class DispenseItem(BaseModel):
    item_code: str
    quantity: int
    item_name: Optional[str] = None
    batch_id: Optional[UUID] = None
    batch_number: Optional[str] = None

class DispenseRequest(BaseModel):
    patient_id: UUID
    items: List[DispenseItem]
    doctor_id: Optional[Any] = None
    doctor_name: Optional[str] = None
    referring_doctor: Optional[str] = None
    indent_id: Optional[UUID] = None
    notes: Optional[str] = None
    branch_id: Optional[UUID] = None
    payment_method: Optional[str] = "Cash"
    upi_pay_mode: Optional[str] = None
    payment_ref: Optional[str] = None
    discount: Optional[float] = 0.0
    round_off: Optional[float] = None
    amount_paid: Optional[float] = None
    wallet_amount_used: Optional[float] = 0.0
    split_payments: Optional[List[dict]] = None


class PurchaseReturnItem(BaseModel):
    batch_id: UUID
    item_code: str
    item_name: str
    batch_number: str
    quantity: int
    purchase_rate: Optional[float] = 0.0
    return_amount: Optional[float] = 0.0
    reason: Optional[str] = "Near Expiry / Damaged"

class PurchaseReturnCreate(BaseModel):
    vendor_id: Optional[UUID] = None
    vendor_name: str
    invoice_ref: Optional[str] = None
    reason: Optional[str] = "Near Expiry / Damaged"
    items: List[PurchaseReturnItem]
    notes: Optional[str] = None
    branch_id: Optional[UUID] = None


class StockLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    batch_id: Optional[UUID] = None
    item_code: str
    item_name: str
    batch_number: str
    action: str
    qty_delta: int
    qty_before: int
    qty_after: int
    reference_type: Optional[str] = None
    reference_id: Optional[str] = None
    notes: Optional[str] = None
    performed_by_id: Optional[UUID] = None
    performed_by_name: Optional[str] = None
    created_at: datetime
