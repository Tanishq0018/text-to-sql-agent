from typing import Literal

from pydantic import BaseModel, SecretStr


class DatabaseConfig(BaseModel):
    host: str = "localhost"
    database: str = "text_to_sql"
    user: str = "postgres"
    password: SecretStr = SecretStr("changeme")
    port: int = 5432


class PostgresDatabaseConfig(DatabaseConfig):
    backend: Literal["sqlite", "postgres"] = "sqlite"
    sqlite_path: str = "data/app.db"
    schema_name: str = "public"
    pool_min_size: int = 0
    pool_max_size: int = 5

    sslmode: str = "prefer"

    @property
    def connection_string(self) -> str:
        return (
            f"dbname={self.database} "
            f"user={self.user} "
            f"password="
            f"{self.password.get_secret_value()} "
            f"host={self.host} "
            f"port={self.port} "
            f"sslmode={self.sslmode}"
        )
