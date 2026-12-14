"""
VaidyaMD HMS — Database Engine & Session
"""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase
from app.config import settings


engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DB_ECHO,
    pool_size=settings.DB_POOL_SIZE,
    max_overflow=settings.DB_MAX_OVERFLOW,
    pool_pre_ping=True,
    pool_recycle=1800,
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""
    pass


async def get_db() -> AsyncSession:
    """Dependency that yields a database session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db():
    """Create all tables and run safe additive schema migrations."""
    # 1. Run enum additions outside transaction block (Postgres requires autocommit for ALTER TYPE)
    try:
        async with engine.connect() as autocommit_conn:
            await autocommit_conn.execution_options(isolation_level="AUTOCOMMIT")
            for enum_val in ("counsellor", "COUNSELLOR"):
                try:
                    await autocommit_conn.execute(text(f"ALTER TYPE userrole ADD VALUE IF NOT EXISTS '{enum_val}';"))
                except Exception:
                    pass
    except Exception:
        pass
        try:
            async with conn.begin_nested():
                await conn.execute(text("""
                    CREATE TABLE IF NOT EXISTS crm_lead_import_batches (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        tenant_id UUID NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
                        branch_id UUID REFERENCES branches(id) ON DELETE SET NULL,
                        imported_by_id UUID REFERENCES users(id) ON DELETE SET NULL,
                        file_name VARCHAR(255) NOT NULL,
                        file_size INTEGER DEFAULT 0,
                        total_rows INTEGER DEFAULT 0,
                        imported_count INTEGER DEFAULT 0,
                        updated_count INTEGER DEFAULT 0,
                        skipped_count INTEGER DEFAULT 0,
                        duplicate_count INTEGER DEFAULT 0,
                        status VARCHAR(50) DEFAULT 'completed',
                        duplicate_strategy VARCHAR(50) DEFAULT 'update',
                        error_details JSONB DEFAULT '[]'::jsonb,
                        created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW()
                    );
                    CREATE INDEX IF NOT EXISTS ix_crm_lead_import_batches_tenant ON crm_lead_import_batches(tenant_id, created_at DESC);
                """))
        except Exception:
            pass


    # 2. Synchronize tables and columns within transaction, protected by savepoints
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

        migrations = [
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS qualification VARCHAR(255);",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS reg_number VARCHAR(100);",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS consultation_fee DOUBLE PRECISION DEFAULT 500.0;",
            "ALTER TABLE treatment_cycle_types ADD COLUMN IF NOT EXISTS category VARCHAR(100);",
            "ALTER TABLE branches ADD COLUMN IF NOT EXISTS gstin VARCHAR(50);",
            "ALTER TABLE branches ADD COLUMN IF NOT EXISTS receipt_header JSONB DEFAULT '{}'::jsonb;",
            "ALTER TABLE branches ADD COLUMN IF NOT EXISTS ip_whitelist JSONB DEFAULT '[]'::jsonb;",
            "ALTER TABLE treatment_cycles ADD COLUMN IF NOT EXISTS medication_calendar JSONB DEFAULT '[]'::jsonb;",
            "ALTER TABLE treatment_cycles ADD COLUMN IF NOT EXISTS et_discharge_summary JSONB DEFAULT '{}'::jsonb;",
            "ALTER TABLE protocol_templates ADD COLUMN IF NOT EXISTS timeline_events JSONB DEFAULT '[]'::jsonb;",
            "ALTER TABLE patients ADD COLUMN IF NOT EXISTS marketing_person_name VARCHAR(255);",
            "ALTER TABLE patients ADD COLUMN IF NOT EXISTS referring_doctor VARCHAR(255);",
            "ALTER TABLE ipd_orders ADD COLUMN IF NOT EXISTS start_date TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW();",
            "ALTER TABLE ipd_orders ADD COLUMN IF NOT EXISTS stopped_at TIMESTAMP WITHOUT TIME ZONE;",
            "ALTER TABLE ipd_orders ADD COLUMN IF NOT EXISTS stop_reason VARCHAR(255);",
            "ALTER TABLE ipd_orders ADD COLUMN IF NOT EXISTS timing_slots JSONB DEFAULT '[]'::jsonb;",
            "ALTER TABLE invoices ADD COLUMN IF NOT EXISTS branch_id UUID REFERENCES branches(id);",
            "ALTER TABLE wallet_transactions ADD COLUMN IF NOT EXISTS branch_id UUID REFERENCES branches(id);",
            # Unified Billing schema extensions
            "ALTER TABLE invoices ADD COLUMN IF NOT EXISTS source_module VARCHAR(100) DEFAULT 'opd';",
            "ALTER TABLE invoices ADD COLUMN IF NOT EXISTS source_reference_id UUID;",
            "ALTER TABLE invoices ADD COLUMN IF NOT EXISTS payment_transactions JSONB DEFAULT '[]'::jsonb;",
            "ALTER TABLE invoices ADD COLUMN IF NOT EXISTS round_off NUMERIC(12, 2) DEFAULT 0;",
            "ALTER TABLE ipd_admissions ADD COLUMN IF NOT EXISTS invoice_id UUID REFERENCES invoices(id);",
            "ALTER TABLE appointments ADD COLUMN IF NOT EXISTS invoice_id UUID REFERENCES invoices(id);",
            "ALTER TABLE appointments ALTER COLUMN patient_id DROP NOT NULL;",
            "ALTER TABLE appointments ADD COLUMN IF NOT EXISTS guest_name VARCHAR(255);",
            "ALTER TABLE appointments ADD COLUMN IF NOT EXISTS guest_phone VARCHAR(50);",
            "ALTER TABLE appointments ADD COLUMN IF NOT EXISTS guest_gender VARCHAR(20);",
            "ALTER TABLE clinical_records ADD COLUMN IF NOT EXISTS invoice_id UUID REFERENCES invoices(id);",
            "ALTER TABLE counseling_notes ADD COLUMN IF NOT EXISTS comments TEXT;",
            "ALTER TABLE inventory_batches ADD COLUMN IF NOT EXISTS pack_size INTEGER DEFAULT 1;",
            "ALTER TABLE pharmacy_indents ADD COLUMN IF NOT EXISTS tenant_id UUID REFERENCES hospitals(id) ON DELETE CASCADE;",
            "ALTER TABLE pharmacy_indents ADD COLUMN IF NOT EXISTS branch_id UUID REFERENCES branches(id) ON DELETE SET NULL;",
            "ALTER TABLE pharmacy_indents ADD COLUMN IF NOT EXISTS target_branch_id UUID REFERENCES branches(id) ON DELETE SET NULL;",
            "ALTER TABLE pharmacy_indents ADD COLUMN IF NOT EXISTS indent_type VARCHAR(50) DEFAULT 'INTERNAL';",
            "ALTER TABLE crm_telecaller_sessions ADD COLUMN IF NOT EXISTS device_id VARCHAR(100);",
            "ALTER TABLE crm_telecaller_sessions ADD COLUMN IF NOT EXISTS is_revoked BOOLEAN DEFAULT FALSE;",
            "UPDATE cosgyn_treatments SET price = 8000.00 WHERE (LOWER(name) LIKE '%tesla%' AND LOWER(name) NOT LIKE '%jet%' AND (LOWER(name) LIKE '%single%' OR tesla_chair_sessions = 1)) AND price < 8000.00;",
            "UPDATE hospitals SET active_plugins = active_plugins || '[\"referrals\"]'::jsonb WHERE NOT (active_plugins @> '[\"referrals\"]'::jsonb);",
            # VMD-001 - VMD-011 Schema Enhancements
            "ALTER TABLE invoices ADD COLUMN IF NOT EXISTS doctor_id UUID REFERENCES users(id) ON DELETE SET NULL;",
            "ALTER TABLE invoices ADD COLUMN IF NOT EXISTS referring_doctor VARCHAR(150);",
            "CREATE INDEX IF NOT EXISTS ix_invoices_doctor_id ON invoices(doctor_id);",
            "ALTER TABLE inventory_batches ADD COLUMN IF NOT EXISTS vendor_id UUID REFERENCES pharmacy_vendors(id) ON DELETE SET NULL;",
            "ALTER TABLE inventory_batches ADD COLUMN IF NOT EXISTS vendor_name VARCHAR(150);",
            "CREATE INDEX IF NOT EXISTS ix_inventory_batches_vendor_id ON inventory_batches(vendor_id);",
            # IPD Inpatient Workflow Extensions
            "ALTER TABLE ipd_admissions ADD COLUMN IF NOT EXISTS allergies JSONB DEFAULT '[]'::jsonb;",
            "ALTER TABLE ipd_admissions ADD COLUMN IF NOT EXISTS risk_factors JSONB DEFAULT '{\"fall_risk\": false, \"npo\": false, \"dvt_risk\": false}'::jsonb;",
            "ALTER TABLE ipd_admissions ADD COLUMN IF NOT EXISTS discharge_summary JSONB DEFAULT '{}'::jsonb;",
            "ALTER TABLE ipd_admissions ADD COLUMN IF NOT EXISTS advance_amount DOUBLE PRECISION DEFAULT 0.0;",
            "ALTER TABLE wards ADD COLUMN IF NOT EXISTS nursing_charge_per_day DOUBLE PRECISION DEFAULT 500.0;",
            "ALTER TABLE wards ADD COLUMN IF NOT EXISTS diet_charge_per_day DOUBLE PRECISION DEFAULT 300.0;",
            "ALTER TABLE ipd_admissions ADD COLUMN IF NOT EXISTS attending_doctor_charge_per_day DOUBLE PRECISION DEFAULT 500.0;",
            "ALTER TABLE ipd_admissions ADD COLUMN IF NOT EXISTS daily_diet_enabled BOOLEAN DEFAULT TRUE;",
            "ALTER TABLE ipd_admissions ADD COLUMN IF NOT EXISTS credit_limit DOUBLE PRECISION DEFAULT 20000.0;",
            "ALTER TABLE ipd_orders ADD COLUMN IF NOT EXISTS ordered_by_id UUID REFERENCES users(id);",
            "ALTER TABLE ipd_orders ADD COLUMN IF NOT EXISTS administered_logs JSONB DEFAULT '[]'::jsonb;",
            "ALTER TABLE ipd_bill_items ADD COLUMN IF NOT EXISTS is_billed BOOLEAN DEFAULT FALSE;",
            "ALTER TABLE ipd_bill_items ADD COLUMN IF NOT EXISTS status VARCHAR(50) DEFAULT 'unbilled';",
            "ALTER TABLE ipd_bill_items ADD COLUMN IF NOT EXISTS invoice_id UUID REFERENCES invoices(id) ON DELETE SET NULL;",
            "ALTER TABLE ipd_bill_items ADD COLUMN IF NOT EXISTS billed_at TIMESTAMP WITHOUT TIME ZONE;",
        ]

        for stmt in migrations:
            try:
                async with conn.begin_nested():
                    await conn.execute(text(stmt))
            except Exception:
                pass

        try:
            async with conn.begin_nested():
                await conn.execute(text("""
                    CREATE TABLE IF NOT EXISTS treatment_cycle_types (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        name VARCHAR(150) NOT NULL UNIQUE,
                        display_order INTEGER DEFAULT 0,
                        is_active BOOLEAN DEFAULT TRUE,
                        created_at TIMESTAMP DEFAULT NOW()
                    );
                """))
        except Exception:
            pass

        try:
            async with conn.begin_nested():
                await conn.execute(text("""
                    CREATE TABLE IF NOT EXISTS counseling_notes (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        patient_id UUID NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
                        tenant_id UUID NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
                        branch_id UUID REFERENCES branches(id) ON DELETE SET NULL,
                        counselor_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                        source VARCHAR(255),
                        comments TEXT,
                        procedure VARCHAR(255),
                        egg_pick_up TEXT,
                        discussion TEXT,
                        laparoscopy_hysteroscopy TEXT,
                        egg_transfer TEXT,
                        remarks TEXT,
                        signature VARCHAR(255),
                        created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW(),
                        updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW()
                    );
                """))
        except Exception:
            pass

        try:
            async with conn.begin_nested():
                await conn.execute(text("""
                    CREATE TABLE IF NOT EXISTS referral_commission_configs (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        tenant_id UUID NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE UNIQUE,
                        opd_pct DOUBLE PRECISION DEFAULT 10.0,
                        pharmacy_pct DOUBLE PRECISION DEFAULT 5.0,
                        iui_pct DOUBLE PRECISION DEFAULT 10.0,
                        embryology_pct DOUBLE PRECISION DEFAULT 15.0,
                        lims_pct DOUBLE PRECISION DEFAULT 10.0,
                        ipd_pct DOUBLE PRECISION DEFAULT 10.0,
                        other_pct DOUBLE PRECISION DEFAULT 5.0,
                        updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW()
                    );
                """))
        except Exception:
            pass

        try:
            async with conn.begin_nested():
                await conn.execute(text("""
                    CREATE TABLE IF NOT EXISTS referring_doctors (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        tenant_id UUID NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
                        name VARCHAR(255) NOT NULL,
                        clinic_name VARCHAR(255),
                        specialty VARCHAR(100),
                        phone VARCHAR(50),
                        email VARCHAR(255),
                        address TEXT,
                        bank_name VARCHAR(150),
                        account_number VARCHAR(100),
                        ifsc_code VARCHAR(50),
                        upi_id VARCHAR(100),
                        pan_number VARCHAR(50),
                        custom_commission_pct DOUBLE PRECISION,
                        notes TEXT,
                        is_active BOOLEAN DEFAULT TRUE,
                        created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW(),
                        updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW()
                    );
                """))
        except Exception:
            pass

        try:
            async with conn.begin_nested():
                await conn.execute(text("""
                    CREATE TABLE IF NOT EXISTS pharmacy_purchase_returns (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        tenant_id UUID NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
                        branch_id UUID REFERENCES branches(id) ON DELETE SET NULL,
                        return_number VARCHAR(50) NOT NULL UNIQUE,
                        vendor_id UUID REFERENCES pharmacy_vendors(id) ON DELETE SET NULL,
                        vendor_name VARCHAR(150) NOT NULL,
                        invoice_ref VARCHAR(100),
                        return_date DATE DEFAULT CURRENT_DATE,
                        status VARCHAR(50) DEFAULT 'Approved',
                        reason VARCHAR(150) DEFAULT 'Near Expiry / Damaged',
                        items JSONB DEFAULT '[]'::jsonb,
                        total_return_amount DOUBLE PRECISION DEFAULT 0.0,
                        notes TEXT,
                        created_by_id UUID REFERENCES users(id),
                        created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW(),
                        updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW()
                    );
                """))
        except Exception:
            pass

        try:
            async with conn.begin_nested():
                await conn.execute(text("""
                    CREATE TABLE IF NOT EXISTS referral_settlements (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        settlement_number VARCHAR(50) UNIQUE NOT NULL,
                        tenant_id UUID NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
                        doctor_name VARCHAR(255) NOT NULL,
                        doctor_id UUID REFERENCES referring_doctors(id) ON DELETE SET NULL,
                        amount_paid DOUBLE PRECISION NOT NULL,
                        payment_method VARCHAR(50) DEFAULT 'neft',
                        reference_number VARCHAR(100),
                        settlement_date DATE DEFAULT CURRENT_DATE,
                        notes TEXT,
                        invoice_ids JSONB DEFAULT '[]'::jsonb NOT NULL,
                        created_by UUID REFERENCES users(id) ON DELETE SET NULL,
                        created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW()
                    );
                """))
        except Exception:
            pass
        try:
            async with conn.begin_nested():
                await conn.execute(text("""
                    CREATE TABLE IF NOT EXISTS ipd_bill_items (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        tenant_id UUID NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
                        branch_id UUID REFERENCES branches(id) ON DELETE SET NULL,
                        admission_id UUID NOT NULL REFERENCES ipd_admissions(id) ON DELETE CASCADE,
                        item_type VARCHAR(50) NOT NULL,
                        category VARCHAR(100) DEFAULT 'General',
                        service_code VARCHAR(50),
                        item_name VARCHAR(255) NOT NULL,
                        quantity DOUBLE PRECISION DEFAULT 1.0,
                        unit_price DOUBLE PRECISION DEFAULT 0.0,
                        total_price DOUBLE PRECISION DEFAULT 0.0,
                        is_automated BOOLEAN DEFAULT FALSE,
                        billing_date TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW(),
                        source_module VARCHAR(50) DEFAULT 'ipd',
                        source_reference_id UUID,
                        created_by_id UUID REFERENCES users(id) ON DELETE SET NULL,
                        notes TEXT,
                        is_billed BOOLEAN DEFAULT FALSE,
                        status VARCHAR(50) DEFAULT 'unbilled',
                        invoice_id UUID REFERENCES invoices(id) ON DELETE SET NULL,
                        billed_at TIMESTAMP WITHOUT TIME ZONE,
                        created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW(),
                        updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW()
                    );
                    CREATE INDEX IF NOT EXISTS ix_ipd_bill_items_adm ON ipd_bill_items(admission_id, billing_date DESC);
                    CREATE INDEX IF NOT EXISTS ix_ipd_bill_items_tenant ON ipd_bill_items(tenant_id);

                    CREATE TABLE IF NOT EXISTS ipd_payments (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        tenant_id UUID NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
                        branch_id UUID REFERENCES branches(id) ON DELETE SET NULL,
                        admission_id UUID NOT NULL REFERENCES ipd_admissions(id) ON DELETE CASCADE,
                        receipt_number VARCHAR(50) UNIQUE NOT NULL,
                        amount DOUBLE PRECISION NOT NULL,
                        payment_method VARCHAR(50) DEFAULT 'cash',
                        transaction_reference VARCHAR(100),
                        payment_date TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW(),
                        payment_type VARCHAR(50) DEFAULT 'advance',
                        notes TEXT,
                        collected_by_id UUID REFERENCES users(id) ON DELETE SET NULL,
                        invoice_id UUID REFERENCES invoices(id) ON DELETE SET NULL,
                        created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW()
                    );
                    CREATE INDEX IF NOT EXISTS ix_ipd_payments_adm ON ipd_payments(admission_id);
                    CREATE INDEX IF NOT EXISTS ix_ipd_payments_tenant ON ipd_payments(tenant_id);

                    CREATE TABLE IF NOT EXISTS ipd_ot_records (
                        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                        tenant_id UUID NOT NULL REFERENCES hospitals(id) ON DELETE CASCADE,
                        branch_id UUID REFERENCES branches(id) ON DELETE SET NULL,
                        admission_id UUID NOT NULL REFERENCES ipd_admissions(id) ON DELETE CASCADE,
                        patient_id UUID NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
                        procedure_name VARCHAR(255) NOT NULL,
                        surgery_category VARCHAR(50) DEFAULT 'Major',
                        status VARCHAR(50) DEFAULT 'Scheduled',
                        wheel_in_time TIMESTAMP WITHOUT TIME ZONE,
                        wheel_out_time TIMESTAMP WITHOUT TIME ZONE,
                        total_ot_hours DOUBLE PRECISION DEFAULT 0.0,
                        primary_surgeon_id UUID REFERENCES users(id) ON DELETE SET NULL,
                        assistant_surgeon_id UUID REFERENCES users(id) ON DELETE SET NULL,
                        anesthetist_id UUID REFERENCES users(id) ON DELETE SET NULL,
                        scrub_nurse_id UUID REFERENCES users(id) ON DELETE SET NULL,
                        circulating_nurse_id UUID REFERENCES users(id) ON DELETE SET NULL,
                        assistant_surgeon_name VARCHAR(255),
                        anesthetist_name VARCHAR(255),
                        guest_surgeons JSONB DEFAULT '[]'::jsonb,
                        guest_surgeons_fee DOUBLE PRECISION DEFAULT 0.0,
                        anesthesia_type VARCHAR(100) DEFAULT 'General',
                        anesthesia_notes TEXT,
                        pre_op_diagnosis TEXT,
                        post_op_diagnosis TEXT,
                        operative_notes TEXT,
                        post_op_orders TEXT,
                        ot_hourly_rate DOUBLE PRECISION DEFAULT 1500.0,
                        ot_room_charge DOUBLE PRECISION DEFAULT 0.0,
                        procedure_fee DOUBLE PRECISION DEFAULT 0.0,
                        surgeon_fee DOUBLE PRECISION DEFAULT 0.0,
                        anesthesia_fee DOUBLE PRECISION DEFAULT 0.0,
                        total_ot_charge DOUBLE PRECISION DEFAULT 0.0,
                        is_billed BOOLEAN DEFAULT FALSE,
                        created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW(),
                        updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW()
                    );
                    CREATE INDEX IF NOT EXISTS ix_ipd_ot_records_adm ON ipd_ot_records(admission_id);
                    CREATE INDEX IF NOT EXISTS ix_ipd_ot_records_tenant ON ipd_ot_records(tenant_id);
                """))
        except Exception:
            pass


        for alter_sql in [
            "ALTER TABLE ipd_ot_records ADD COLUMN IF NOT EXISTS assistant_surgeon_name VARCHAR(255);",
            "ALTER TABLE ipd_ot_records ADD COLUMN IF NOT EXISTS anesthetist_name VARCHAR(255);",
            "ALTER TABLE ipd_ot_records ADD COLUMN IF NOT EXISTS guest_surgeons JSONB DEFAULT '[]'::jsonb;",
            "ALTER TABLE ipd_ot_records ADD COLUMN IF NOT EXISTS guest_surgeons_fee DOUBLE PRECISION DEFAULT 0.0;",
        ]:
            try:
                async with conn.begin_nested():
                    await conn.execute(text(alter_sql))
            except Exception:
                pass
