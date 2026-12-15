from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from langchain_core.tools import tool

from app.core.database import get_db_connection


@tool
def get_sales_and_refund_metrics(period_days: int = 60, category: str = "all") -> str:
    """Compute operational sales, refund rate, order status breakdown, and revenue by product category over the last N days."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=max(1, period_days))).isoformat()
    cat_filter = category.strip()

    with get_db_connection() as conn:
        params: list = [cutoff]
        where_cat = ""
        if cat_filter and cat_filter.lower() != "all":
            where_cat = " AND LOWER(p.category) = LOWER(?)"
            params.append(cat_filter)

        rows = conn.execute(
            f"""
            SELECT o.order_id, o.total_amount, o.status, o.quantity, p.category, p.name AS product_name
            FROM orders o
            JOIN products p ON o.sku = p.sku
            WHERE o.created_at >= ? {where_cat}
            """,
            params,
        ).fetchall()

    if not rows:
        return json.dumps(
            {"period_days": period_days, "category": category, "total_orders": 0, "message": "No orders in period."}
        )

    total_orders = len(rows)
    gross_revenue = round(sum(r["total_amount"] for r in rows if r["status"] != "cancelled"), 2)
    refunded_amount = round(sum(r["total_amount"] for r in rows if r["status"] == "refunded"), 2)
    net_revenue = round(gross_revenue - refunded_amount, 2)

    status_counts: dict[str, int] = {}
    category_revenue: dict[str, float] = {}
    for r in rows:
        st = r["status"]
        status_counts[st] = status_counts.get(st, 0) + 1
        if st != "cancelled":
            cat = r["category"]
            category_revenue[cat] = round(category_revenue.get(cat, 0.0) + r["total_amount"], 2)

    non_cancelled = total_orders - status_counts.get("cancelled", 0)
    refund_count = status_counts.get("refunded", 0)
    refund_rate_pct = round((refund_count / non_cancelled) * 100, 2) if non_cancelled else 0.0

    return json.dumps(
        {
            "period_days": period_days,
            "category_filter": category,
            "total_orders": total_orders,
            "non_cancelled_orders": non_cancelled,
            "gross_revenue": gross_revenue,
            "refunded_amount": refunded_amount,
            "net_revenue": net_revenue,
            "refund_rate_percent": refund_rate_pct,
            "orders_by_status": status_counts,
            "revenue_by_category": category_revenue,
        },
        indent=2,
    )


@tool
def analyze_refund_reasons() -> str:
    """Analyze all refund tickets in the database grouped by reason and customer tier."""
    with get_db_connection() as conn:
        rows = conn.execute(
            """
            SELECT r.ticket_id, r.order_id, r.reason, r.refund_amount, r.status, r.created_at, r.notes,
                   c.name AS customer_name, c.tier AS customer_tier, p.name AS product_name
            FROM refund_tickets r
            JOIN customers c ON r.customer_id = c.customer_id
            JOIN orders o ON r.order_id = o.order_id
            JOIN products p ON o.sku = p.sku
            ORDER BY r.created_at DESC
            """
        ).fetchall()

    by_reason: dict[str, dict] = {}
    by_tier: dict[str, int] = {}
    tickets = []
    for r in rows:
        reason = r["reason"]
        entry = by_reason.setdefault(reason, {"count": 0, "total_refunded": 0.0})
        entry["count"] += 1
        entry["total_refunded"] = round(entry["total_refunded"] + r["refund_amount"], 2)
        tier = r["customer_tier"]
        by_tier[tier] = by_tier.get(tier, 0) + 1
        tickets.append(dict(r))

    return json.dumps(
        {
            "total_refund_tickets": len(tickets),
            "breakdown_by_reason": by_reason,
            "breakdown_by_customer_tier": by_tier,
            "recent_tickets": tickets,
        },
        indent=2,
    )


@tool
def get_inventory_health_report(low_stock_threshold: int = 5) -> str:
    """Audit product inventory levels, identifying CRITICAL (<=2 units) and LOW (<=threshold) stock SKUs along with total inventory value."""
    with get_db_connection() as conn:
        rows = conn.execute(
            "SELECT sku, name, category, price, stock, is_final_sale FROM products ORDER BY stock ASC"
        ).fetchall()

    critical = []
    low = []
    healthy = []
    total_value = 0.0
    for r in rows:
        item = dict(r)
        item["inventory_value"] = round(item["price"] * item["stock"], 2)
        item["is_final_sale"] = bool(item["is_final_sale"])
        total_value += item["inventory_value"]
        if item["stock"] <= 2:
            item["alert"] = "CRITICAL_STOCK"
            critical.append(item)
        elif item["stock"] <= low_stock_threshold:
            item["alert"] = "LOW_STOCK"
            low.append(item)
        else:
            item["alert"] = "HEALTHY"
            healthy.append(item)

    return json.dumps(
        {
            "total_skus": len(rows),
            "total_inventory_value": round(total_value, 2),
            "critical_stock_skus": critical,
            "low_stock_skus": low,
            "healthy_stock_count": len(healthy),
        },
        indent=2,
    )
