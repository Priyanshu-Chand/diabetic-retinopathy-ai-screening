import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import MetaData, Table, Column, Integer

from backend.scripts import database_common
from backend.scripts.setup_database import _exec_utility


def env_text(app_password="P@ss:/word#1", admin_password="Local!Admin"):
    return f"""DATABASE_URL=postgresql+psycopg://retinacare_user:URL_ENCODED_PASSWORD@127.0.0.1:5432/dr_screening_db
POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=5432
POSTGRES_USER=retinacare_user
POSTGRES_PASSWORD={app_password}
POSTGRES_DB=dr_screening_db
POSTGRES_ADMIN_HOST=127.0.0.1
POSTGRES_ADMIN_PORT=5432
POSTGRES_ADMIN_USER=postgres
POSTGRES_ADMIN_PASSWORD={admin_password}
"""


class DatabaseSetupUtilityTests(unittest.TestCase):
    def test_uses_discrete_config_and_escapes_password_in_url(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text(env_text(), encoding="utf-8")
            config = database_common.load_database_config(path, environ={})
        self.assertEqual(config.database_name, "dr_screening_db")
        self.assertEqual(config.app_url.password, "P@ss:/word#1")
        self.assertEqual(config.app_url.database, "dr_screening_db")
        self.assertNotIn("P@ss", repr(config))

    def test_rejects_unfilled_credentials_without_showing_them(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text(env_text("REPLACE_ME", "REPLACE_ME"), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "POSTGRES_PASSWORD"):
                database_common.load_database_config(path, environ={})

    def test_process_environment_overrides_env_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text(env_text(), encoding="utf-8")
            config = database_common.load_database_config(path, environ={
                "DATABASE_URL": "postgresql+psycopg://runtime:Secret%40Pass@localhost:5432/runtime_db",
                "POSTGRES_ADMIN_USER": "postgres",
                "POSTGRES_ADMIN_PASSWORD": "AdminSecret",
            })
        self.assertEqual(config.database_name, "runtime_db")
        self.assertEqual(config.app_url.password, "Secret@Pass")

    def test_schema_verifier_detects_missing_model_table(self):
        metadata = MetaData()
        Table("required_table", metadata, Column("id", Integer, primary_key=True))

        class FakeInspector:
            def get_table_names(self, schema=None):
                return []

            def get_enums(self, schema=None):
                return []

        with patch.object(database_common, "inspect", return_value=FakeInspector()):
            issues = database_common.inspect_schema(object(), metadata)
        self.assertEqual(issues, ["Missing table: public.required_table"])

    def test_utility_sql_uses_server_formatting_and_bound_values(self):
        class Result:
            def scalar_one(self):
                return "CREATE ROLE \"user\" LOGIN PASSWORD 'hidden'"

        class Connection:
            def __init__(self):
                self.calls = []

            def execute(self, statement, params):
                self.calls.append((str(statement), params))
                return Result()

            def exec_driver_sql(self, statement):
                self.calls.append(statement)

        connection = Connection()
        _exec_utility(connection, "SELECT format(...) ", {"role": "user", "password": "hidden"})
        self.assertEqual(connection.calls[-1], "CREATE ROLE \"user\" LOGIN PASSWORD 'hidden'")
        self.assertNotIn("hidden", connection.calls[0][0])


if __name__ == "__main__":
    unittest.main()
