import io
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
import fitz  # PyMuPDF
import docx

from backend.app.core.database import Base, get_db
from backend.app.main import app
from backend.app.models.document import Document, DocumentChunk
from backend.app.models.context import Employee, EmployeeAlias, Project, ProjectAlias, ProjectMembership


from backend.app.core.config import settings

# Force deterministic mock LLM provider and local demo mode during baseline test suite execution
settings.LLM_PROVIDER = "mock"
settings.USE_MOCK_LLM = True
settings.LOCAL_DEMO_MODE = True

# Test in-memory database with StaticPool so all threads/sessions share the same DB
TEST_SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    TEST_SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="function")
def db_session():
    """Provides a fresh transactional in-memory database session for each test."""
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def seed_org_data(db_session):
    """Seeds standard canonical employees and projects for Layer 2 tests."""
    emp1 = Employee(
        id="emp-001-id",
        employee_id="EMP001",
        canonical_name="Alex Morgan",
        email="alex.morgan@company.internal",
        department="Engineering",
        role_title="Staff Software Engineer",
    )
    emp2 = Employee(
        id="emp-002-id",
        employee_id="EMP002",
        canonical_name="Alex Johnson",
        email="alex.johnson@company.internal",
        department="Marketing",
        role_title="Marketing Lead",
    )
    emp3 = Employee(
        id="emp-003-id",
        employee_id="EMP003",
        canonical_name="Priya Patel",
        email="priya.patel@company.internal",
        department="Operations",
        role_title="Release Manager",
    )
    emp4 = Employee(
        id="emp-004-id",
        employee_id="EMP004",
        canonical_name="Sam Taylor",
        email="sam.taylor@company.internal",
        department="Engineering",
        role_title="Tech Lead",
    )
    db_session.add_all([emp1, emp2, emp3, emp4])
    db_session.flush()

    # Aliases
    a1 = EmployeeAlias(id="alias-1", employee_id=emp1.id, alias="Alex M.", alias_type="short_name")
    a2 = EmployeeAlias(id="alias-2", employee_id=emp1.id, alias="alexm", alias_type="slack_handle")
    a3 = EmployeeAlias(id="alias-3", employee_id=emp3.id, alias="Priya", alias_type="nickname")
    db_session.add_all([a1, a2, a3])

    # Projects
    prj1 = Project(
        id="prj-001-id",
        project_code="PRJ-ATLAS",
        canonical_name="Project Atlas",
        description="Core architecture and platform modernization initiative",
        department="Engineering",
        status="ACTIVE",
    )
    prj2 = Project(
        id="prj-002-id",
        project_code="PRJ-MOBILE",
        canonical_name="Mobile App",
        description="iOS and Android customer application",
        department="Product",
        status="ACTIVE",
    )
    db_session.add_all([prj1, prj2])
    db_session.flush()

    # Project Aliases
    pa1 = ProjectAlias(id="prj-alias-1", project_id=prj1.id, alias="Atlas", alias_type="short_name")
    pa2 = ProjectAlias(id="prj-alias-2", project_id=prj2.id, alias="Mobile Client", alias_type="alias")
    db_session.add_all([pa1, pa2])

    # Memberships
    pm1 = ProjectMembership(id="mem-1", project_id=prj1.id, employee_id=emp1.id, role="LEAD")
    pm2 = ProjectMembership(id="mem-2", project_id=prj2.id, employee_id=emp4.id, role="MEMBER")
    db_session.add_all([pm1, pm2])

    db_session.commit()
    return {
        "emp_alex_eng": emp1,
        "emp_alex_mkt": emp2,
        "emp_priya": emp3,
        "emp_sam": emp4,
        "prj_atlas": prj1,
        "prj_mobile": prj2,
    }


@pytest.fixture(scope="function")
def client(db_session):
    """Provides a FastAPI test client with the overridden in-memory DB."""
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def sample_pdf_bytes():
    """Generates synthetic multi-page PDF using PyMuPDF."""
    doc = fitz.open()
    
    # Page 1
    page1 = doc.new_page()
    page1.insert_text((50, 50), "Project Atlas Release Plan\nVersion 1.0\nThis document outlines the core architecture and deployment schedule.", fontsize=12)
    
    # Page 2
    page2 = doc.new_page()
    page2.insert_text((50, 50), "Architecture Overview\nThe architecture consists of Layer 1 Document Understanding and Layer 2 Context Preparation.", fontsize=12)
    
    doc.set_metadata({
        "title": "Project Atlas Release Plan",
        "author": "Engineering Architecture Team",
        "subject": "System Specification",
    })
    
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


@pytest.fixture
def sample_docx_bytes():
    """Generates synthetic DOCX with headings and tables."""
    doc = docx.Document()
    doc.core_properties.title = "Engineering Standard Operating Procedures"
    doc.core_properties.author = "Quality Assurance Team"
    
    doc.add_heading("Engineering Standard Operating Procedures", level=1)
    doc.add_paragraph("All deployments must follow the zero-downtime rolling release checklist.")
    
    doc.add_heading("Deployment Checklist", level=2)
    table = doc.add_table(rows=3, cols=2)
    table.rows[0].cells[0].text = "Step"
    table.rows[0].cells[1].text = "Requirement"
    table.rows[1].cells[0].text = "Pre-flight"
    table.rows[1].cells[1].text = "Run automated regression tests"
    table.rows[2].cells[0].text = "Canary"
    table.rows[2].cells[1].text = "Monitor error rate for 15 minutes"
    
    doc.add_paragraph("Sign-off is required from lead engineer before traffic shift.")
    
    bio = io.BytesIO()
    doc.save(bio)
    return bio.getvalue()


@pytest.fixture
def sample_csv_bytes():
    """Generates synthetic CSV content."""
    csv_text = "ticket_id,severity,title,status,assignee\n" \
               "SEC-101,High,Fix CORS origin headers,In Progress,Alice\n" \
               "OPS-204,Medium,Upgrade database replica pool,Completed,Bob\n" \
               "DEV-305,Low,Update API documentation typos,Open,Charlie\n"
    return csv_text.encode("utf-8")


@pytest.fixture
def sample_txt_bytes():
    """Generates synthetic plain text/markdown content."""
    txt = "# Operational Incident Postmortem\n\n" \
          "Incident Date: 2026-11-20\n" \
          "Severity: Sev-2\n\n" \
          "## Root Cause Analysis\n\n" \
          "A configuration drift caused downstream cache saturation.\n\n" \
          "## Mitigations and Next Steps\n\n" \
          "Implement automatic circuit breaker thresholds."
    return txt.encode("utf-8")
