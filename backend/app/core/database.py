from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator

from app.core.config import get_settings


def _utc_iso(days_ago: int = 0) -> str:
    dt = datetime.now(timezone.utc) - timedelta(days=days_ago)
    return dt.replace(microsecond=0).isoformat()


@contextmanager
def get_db_connection(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with row_factory set to sqlite3.Row."""
    path = db_path or get_settings().resolved_database_path
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_database(db_path: Path | None = None) -> None:
    """Create tables if missing and seed realistic e-commerce data once."""
    with get_db_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS customers (
                customer_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                tier TEXT NOT NULL DEFAULT 'standard',
                city TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS products (
                sku TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                price REAL NOT NULL,
                stock INTEGER NOT NULL,
                warranty_days INTEGER NOT NULL,
                is_final_sale INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS orders (
                order_id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                sku TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                total_amount REAL NOT NULL,
                status TEXT NOT NULL,
                shipping_address TEXT NOT NULL,
                tracking_number TEXT,
                created_at TEXT NOT NULL,
                delivered_at TEXT,
                FOREIGN KEY (customer_id) REFERENCES customers(customer_id),
                FOREIGN KEY (sku) REFERENCES products(sku)
            );

            CREATE TABLE IF NOT EXISTS refund_tickets (
                ticket_id TEXT PRIMARY KEY,
                order_id TEXT NOT NULL,
                customer_id TEXT NOT NULL,
                reason TEXT NOT NULL,
                refund_amount REAL NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                notes TEXT,
                FOREIGN KEY (order_id) REFERENCES orders(order_id),
                FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
            );

            CREATE TABLE IF NOT EXISTS threads (
                thread_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                last_agent TEXT,
                turn_count INTEGER NOT NULL DEFAULT 0
            );
            """
        )

        existing = conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        if existing > 0:
            return

        customers = [
            ("CUST-01", "Ayesha Khan", "ayesha.khan@example.com", "vip", "Austin, TX"),
            ("CUST-02", "Marcus Vance", "marcus.vance@example.com", "standard", "Seattle, WA"),
            ("CUST-03", "Elena Rostova", "elena.rostova@example.com", "vip", "Chicago, IL"),
            ("CUST-04", "Daniel Park", "daniel.park@example.com", "standard", "Denver, CO"),
            ("CUST-05", "Priya Patel", "priya.patel@example.com", "plus", "Boston, MA"),
        ]
        conn.executemany(
            "INSERT INTO customers (customer_id, name, email, tier, city) VALUES (?, ?, ?, ?, ?)",
            customers,
        )

        products = [
            ("SKU-ANC-900", "AeroSound Pro ANC Headphones", "Audio", 249.00, 34, 365, 0),
            ("SKU-KBD-450", "KeyForge Tactile Mechanical Keyboard", "Peripherals", 159.00, 12, 730, 0),
            ("SKU-MON-320", "Lumina 27-inch 4K USB-C Monitor", "Monitors", 499.00, 4, 730, 0),
            ("SKU-HUB-110", "VoltDock 11-in-1 Thunderbolt Hub", "Accessories", 89.00, 3, 365, 0),
            ("SKU-CAM-210", "ClearView 4K Streaming Webcam", "Peripherals", 129.00, 27, 365, 0),
            ("SKU-CLR-099", "Nomad Wool Laptop Sleeve (Clearance)", "Accessories", 29.00, 18, 0, 1),
            ("SKU-CHR-600", "ErgoLift Mesh Task Chair", "Furniture", 389.00, 2, 1095, 0),
        ]
        conn.executemany(
            """
            INSERT INTO products (sku, name, category, price, stock, warranty_days, is_final_sale)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            products,
        )

        orders = [
            ("ORD-1001", "CUST-01", "SKU-ANC-900", 1, 249.00, "delivered", "412 Congress Ave, Austin, TX 78701", "TRK-884120", _utc_iso(12), _utc_iso(9)),
            ("ORD-1002", "CUST-02", "SKU-KBD-450", 1, 159.00, "delivered", "901 Pine St, Seattle, WA 98101", "TRK-884290", _utc_iso(18), _utc_iso(14)),
            ("ORD-1003", "CUST-03", "SKU-MON-320", 1, 499.00, "processing", "230 N Michigan Ave, Chicago, IL 60601", None, _utc_iso(1), None),
            ("ORD-1004", "CUST-04", "SKU-HUB-110", 2, 178.00, "shipped", "1450 Blake St, Denver, CO 80202", "TRK-885011", _utc_iso(4), None),
            ("ORD-1005", "CUST-05", "SKU-CHR-600", 1, 389.00, "delivered", "75 Newbury St, Boston, MA 02116", "TRK-881004", _utc_iso(45), _utc_iso(41)),
            ("ORD-1006", "CUST-01", "SKU-CAM-210", 1, 129.00, "processing", "412 Congress Ave, Austin, TX 78701", None, _utc_iso(0), None),
            ("ORD-1007", "CUST-02", "SKU-CLR-099", 2, 58.00, "delivered", "901 Pine St, Seattle, WA 98101", "TRK-883300", _utc_iso(8), _utc_iso(5)),
            ("ORD-1008", "CUST-03", "SKU-ANC-900", 1, 249.00, "refunded", "230 N Michigan Ave, Chicago, IL 60601", "TRK-880112", _utc_iso(25), _utc_iso(22)),
            ("ORD-1009", "CUST-04", "SKU-KBD-450", 1, 159.00, "refunded", "1450 Blake St, Denver, CO 80202", "TRK-880550", _utc_iso(20), _utc_iso(17)),
            ("ORD-1010", "CUST-05", "SKU-MON-320", 1, 499.00, "delivered", "75 Newbury St, Boston, MA 02116", "TRK-884901", _utc_iso(6), _utc_iso(3)),
            ("ORD-1011", "CUST-01", "SKU-HUB-110", 1, 89.00, "delivered", "412 Congress Ave, Austin, TX 78701", "TRK-884777", _utc_iso(10), _utc_iso(7)),
            ("ORD-1012", "CUST-02", "SKU-CAM-210", 2, 258.00, "cancelled", "901 Pine St, Seattle, WA 98101", None, _utc_iso(15), None),
        ]
        conn.executemany(
            """
            INSERT INTO orders (
                order_id, customer_id, sku, quantity, total_amount,
                status, shipping_address, tracking_number, created_at, delivered_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            orders,
        )

        refund_tickets = [
            ("RFD-501", "ORD-1008", "CUST-03", "defective_audio", 249.00, "approved", _utc_iso(20), "Left earcup crackling on arrival; instant VIP replacement/refund issued."),
            ("RFD-502", "ORD-1009", "CUST-04", "damaged_in_transit", 159.00, "approved", _utc_iso(15), "Outer box crushed, spacebar stabilizer broken."),
        ]
        conn.executemany(
            """
            INSERT INTO refund_tickets (
                ticket_id, order_id, customer_id, reason, refund_amount, status, created_at, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            refund_tickets,
        )
