import os
from pathlib import Path
import psycopg
from psycopg.rows import dict_row
from contextlib import contextmanager
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(dotenv_path=BASE_DIR / ".env", override=True)

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError(
        f"DATABASE_URL is missing! Please add your Supabase DATABASE_URL in {BASE_DIR / '.env'}"
    )


def get_connection():
    try:
        return psycopg.connect(
            DATABASE_URL,
            row_factory=dict_row,
            prepare_threshold=None,
        )
    except psycopg.Error as error:
        print("Supabase PostgreSQL Connection Error:", error)
        raise


class CursorWrapper:
    def __init__(self, cursor):
        self._cursor = cursor
        self.lastrowid = None

    @property
    def rowcount(self):
        return self._cursor.rowcount

    def fetchone(self):
        return self._cursor.fetchone()

    def fetchall(self):
        return self._cursor.fetchall()

    def executemany(self, query, params_seq):
        sql = query.replace("?", "%s")
        self._cursor.executemany(sql, params_seq)


class DatabaseSession:
    def __init__(self, raw_cursor):
        self.cursor = CursorWrapper(raw_cursor)

    def execute(self, query, params=None):
        sql = query.strip().replace("?", "%s")
        upper_sql = sql.upper()

        if (
            upper_sql.startswith("INSERT INTO CHURN_PREDICTIONS")
            or upper_sql.startswith("INSERT INTO USERS")
        ) and "RETURNING" not in upper_sql:
            sql = sql.rstrip(";") + " RETURNING id"
            self.cursor._cursor.execute(sql, tuple(params or ()))
            row = self.cursor._cursor.fetchone()
            self.cursor.lastrowid = row["id"] if row else None
        else:
            self.cursor._cursor.execute(sql, tuple(params or ()))

        return self.cursor


@contextmanager
def get_db():
    connection = None
    raw_cursor = None
    try:
        connection = get_connection()
        raw_cursor = connection.cursor()
        db = DatabaseSession(raw_cursor)
        yield db
        connection.commit()
    except Exception:
        if connection and not connection.closed:
            connection.rollback()
        raise
    finally:
        if raw_cursor:
            raw_cursor.close()
        if connection and not connection.closed:
            connection.close()


def init_db():
    with get_db() as db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                username VARCHAR(30) NOT NULL UNIQUE,
                email VARCHAR(120) NOT NULL UNIQUE,
                password_hash VARCHAR(255) NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS churn_predictions (
                id BIGSERIAL PRIMARY KEY,
                user_id INT NOT NULL,
                customer_ref VARCHAR(40) NOT NULL DEFAULT 'MANUAL-ENTRY',
                features_json TEXT NOT NULL,
                predicted_class SMALLINT NOT NULL,
                churn_probability NUMERIC(10, 8) NOT NULL,
                risk_score NUMERIC(6, 2) NOT NULL,
                risk_level VARCHAR(20) NOT NULL,
                recommendation TEXT NOT NULL,
                case_status VARCHAR(45) NOT NULL DEFAULT 'Open',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_churn_user
                    FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            )
            """
        )

        db.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_churn_predictions_user
            ON churn_predictions(user_id)
            """
        )
    print("ChurnGuard AI | Supabase Connected & Tables Verified!")