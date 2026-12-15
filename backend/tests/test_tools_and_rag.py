from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest

from app.agents.tools.analytics_tools import (
    analyze_refund_reasons,
    get_inventory_health_report,
    get_sales_and_refund_metrics,
)
from app.agents.tools.order_tools import (
    check_inventory,
    list_customer_orders,
    lookup_order,
    process_refund_request,
    update_shipping_address,
)
from app.agents.tools.policy_tools import list_policy_topics, search_store_policies
from app.core.config import get_settings
from app.core.database import init_database


@pytest.fixture(autouse=True)
def temp_db(monkeypatch):
    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "test_ecom.db"
        monkeypatch.setenv("DATABASE_PATH", str(db_file))
        get_settings.cache_clear()
        init_database(db_file)
        yield db_file
        get_settings.cache_clear()


def test_lookup_order_and_customer():
    res = json.loads(lookup_order.invoke({"order_id": "ORD-1001"}))
    assert res["found"] is True
    assert res["order"]["customer_name"] == "Ayesha Khan"
    assert res["order"]["customer_tier"] == "vip"

    cust = json.loads(list_customer_orders.invoke({"customer_query": "Ayesha"}))
    assert cust["found"] is True
    assert len(cust["orders"]) >= 2


def test_refund_eligibility_and_final_sale_rules():
    # ORD-1007 is final sale clearance sleeve delivered 5 days ago; non-damage should fail
    denied = json.loads(
        process_refund_request.invoke({"order_id": "ORD-1007", "reason": "changed mind"})
    )
    assert denied["approved"] is False
    assert "Final Sale" in denied["reason_rejected"]

    # ORD-1005 was delivered 41 days ago to Plus customer (30-day window) -> rejected
    expired = json.loads(
        process_refund_request.invoke({"order_id": "ORD-1005", "reason": "too firm"})
    )
    assert expired["approved"] is False
    assert "exceeding the 30-day" in expired["reason_rejected"]

    # ORD-1002 was delivered 14 days ago -> approved
    approved = json.loads(
        process_refund_request.invoke({"order_id": "ORD-1002", "reason": "key chatter"})
    )
    assert approved["approved"] is True
    assert approved["new_order_status"] == "refunded"
    assert approved["ticket_id"].startswith("RFD-")


def test_shipping_address_update_rules():
    # ORD-1003 is 'processing' -> allowed
    ok = json.loads(
        update_shipping_address.invoke(
            {"order_id": "ORD-1003", "new_address": "500 W Madison St, Chicago, IL 60661"}
        )
    )
    assert ok["updated"] is True

    # ORD-1004 is 'shipped' -> blocked
    blocked = json.loads(
        update_shipping_address.invoke(
            {"order_id": "ORD-1004", "new_address": "999 Elm St, Denver, CO 80202"}
        )
    )
    assert blocked["updated"] is False
    assert "shipped" in blocked["error"]


def test_policy_rag_search():
    res = json.loads(
        search_store_policies.invoke(
            {"query": "VIP return window days refund", "category": "returns"}
        )
    )
    assert len(res["matches"]) >= 1
    doc_ids = [m["doc_id"] for m in res["matches"]]
    assert "POL-RETURNS-01" in doc_ids

    topics = json.loads(list_policy_topics.invoke({}))
    assert len(topics["policy_documents"]) >= 5


def test_analytics_tools():
    metrics = json.loads(get_sales_and_refund_metrics.invoke({"period_days": 60}))
    assert metrics["total_orders"] == 12
    assert metrics["gross_revenue"] > 0

    reasons = json.loads(analyze_refund_reasons.invoke({}))
    assert reasons["total_refund_tickets"] >= 2

    inv = json.loads(get_inventory_health_report.invoke({"low_stock_threshold": 5}))
    assert len(inv["critical_stock_skus"]) >= 1
    assert len(inv["low_stock_skus"]) >= 1

    stock = json.loads(check_inventory.invoke({"product_query": "Monitor"}))
    assert stock["found"] is True
