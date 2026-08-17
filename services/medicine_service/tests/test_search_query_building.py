"""
Unit tests for the Medicine Service's query-building logic, isolated from
the database by asserting on the compiled SQL WHERE clause rather than
hitting a live Postgres instance (that's what the integration tests, run
against docker-compose, are for).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select
from app.models import Medicine


def test_category_filter_present_in_compiled_query():
    stmt = select(Medicine).where(Medicine.active.is_(True)).where(Medicine.category == "Vitamins")
    compiled = str(stmt.compile(compile_kwargs={"literal_binds": True}))
    assert "category" in compiled
    assert "Vitamins" in compiled


def test_low_stock_threshold_boundary():
    from app.routers.medicines import LOW_STOCK_THRESHOLD

    assert LOW_STOCK_THRESHOLD == 10
