from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional
from uuid import UUID

from app.core.database import get_db
from app.core.models import User
from app.core.dependencies import get_current_user
from app.modules.billing.schemas import (
    InvoiceCreate,
    InvoiceResponse,
    PaymentRequest,
    InvoiceCancelRequest,
    InvoiceRefundRequest,
    TreatmentPackageSchema,
    TreatmentPackageUpdate,
    ServiceItemCreate,
    ServiceItemUpdate,
    PatientPackageAssignRequest,
    PatientPackageConsumeRequest,
    PatientPackageResponse,
)
from app.modules.billing.service import BillingService
from app.modules.billing.exceptions import InvoiceNotFoundError, InsufficientWalletBalanceError

router = APIRouter(prefix="/billing", tags=["Billing (Clean Architecture)"])

def get_billing_service(db: AsyncSession = Depends(get_db)) -> BillingService:
    return BillingService(db)

def check_admin(user: User):
    role = (user.role.value if hasattr(user.role, "value") else str(user.role)).lower()
    if role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Super-Admin privileges required")

@router.get("/service-catalog")
async def get_service_catalog(
    service_type: str = None,
    q: str = None,
    current_user: User = Depends(get_current_user),
    service: BillingService = Depends(get_billing_service),
):
    return await service.get_service_catalog(
        tenant_id=current_user.tenant_id,
        branch_id=current_user.branch_id,
        service_type=service_type,
        q=q,
    )

@router.post("/service-catalog", status_code=status.HTTP_201_CREATED)
async def create_service_item(
    data: ServiceItemCreate,
    current_user: User = Depends(get_current_user),
    service: BillingService = Depends(get_billing_service),
):
    check_admin(current_user)
    if not current_user.tenant_id:
        raise HTTPException(status_code=400, detail="Tenant context required")
    item = await service.create_service_item(data, current_user.tenant_id)
    return {
        "id": str(item.id),
        "code": item.code,
        "name": item.name,
        "category": item.category,
        "base_price": float(item.base_price),
        "hsn_sac": item.hsn_sac,
        "gst_rate": float(item.gst_rate) if item.gst_rate is not None else 0.0,
        "is_active": item.is_active,
    }

@router.put("/service-catalog/{item_id}")
async def update_service_item(
    item_id: UUID,
    data: ServiceItemUpdate,
    current_user: User = Depends(get_current_user),
    service: BillingService = Depends(get_billing_service),
):
    check_admin(current_user)
    if not current_user.tenant_id:
        raise HTTPException(status_code=400, detail="Tenant context required")
    try:
        item = await service.update_service_item(item_id, data, current_user.tenant_id)
        return {
            "id": str(item.id),
            "code": item.code,
            "name": item.name,
            "category": item.category,
            "base_price": float(item.base_price),
            "hsn_sac": item.hsn_sac,
            "gst_rate": float(item.gst_rate) if item.gst_rate is not None else 0.0,
            "is_active": item.is_active,
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

@router.delete("/service-catalog/{item_id}")
async def delete_service_item(
    item_id: UUID,
    current_user: User = Depends(get_current_user),
    service: BillingService = Depends(get_billing_service),
):
    check_admin(current_user)
    if not current_user.tenant_id:
        raise HTTPException(status_code=400, detail="Tenant context required")
    success = await service.delete_service_item(item_id, current_user.tenant_id)
    if not success:
        raise HTTPException(status_code=404, detail="Service item not found")
    return {"status": "success", "message": "Service item deactivated successfully"}

@router.post("/invoices", response_model=InvoiceResponse, status_code=201)
async def create_invoice(
    data: InvoiceCreate,
    current_user: User = Depends(get_current_user),
    service: BillingService = Depends(get_billing_service),
):
    try:
        if not current_user.tenant_id:
            raise HTTPException(status_code=403, detail="User is not associated with an active hospital tenant")
        tenant_id = current_user.tenant_id

        if not data.created_by:
            data.created_by = current_user.id
            
        return await service.create_invoice(data, tenant_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except InsufficientWalletBalanceError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/invoices", response_model=list[InvoiceResponse])
async def list_invoices(
    status: Optional[str] = Query(None),
    patient_id: Optional[UUID] = Query(None),
    appointment_source: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    service: BillingService = Depends(get_billing_service),
):
    filters = {
        "status": status,
        "patient_id": patient_id,
        "appointment_source": appointment_source
    }
    return await service.list_invoices(filters, current_user.tenant_id)

@router.get("/invoices/{invoice_id}", response_model=InvoiceResponse)
async def get_invoice(
    invoice_id: UUID,
    current_user: User = Depends(get_current_user),
    service: BillingService = Depends(get_billing_service),
):
    try:
        return await service.get_invoice(invoice_id, tenant_id=current_user.tenant_id)
    except InvoiceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))

@router.post("/invoices/{invoice_id}/pay", response_model=InvoiceResponse)
@router.post("/invoices/{invoice_id}/payment", response_model=InvoiceResponse)
async def add_invoice_payment(
    invoice_id: UUID,
    payload: PaymentRequest,
    current_user: User = Depends(get_current_user),
    service: BillingService = Depends(get_billing_service),
):
    try:
        return await service.record_payment(invoice_id, payload, tenant_id=current_user.tenant_id)
    except InvoiceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except InsufficientWalletBalanceError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/invoices/{invoice_id}/cancel", response_model=InvoiceResponse)
async def cancel_invoice(
    invoice_id: UUID,
    payload: InvoiceCancelRequest,
    current_user: User = Depends(get_current_user),
    service: BillingService = Depends(get_billing_service),
):
    check_admin(current_user)
    try:
        return await service.cancel_invoice(
            invoice_id,
            payload.reason,
            payload.cancelled_by or current_user.id,
            tenant_id=current_user.tenant_id,
        )
    except InvoiceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/invoices/{invoice_id}/refund", response_model=InvoiceResponse)
async def refund_invoice(
    invoice_id: UUID,
    payload: InvoiceRefundRequest,
    current_user: User = Depends(get_current_user),
    service: BillingService = Depends(get_billing_service),
):
    try:
        return await service.refund_invoice(
            invoice_id=invoice_id,
            amount=payload.amount,
            reason=payload.reason,
            refund_to_wallet=payload.refund_to_wallet,
            payment_method=payload.payment_method or "wallet",
            notes=payload.notes,
            tenant_id=current_user.tenant_id,
        )
    except InvoiceNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/packages", response_model=list[TreatmentPackageSchema])
@router.get("/packages/", response_model=list[TreatmentPackageSchema], include_in_schema=False)
async def list_packages(
    plugin_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    service: BillingService = Depends(get_billing_service),
):
    return await service.list_packages(plugin_id, tenant_id=current_user.tenant_id)

@router.post("/packages", response_model=TreatmentPackageSchema, status_code=201)
@router.post("/packages/", response_model=TreatmentPackageSchema, status_code=201, include_in_schema=False)
async def create_package(
    data: TreatmentPackageSchema,
    current_user: User = Depends(get_current_user),
    service: BillingService = Depends(get_billing_service),
):
    check_admin(current_user)
    if not current_user.tenant_id:
        raise HTTPException(status_code=403, detail="Tenant context required to create packages")
    return await service.create_package(data, current_user.tenant_id)

@router.put("/packages/{package_id}", response_model=TreatmentPackageSchema)
async def update_package(
    package_id: UUID,
    data: TreatmentPackageUpdate,
    current_user: User = Depends(get_current_user),
    service: BillingService = Depends(get_billing_service),
):
    check_admin(current_user)
    if not current_user.tenant_id:
        raise HTTPException(status_code=403, detail="Tenant context required")
    try:
        return await service.update_package(package_id, data, current_user.tenant_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

@router.delete("/packages/{package_id}")
async def delete_package(
    package_id: UUID,
    current_user: User = Depends(get_current_user),
    service: BillingService = Depends(get_billing_service),
):
    check_admin(current_user)
    if not current_user.tenant_id:
        raise HTTPException(status_code=403, detail="Tenant context required")
    success = await service.delete_package(package_id, current_user.tenant_id)
    if not success:
        raise HTTPException(status_code=404, detail="Treatment package not found")
    return {"status": "success", "message": "Treatment package deactivated successfully"}


# ---------------------------------------------------------
# Patient Package Allocations & Service Quota Deductions
# ---------------------------------------------------------

@router.post("/patient-packages/assign", response_model=PatientPackageResponse, status_code=201)
@router.post("/patient-packages", response_model=PatientPackageResponse, status_code=201, include_in_schema=False)
async def assign_patient_package(
    data: PatientPackageAssignRequest,
    current_user: User = Depends(get_current_user),
    service: BillingService = Depends(get_billing_service),
):
    if not current_user.tenant_id:
        raise HTTPException(status_code=403, detail="Tenant context required")
    try:
        return await service.assign_patient_package(data, current_user.tenant_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/patient-packages/patient/{patient_id}", response_model=list[PatientPackageResponse])
async def get_patient_packages(
    patient_id: UUID,
    current_user: User = Depends(get_current_user),
    service: BillingService = Depends(get_billing_service),
):
    if not current_user.tenant_id:
        raise HTTPException(status_code=403, detail="Tenant context required")
    return await service.get_patient_packages(patient_id, current_user.tenant_id)


@router.post("/patient-packages/{package_id}/consume", response_model=PatientPackageResponse)
async def consume_package_service(
    package_id: UUID,
    data: PatientPackageConsumeRequest,
    current_user: User = Depends(get_current_user),
    service: BillingService = Depends(get_billing_service),
):
    if not current_user.tenant_id:
        raise HTTPException(status_code=403, detail="Tenant context required")
    try:
        return await service.consume_package_service(package_id, data, current_user.tenant_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))



@router.get("/reports/doctor-revenue")
async def get_doctor_revenue_report(
    doctor_id: Optional[UUID] = Query(None),
    start_date: Optional[str] = Query(None),
    end_date: Optional[str] = Query(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Aggregates financial performance grouped by doctor:
    1. Consultation & procedure clinical revenue.
    2. Linked pharmacy sales prescribed by each doctor.
    3. Consolidated doctor revenue settlement.
    """
    tenant_id = current_user.hospital_id or getattr(current_user, 'tenant_id', None)
    if not tenant_id:
        raise HTTPException(status_code=403, detail="Tenant context required")

    from sqlalchemy import select, and_, or_
    from app.modules.billing.model import Invoice, InvoiceStatus
    from datetime import datetime

    conditions = [
        Invoice.tenant_id == tenant_id,
        Invoice.status != InvoiceStatus.CANCELLED
    ]

    if doctor_id:
        conditions.append(Invoice.doctor_id == doctor_id)

    if start_date:
        try:
            s_dt = datetime.fromisoformat(start_date)
            conditions.append(Invoice.created_at >= s_dt)
        except Exception:
            pass

    if end_date:
        try:
            e_dt = datetime.fromisoformat(end_date)
            conditions.append(Invoice.created_at <= e_dt)
        except Exception:
            pass

    from app.core.models.user import User, UserRole

    # 1. Pre-seed doctor_map with ALL onboarded doctors from user roles in this tenant
    doctor_map = {}
    name_lookup = {}

    doc_stmt = select(User).where(
        User.tenant_id == tenant_id,
        User.is_active == True,
        or_(
            User.is_doctor == True,
            User.role == UserRole.DOCTOR,
        )
    )
    doc_res = await db.execute(doc_stmt)
    tenant_doctors = doc_res.scalars().all()

    for doc in tenant_doctors:
        d_key = str(doc.id)
        d_name = doc.name if doc.name.startswith("Dr") else f"Dr. {doc.name}"
        doctor_map[d_key] = {
            "doctor_key": d_key,
            "doctor_id": str(doc.id),
            "doctor_name": d_name,
            "specialization": doc.specialization or (doc.departments[0] if doc.departments else "Consultant Specialist"),
            "qualification": doc.qualification or "MBBS, MD/MS",
            "consultation_revenue": 0.0,
            "procedure_revenue": 0.0,
            "pharmacy_sales": 0.0,
            "total_revenue": 0.0,
            "invoices_count": 0,
            "pharmacy_invoices_count": 0,
        }
        # Build normalized name key for matching referring_doctor strings
        clean_name = doc.name.lower().replace("dr.", "").replace("dr ", "").strip()
        name_lookup[clean_name] = d_key

    stmt = select(Invoice).where(and_(*conditions))
    res = await db.execute(stmt)
    invoices = res.scalars().all()

    # Fallback lookup for historical OPD invoices missing doctor_id
    apt_ids = [
        inv.source_reference_id
        for inv in invoices
        if not inv.doctor_id
        and inv.source_reference_id
        and (inv.source_module or inv.appointment_source or "").lower() in ("opd", "op", "appointment", "appointments")
    ]
    apt_doctor_map = {}
    if apt_ids:
        from app.modules.appointments.model import Appointment
        apt_res = await db.execute(
            select(Appointment.id, Appointment.doctor_id).where(
                Appointment.tenant_id == tenant_id,
                Appointment.id.in_(apt_ids),
            )
        )
        apt_doctor_map = {row[0]: str(row[1]) for row in apt_res.all() if row[1]}

    for inv in invoices:
        # Match by explicit doctor_id, linked appointment doctor_id, referring doctor name, or reason text
        matched_key = None
        if inv.doctor_id and str(inv.doctor_id) in doctor_map:
            matched_key = str(inv.doctor_id)
        elif inv.source_reference_id and apt_doctor_map.get(inv.source_reference_id) in doctor_map:
            matched_key = apt_doctor_map[inv.source_reference_id]
        elif inv.referring_doctor:
            clean_ref = inv.referring_doctor.lower().replace("dr.", "").replace("dr ", "").strip()
            if clean_ref in name_lookup:
                matched_key = name_lookup[clean_ref]
            else:
                for k, v in name_lookup.items():
                    if k and (k in clean_ref or clean_ref in k):
                        matched_key = v
                        break
        if not matched_key and inv.reason_for_attendance:
            clean_reason = inv.reason_for_attendance.lower().replace("dr.", "").replace("dr ", "")
            for k, v in name_lookup.items():
                if k and k in clean_reason:
                    matched_key = v
                    break

        if not matched_key:
            doc_key = str(inv.doctor_id) if inv.doctor_id else (inv.referring_doctor or "Hospital General Desk")
            doc_name = inv.referring_doctor or (inv.doctor.name if getattr(inv, 'doctor', None) else "Hospital General Desk")
            if doc_name and doc_name != "Hospital General Desk" and not doc_name.startswith("Dr"):
                doc_name = f"Dr. {doc_name}"
            matched_key = doc_key

            if matched_key not in doctor_map:
                doctor_map[matched_key] = {
                    "doctor_key": matched_key,
                    "doctor_id": str(inv.doctor_id) if inv.doctor_id else None,
                    "doctor_name": doc_name,
                    "specialization": "External / Referral",
                    "qualification": "",
                    "consultation_revenue": 0.0,
                    "procedure_revenue": 0.0,
                    "pharmacy_sales": 0.0,
                    "total_revenue": 0.0,
                    "invoices_count": 0,
                    "pharmacy_invoices_count": 0,
                }

        rec = doctor_map[matched_key]
        total_inv = float(inv.total_amount or 0.0)
        rec["total_revenue"] += total_inv
        rec["invoices_count"] += 1

        src = (inv.source_module or inv.appointment_source or "").lower()
        if "pharma" in src:
            rec["pharmacy_sales"] += total_inv
            rec["pharmacy_invoices_count"] += 1
        elif "ipd" in src or "fertility" in src or "cosgyn" in src:
            rec["procedure_revenue"] += total_inv
        else:
            rec["consultation_revenue"] += total_inv

    # Round figures for financial accuracy
    result_list = list(doctor_map.values())
    for item in result_list:
        item["consultation_revenue"] = round(item["consultation_revenue"], 2)
        item["procedure_revenue"] = round(item["procedure_revenue"], 2)
        item["pharmacy_sales"] = round(item["pharmacy_sales"], 2)
        item["total_revenue"] = round(item["total_revenue"], 2)

    return {
        "status": "success",
        "count": len(result_list),
        "doctors": result_list
    }
