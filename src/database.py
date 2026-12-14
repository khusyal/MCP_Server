import sqlite3
from pathlib import Path

project_root = Path(__file__).resolve().parents[1]
data_dir = project_root / "data"
db_path = data_dir / "orders.db"

def init_db() -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_number TEXT NOT NULL UNIQUE,
                customer_name TEXT NOT NULL,
                product_name TEXT NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 1,
                total_amount REAL NOT NULL,
                status TEXT DEFAULT 'pending',
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
    finally:
        conn.close()


def save_order(order: dict) -> dict:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    try:
        conn.execute(
            """
            INSERT INTO orders (
                order_number, customer_name, product_name, quantity, total_amount, status
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                order["order_number"],
                order["customer_name"],
                order["product_name"],
                order["quantity"],
                order["total_amount"],
                order["status"],
            )
        )
        conn.commit()
        record = conn.execute(
            "SELECT * FROM orders WHERE order_number = ?",
            (order["order_number"],),
        ).fetchone()
    except sqlite3.IntegrityError:
        return {"error": f"the order_number {order['order_number']} already exists"}
    finally:
        conn.close()

    return dict(record)


def get_all_orders() -> list[dict]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row

    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM orders ORDER BY id")
        rows = cur.fetchall()
    finally:
        conn.close()

    return [dict(row) for row in rows]


def update_order_status_in_db(order_id: int, status: str) -> dict:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute(
            """
            UPDATE orders
            SET status = ?
            WHERE id = ?
            """,
            (status, order_id),
        )
        conn.commit()
        record = conn.execute(
            """
            SELECT * FROM orders
            WHERE id = ?
            """,
            (order_id,),
        ).fetchone()
    finally:
        conn.close()

    if record is None:
        return {"error": f"the order id {order_id} does not exist"}
    return dict(record)


def delete_order_from_db(order_id: int) -> dict:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        record = conn.execute(
            """
            SELECT * FROM orders
            WHERE id = ?
            """,
            (order_id,),
        ).fetchone()
        if record is None:
            return {"error": f"the order id {order_id} does not exist"}

        conn.execute(
            """
            DELETE FROM orders
            WHERE id = ?
            """,
            (order_id,),
        )
        conn.commit()
    finally:
        conn.close()

    return {"message": f"Order with id {order_id} has been deleted successfully."}


def delete_all_orders_from_db() -> dict:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("DELETE FROM orders")
        conn.commit()
    finally:
        conn.close()
    return {"message": "All orders have been deleted successfully."}
