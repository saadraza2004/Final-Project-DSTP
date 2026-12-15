from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from langchain_core.tools import tool

from app.core.database import get_db_connection


def _days_since(iso_timestamp: str | None) -> int | None:
    if not iso_timestamp:
        return None
    try:
        dt = datetime.fromisoformat(iso_timestamp)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0, (datetime.now(timezone.utc) - dt).days)
    except ValueError:
        return None


@tool
def lookup_order(order_id: str) -> str:
    """Look up complete details for a specific order ID (e.g., ORD-1001), including customer tier, product details, delivery date, and return eligibility metadata."""
    normalized = order_id.strip().upper()
    with get_db_connection() as conn:
        row = conn.execute(
            """
            SELECT
                o.order_id, o.quantity, o.total_amount, o.status,
                o.shipping_address, o.tracking_number, o.created_at, o.delivered_at,
                c.customer_id, c.name AS customer_name, c.email AS customer_email, c.tier AS customer_tier,
                p.sku, p.name AS product_name, p.category, p.price, p.warranty_days, p.is_final_sale
            FROM orders o
            JOIN customers c ON o.customer_id = c.customer_id
            JOIN products p ON o.sku = p.sku
            WHERE UPPER(o.order_id) = ?
            """,
            (normalized,),
        ).fetchone()

        if not row:
            return json.dumps({"found": False, "error": f"Order '{normalized}' was not found."})

        ticket = conn.execute(
            "SELECT ticket_id, reason, refund_amount, status, created_at FROM refund_tickets WHERE order_id = ?",
            (row["order_id"],),
        ).fetchone()

    data = dict(row)
    data["is_final_sale"] = bool(data["is_final_sale"])
    data["days_since_delivery"] = _days_since(data["delivered_at"])
    data["refund_ticket"] = dict(ticket) if ticket else None
    return json.dumps({"found": True, "order": data}, indent=2)


@tool
def list_customer_orders(customer_query: str) -> str:
    """List all orders for a customer by customer_id (e.g., CUST-01), email, or partial name."""
    q = customer_query.strip()
    like_q = f"%{q}%"
    with get_db_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                c.customer_id, c.name AS customer_name, c.email, c.tier,
                o.order_id, o.status, o.total_amount, o.quantity, o.created_at, o.delivered_at,
                p.sku, p.name AS product_name
            FROM customers c
            LEFT JOIN orders o ON c.customer_id = o.customer_id
            LEFT JOIN products p ON o.sku = p.sku
            WHERE UPPER(c.customer_id) = UPPER(?)
               OR LOWER(c.email) = LOWER(?)
               OR LOWER(c.name) LIKE LOWER(?)
            ORDER BY o.created_at DESC
            """,
            (q, q, like_q),
        ).fetchall()

    if not rows:
        return json.dumps({"found": False, "error": f"No customer matched '{customer_query}'."})

    customer = {
        "customer_id": rows[0]["customer_id"],
        "name": rows[0]["customer_name"],
        "email": rows[0]["email"],
        "tier": rows[0]["tier"],
    }
    orders = [
        {
            "order_id": r["order_id"],
            "product_name": r["product_name"],
            "sku": r["sku"],
            "quantity": r["quantity"],
            "total_amount": r["total_amount"],
            "status": r["status"],
            "created_at": r["created_at"],
            "delivered_at": r["delivered_at"],
        }
        for r in rows
        if r["order_id"] is not None
    ]
    return json.dumps({"found": True, "customer": customer, "orders": orders}, indent=2)


@tool
def check_inventory(product_query: str) -> str:
    """Check product catalog, pricing, available stock, warranty duration, and final-sale status by SKU, product name, or category."""
    q = product_query.strip()
    like_q = f"%{q}%"
    with get_db_connection() as conn:
        rows = conn.execute(
            """
            SELECT sku, name, category, price, stock, warranty_days, is_final_sale
            FROM products
            WHERE UPPER(sku) = UPPER(?)
               OR LOWER(name) LIKE LOWER(?)
               OR LOWER(category) LIKE LOWER(?)
            ORDER BY name ASC
            """,
            (q, like_q, like_q),
        ).fetchall()

    if not rows:
        return json.dumps({"found": False, "error": f"No products matched '{product_query}'."})

    items = []
    for r in rows:
        d = dict(r)
        d["is_final_sale"] = bool(d["is_final_sale"])
        d["stock_status"] = (
            "CRITICAL" if d["stock"] <= 2 else "LOW" if d["stock"] <= 5 else "IN_STOCK"
        )
        items.append(d)
    return json.dumps({"found": True, "products": items}, indent=2)


@tool
def process_refund_request(order_id: str, reason: str) -> str:
    """Process a refund for an eligible order in the database. Checks order status, final-sale rules, and return window (30 days standard/plus, 45 days VIP) before creating a refund ticket."""
    normalized = order_id.strip().upper()
    clean_reason = reason.strip() or "customer_request"
    reason_lower = clean_reason.lower()
    is_damage_or_defect = any(
        kw in reason_lower for kw in ("damage", "defect", "broken", "doa", "cracked", "faulty")
    )

    with get_db_connection() as conn:
        row = conn.execute(
            """
            SELECT
                o.order_id, o.customer_id, o.total_amount, o.status, o.delivered_at,
                c.name AS customer_name, c.tier AS customer_tier,
                p.name AS product_name, p.is_final_sale, p.warranty_days
            FROM orders o
            JOIN customers c ON o.customer_id = c.customer_id
            JOIN products p ON o.sku = p.sku
            WHERE UPPER(o.order_id) = ?
            """,
            (normalized,),
        ).fetchone()

        if not row:
            return json.dumps({"approved": False, "error": f"Order '{normalized}' not found."})

        if row["status"] in ("refunded", "cancelled"):
            return json.dumps(
                {
                    "approved": False,
                    "order_id": row["order_id"],
                    "error": f"Order is already '{row['status']}' and cannot be refunded again.",
                }
            )

        days_delivered = _days_since(row["delivered_at"])
        if row["is_final_sale"]:
            if not (is_damage_or_defect and days_delivered is not None and days_delivered <= 7):
                return json.dumps(
                    {
                        "approved": False,
                        "order_id": row["order_id"],
                        "reason_rejected": (
                            f"{row['product_name']} is marked Final Sale / Clearance. "
                            "Per POL-RETURNS-02, final-sale items are only refundable if damaged/DOA within 7 days of delivery."
                        ),
                    }
                )

        max_window = 45 if row["customer_tier"] == "vip" else 30
        if row["status"] == "delivered" and days_delivered is not None and days_delivered > max_window:
            if not (is_damage_or_defect and days_delivered <= row["warranty_days"]):
                return json.dumps(
                    {
                        "approved": False,
                        "order_id": row["order_id"],
                        "days_since_delivery": days_delivered,
                        "allowed_window_days": max_window,
                        "reason_rejected": (
                            f"Order was delivered {days_delivered} days ago, exceeding the {max_window}-day "
                            f"return window for {row['customer_tier']} tier customers (POL-RETURNS-01)."
                        ),
                    }
                )

        ticket_id = f"RFD-{uuid.uuid4().hex[:6].upper()}"
        now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        conn.execute(
            "UPDATE orders SET status = 'refunded' WHERE order_id = ?",
            (row["order_id"],),
        )
        conn.execute(
            """
            INSERT INTO refund_tickets (
                ticket_id, order_id, customer_id, reason, refund_amount, status, created_at, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ticket_id,
                row["order_id"],
                row["customer_id"],
                clean_reason,
                row["total_amount"],
                "approved",
                now_iso,
                f"Automated multi-agent refund approval for {row['customer_tier']} tier customer.",
            ),
        )

    return json.dumps(
        {
            "approved": True,
            "ticket_id": ticket_id,
            "order_id": row["order_id"],
            "customer_name": row["customer_name"],
            "product_name": row["product_name"],
            "refund_amount": row["total_amount"],
            "new_order_status": "refunded",
            "created_at": now_iso,
        },
        indent=2,
    )


@tool
def update_shipping_address(order_id: str, new_address: str) -> str:
    """Update the shipping address of an order. Only succeeds if the order is currently in 'processing' status before carrier dispatch."""
    normalized = order_id.strip().upper()
    clean_addr = new_address.strip()
    if len(clean_addr) < 8:
        return json.dumps({"updated": False, "error": "Provided shipping address is too short."})

    with get_db_connection() as conn:
        row = conn.execute(
            "SELECT order_id, status, shipping_address, tracking_number FROM orders WHERE UPPER(order_id) = ?",
            (normalized,),
        ).fetchone()
        if not row:
            return json.dumps({"updated": False, "error": f"Order '{normalized}' not found."})

        if row["status"] != "processing":
            return json.dumps(
                {
                    "updated": False,
                    "order_id": row["order_id"],
                    "current_status": row["status"],
                    "tracking_number": row["tracking_number"],
                    "error": (
                        f"Cannot modify address because order status is '{row['status']}'. "
                        "Per POL-SHIPPING-01, addresses can only be modified while status is 'processing'."
                    ),
                }
            )

        old_addr = row["shipping_address"]
        conn.execute(
            "UPDATE orders SET shipping_address = ? WHERE order_id = ?",
            (clean_addr, row["order_id"]),
        )

    return json.dumps(
        {
            "updated": True,
            "order_id": row["order_id"],
            "previous_address": old_addr,
            "new_address": clean_addr,
            "status": "processing",
        },
        indent=2,
    )
