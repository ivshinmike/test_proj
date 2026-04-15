import sqlite3


def _ensure_column(connection: sqlite3.Connection, table_name: str, column_name: str, definition: str) -> None:
    """Add a column if it does not exist yet."""
    columns = connection.execute(f"PRAGMA table_info({table_name})").fetchall()
    existing_names = {column["name"] for column in columns}
    if column_name in existing_names:
        return
    connection.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {definition}")


def get_connection(database_path: str) -> sqlite3.Connection:
    """Create a new SQLite connection."""
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    return connection


def init_db(database_path: str) -> None:
    """Create tables if the database is empty."""
    with get_connection(database_path) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS orders (
                id TEXT PRIMARY KEY,
                source_channel TEXT NOT NULL,
                customer_name TEXT,
                customer_email TEXT,
                customer_phone TEXT,
                shipping_address TEXT,
                items_json TEXT NOT NULL,
                notes TEXT,
                raw_payload TEXT NOT NULL,
                validation_json TEXT NOT NULL DEFAULT '{}',
                clarification_questions_json TEXT NOT NULL DEFAULT '[]',
                customer_reply_text TEXT,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        _ensure_column(connection, "orders", "validation_json", "TEXT NOT NULL DEFAULT '{}'")
        _ensure_column(connection, "orders", "clarification_questions_json", "TEXT NOT NULL DEFAULT '[]'")
        _ensure_column(connection, "orders", "customer_reply_text", "TEXT")
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS processing_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id TEXT NOT NULL,
                source_channel TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                status TEXT NOT NULL,
                error_message TEXT,
                created_at TEXT NOT NULL,
                processed_at TEXT,
                FOREIGN KEY(order_id) REFERENCES orders(id)
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS order_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id TEXT NOT NULL,
                source_channel TEXT NOT NULL,
                direction TEXT NOT NULL,
                message_type TEXT NOT NULL,
                subject TEXT,
                body TEXT NOT NULL,
                delivery_status TEXT NOT NULL,
                metadata_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                FOREIGN KEY(order_id) REFERENCES orders(id)
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                request_id TEXT NOT NULL,
                order_id TEXT,
                actor_type TEXT NOT NULL,
                action TEXT NOT NULL,
                entity_type TEXT NOT NULL,
                entity_id TEXT,
                status TEXT NOT NULL,
                details_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            )
            """
        )
        connection.commit()
