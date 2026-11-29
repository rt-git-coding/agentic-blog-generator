import psycopg
import psycopg
from psycopg.rows import dict_row
from langgraph.checkpoint.postgres import PostgresSaver

from mediumbloggenerator.config import get_database_url


DATABASE_URL = get_database_url()

_conn = psycopg.connect(
    DATABASE_URL,
    autocommit=True,
    row_factory=dict_row
)

checkpointer = PostgresSaver(_conn)
checkpointer.setup()

# class PostgresDBCheckpointer:
#     def __init__(self, db_url: str):
#         if not db_url:
#             raise ValueError(
#                 "DATABASE_URL is missing. Please add your Render PostgreSQL External Database URL to .env"
#             )
#         if "sslmode=" not in db_url:
#                 separator = "&" if "?" in db_url else "?"
#                 db_url = f"{db_url}{separator}sslmode=require"

#         self.db_url = db_url
#         self.conn = None

#     def connect(self):
#         self.conn = psycopg.connect(
#                         self.db_url,
#                         autocommit=True
#                     )
#         return self.conn

#     ### Print table details from database using the DATABASE_URL
#     def get_database_details(self):
#         try:
#             conn = self.connect()
#             cursor = conn.cursor()
#             cursor.execute(
#                 "SELECT table_name FROM information_schema.tables WHERE table_schema='public';"
#             )
#             tables = cursor.fetchall()
#             print("Tables in the database:")
#             for table in tables:
#                 print(table[0])
#         except Exception as e:
#             print("Error connecting to the database:", e)
#         finally:
#             if conn:
#                 cursor.close()
#                 conn.close()

#         return "Database connection successful. Tables printed above."

#     def save_checkpoint(self, key: str, value: str):
#         if not self.conn:
#             self.connect()
#         with self.conn.cursor() as cursor:
#             cursor.execute(
#                 "INSERT INTO checkpoints (key, value) VALUES (%s, %s) ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value",
#                 (key, value),
#             )
#             self.conn.commit()

#     def load_checkpoint(self, key: str) -> str:
#         if not self.conn:
#             self.connect()
#         with self.conn.cursor() as cursor:
#             cursor.execute("SELECT value FROM checkpoints WHERE key = %s", (key,))
#             result = cursor.fetchone()
#             return result[0] if result else None