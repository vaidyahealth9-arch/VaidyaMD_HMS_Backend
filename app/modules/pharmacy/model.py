import uuid
from datetime import datetime, date
from sqlalchemy import Column, String, DateTime, Date, Integer, Float, ForeignKey, Text, Boolean
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from app.core.database import Base

class PharmacyIndent(Base):
    __tablename__ = "pharmacy_indents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id = Column(UUID(as_uuid=True), ForeignKey("branches.id", ondelete="SET NULL"), nullable=True, index=True)
    indent_number = Column(String(50), nullable=False, unique=True)
    requesting_department = Column(String(100), default="OPD")
    requested_by_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    target_branch_id = Column(UUID(as_uuid=True), ForeignKey("branches.id", ondelete="SET NULL"), nullable=True, index=True, comment="Branch fulfiller for inter-branch transfer")
    indent_type = Column(String(50), default="INTERNAL", comment="INTERNAL, INTER_BRANCH, or VENDOR")
    urgency = Column(String(20), default="Normal")
    status = Column(String(50), default="Submitted")
    items = Column(JSONB, default=list)
    notes = Column(Text, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    requested_by = relationship("User", foreign_keys=[requested_by_id])
    target_branch = relationship("Branch", foreign_keys=[target_branch_id])


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id = Column(UUID(as_uuid=True), ForeignKey("branches.id", ondelete="SET NULL"), nullable=True, index=True)
    po_number = Column(String(50), nullable=False, unique=True)
    vendor_name = Column(String(150), nullable=False)
    vendor_gst = Column(String(50), nullable=True)
    vendor_contact = Column(String(100), nullable=True)
    status = Column(String(50), default="Issued")
    total_amount = Column(Float, default=0.0)
    expected_delivery_date = Column(Date, nullable=True)
    items = Column(JSONB, default=list)
    notes = Column(Text, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class GoodsReceivedNote(Base):
    __tablename__ = "goods_received_notes"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id = Column(UUID(as_uuid=True), ForeignKey("branches.id", ondelete="SET NULL"), nullable=True, index=True)
    grn_number = Column(String(50), nullable=False, unique=True)
    po_id = Column(UUID(as_uuid=True), ForeignKey("purchase_orders.id"), nullable=True)
    invoice_number = Column(String(100), nullable=False)
    invoice_date = Column(Date, default=date.today)
    vendor_name = Column(String(150), nullable=False)
    total_amount = Column(Float, default=0.0)
    status = Column(String(50), default="Verified")
    items = Column(JSONB, default=list)
    ocr_raw_data = Column(JSONB, nullable=True)
    verified_by_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    purchase_order = relationship("PurchaseOrder")
    verified_by = relationship("User", foreign_keys=[verified_by_id])


class InventoryBatch(Base):
    __tablename__ = "inventory_batches"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id = Column(UUID(as_uuid=True), ForeignKey("branches.id", ondelete="SET NULL"), nullable=True, index=True)
    item_code = Column(String(50), nullable=False)
    item_name = Column(String(150), nullable=False)
    generic_name = Column(String(150), nullable=True)
    category = Column(String(100), default="Fertility / Injectables")
    batch_number = Column(String(50), nullable=False)
    expiry_date = Column(Date, nullable=False)
    quantity_received = Column(Integer, default=0)
    quantity_available = Column(Integer, default=0)
    pack_size = Column(Integer, default=1, comment="Units per sheet/strip/pack, 1 for vials/syrups")
    purchase_rate = Column(Float, default=0.0)
    mrp = Column(Float, default=0.0)
    selling_price = Column(Float, default=0.0)
    rack_location = Column(String(50), default="Cold Chain Fridge 1")
    vendor_id = Column(UUID(as_uuid=True), ForeignKey("pharmacy_vendors.id", ondelete="SET NULL"), nullable=True)
    vendor_name = Column(String(150), nullable=True)
    is_active = Column(Boolean, default=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class PharmacyVendor(Base):
    __tablename__ = "pharmacy_vendors"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id = Column(UUID(as_uuid=True), ForeignKey("branches.id", ondelete="SET NULL"), nullable=True, index=True)
    name = Column(String(150), nullable=False)
    gst_number = Column(String(50), nullable=True)
    contact_phone = Column(String(100), nullable=True)
    contact_email = Column(String(100), nullable=True)
    address = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)



class PharmacyPurchaseReturn(Base):
    __tablename__ = "pharmacy_purchase_returns"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id = Column(UUID(as_uuid=True), ForeignKey("branches.id", ondelete="SET NULL"), nullable=True, index=True)
    return_number = Column(String(50), nullable=False, unique=True)
    vendor_id = Column(UUID(as_uuid=True), ForeignKey("pharmacy_vendors.id", ondelete="SET NULL"), nullable=True)
    vendor_name = Column(String(150), nullable=False)
    invoice_ref = Column(String(100), nullable=True)
    return_date = Column(Date, default=date.today)
    status = Column(String(50), default="Approved")
    reason = Column(String(150), default="Near Expiry / Damaged")
    items = Column(JSONB, default=list)
    total_return_amount = Column(Float, default=0.0)
    notes = Column(Text, nullable=True)
    created_by_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    vendor = relationship("PharmacyVendor")
    created_by = relationship("User", foreign_keys=[created_by_id])


class PharmacyStockLog(Base):
    __tablename__ = "pharmacy_stock_logs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("hospitals.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id = Column(UUID(as_uuid=True), ForeignKey("branches.id", ondelete="SET NULL"), nullable=True, index=True)
    batch_id = Column(UUID(as_uuid=True), ForeignKey("inventory_batches.id", ondelete="SET NULL"), nullable=True, index=True)
    item_code = Column(String(50), nullable=False, index=True)
    item_name = Column(String(150), nullable=False)
    batch_number = Column(String(50), nullable=False, index=True)
    action = Column(String(40), nullable=False, index=True)
    qty_delta = Column(Integer, nullable=False)
    qty_before = Column(Integer, nullable=False)
    qty_after = Column(Integer, nullable=False)
    reference_type = Column(String(40), nullable=True)
    reference_id = Column(String(100), nullable=True)
    notes = Column(Text, nullable=True)
    performed_by_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    performed_by = relationship("User", foreign_keys=[performed_by_id])
