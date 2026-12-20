import re
import tempfile
import xml.etree.ElementTree as ET
from typing import Annotated, Any

import duckdb
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.encoders import jsonable_encoder
from loguru import logger
from nanoid import generate

from ..dependencies import (
    get_api_key_id,
    get_duckdb_connection,
)

router = APIRouter(tags=["data"])

_SAFE_TABLE_RE = re.compile(r"^[A-Za-z0-9_]+$")


def make_safe_table_name(raw: str) -> str:
    base = raw.removesuffix(".csv")
    safe = re.sub(r"[^A-Za-z0-9_]", "_", base)
    prefix = generate(
        alphabet="_abcdefghijklmnopqrst", size=4
    ).lower()
    return f"{prefix}_{safe.lower()}"


def schemas_to_xml_str(
    payload: dict[str, Any],
) -> str:
    root = ET.Element("tables_schema")
    for tbl in payload.get("schemas", []):
        table_el = ET.SubElement(
            root, "table", {"name": tbl["table_name"]}
        )
        for col in tbl.get("schema", []):
            ((col_name, data_type),) = col.items()
            ET.SubElement(
                table_el,
                "column",
                {
                    "name": col_name,
                    "data_type": data_type,
                },
            )

    tree = ET.ElementTree(root)
    ET.indent(tree, space="  ")
    return ET.tostring(root, encoding="unicode")


def _validate_table_name(name: str) -> str:
    if not _SAFE_TABLE_RE.match(name):
        raise HTTPException(
            status_code=400,
            detail=(
                "Invalid table name. "
                "Only alphanumeric and underscore "
                "characters are allowed."
            ),
        )
    return name


@router.post(
    "/upload", status_code=status.HTTP_200_OK
)
async def upload_dataset(
    files: list[UploadFile],
    api_key_id: Annotated[
        str, Depends(get_api_key_id)
    ],
    duck_db_conn: Annotated[
        duckdb.DuckDBPyConnection,
        Depends(get_duckdb_connection),
    ],
) -> Any:
    schemas = []
    for file in files:
        table_name = make_safe_table_name(
            raw=file.filename or "uploaded_file.csv"
        )

        with tempfile.NamedTemporaryFile(
            mode="wb", suffix=".csv", delete=True
        ) as tmp:
            await file.seek(0)
            chunk_size = 1024 * 1024
            while True:
                chunk = await file.read(chunk_size)
                if not chunk:
                    break
                tmp.write(chunk)

            tmp.flush()
            duck_db_conn.execute(
                f"CREATE TABLE {table_name} AS "
                "SELECT * FROM read_csv_auto(?)",
                [tmp.name],
            )

        cols = duck_db_conn.execute(
            f'PRAGMA table_info("{table_name}")'
        ).fetchall()
        schema = [{c[1]: c[2]} for c in cols]
        schemas.append(
            {
                "table_name": table_name,
                "schema": schema,
            }
        )

    return jsonable_encoder(
        {
            "status": "success",
            "tables": [
                file.filename for file in files
            ],
            "tables_schema_xml": schemas_to_xml_str(
                {"schemas": schemas}
            ),
        }
    )


@router.get("/tables")
async def list_tables(
    api_key_id: Annotated[
        str, Depends(get_api_key_id)
    ],
    duck_db_conn: Annotated[
        duckdb.DuckDBPyConnection,
        Depends(get_duckdb_connection),
    ],
):
    tables_info = duck_db_conn.execute(
        """
        SELECT 
            table_name,
            estimated_size,
            column_count
        FROM duckdb_tables()
        WHERE NOT starts_with(table_name, 'duckdb_')
        ORDER BY estimated_size DESC
    """
    ).fetchall()

    tables = []
    for table in tables_info:
        tables.append(
            {
                "name": table[0],
                "rows": table[1],
                "columns": table[2],
            }
        )
    return jsonable_encoder(
        {
            "tables": tables,
            "total_tables": len(tables),
        }
    )


@router.delete("/tables/{table_name}")
async def drop_table(
    table_name: str,
    api_key_id: Annotated[
        str, Depends(get_api_key_id)
    ],
    duck_db_conn: Annotated[
        duckdb.DuckDBPyConnection,
        Depends(get_duckdb_connection),
    ],
):
    safe_name = _validate_table_name(table_name)
    try:
        duck_db_conn.execute(
            f'DROP TABLE "{safe_name}"'
        )
        return {
            "status": "success",
            "message": (
                f"Table '{safe_name}' "
                "dropped successfully"
            ),
        }
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"Failed to drop table: {e}",
        )


@router.delete("/tables")
async def clear_all_tables(
    api_key_id: Annotated[
        str, Depends(get_api_key_id)
    ],
    duck_db_conn: Annotated[
        duckdb.DuckDBPyConnection,
        Depends(get_duckdb_connection),
    ],
):
    tables = duck_db_conn.execute(
        "SHOW TABLES"
    ).fetchall()

    dropped = []
    for (tbl_name,) in tables:
        try:
            duck_db_conn.execute(
                f'DROP TABLE "{tbl_name}"'
            )
            dropped.append(tbl_name)
        except Exception as e:
            logger.error(
                "Error dropping table "
                "{table_name}: {e}",
                table_name=tbl_name,
                e=e,
            )

    return {
        "status": "success",
        "dropped_tables": dropped,
        "count": len(dropped),
    }


@router.post("/sample", status_code=status.HTTP_200_OK)
async def load_sample_dataset(
    api_key_id: Annotated[str, Depends(get_api_key_id)],
    duck_db_conn: Annotated[
        duckdb.DuckDBPyConnection,
        Depends(get_duckdb_connection),
    ],
) -> Any:
    """Load a built-in e-commerce sample dataset into DuckDB for instant querying."""
    duck_db_conn.execute("""
        CREATE OR REPLACE TABLE sample_customers AS
        SELECT * FROM (VALUES
            (1, 'Aarav Sharma', 'aarav@example.com', 'Mumbai', 'Enterprise', '2025-01-15'),
            (2, 'Maya Lin', 'maya@example.com', 'San Francisco', 'Pro', '2025-02-03'),
            (3, 'Liam OConnor', 'liam@example.com', 'London', 'Starter', '2025-03-19'),
            (4, 'Sofia Rossi', 'sofia@example.com', 'Milan', 'Enterprise', '2025-04-08'),
            (5, 'Noah Kim', 'noah@example.com', 'Seoul', 'Pro', '2025-05-22'),
            (6, 'Elena Vance', 'elena@example.com', 'New York', 'Enterprise', '2025-06-11')
        ) AS t(customer_id, name, email, city, tier, signup_date);
    """)
    duck_db_conn.execute("""
        CREATE OR REPLACE TABLE sample_products AS
        SELECT * FROM (VALUES
            (101, 'Cloud Analytics Suite', 'Software', 299.00, 120),
            (102, 'Vector DB Connector', 'Infrastructure', 149.00, 85),
            (103, 'SQL Copilot Pro', 'AI Tools', 49.00, 450),
            (104, 'Realtime ETL Pipeline', 'Infrastructure', 399.00, 60),
            (105, 'BI Dashboard Pack', 'Software', 99.00, 210)
        ) AS t(product_id, product_name, category, unit_price, stock_qty);
    """)
    duck_db_conn.execute("""
        CREATE OR REPLACE TABLE sample_orders AS
        SELECT * FROM (VALUES
            (1001, 1, 101, 2, 598.00, '2026-01-10', 'completed'),
            (1002, 2, 103, 5, 245.00, '2026-01-14', 'completed'),
            (1003, 4, 104, 1, 399.00, '2026-02-02', 'completed'),
            (1004, 1, 102, 3, 447.00, '2026-02-18', 'completed'),
            (1005, 6, 101, 4, 1196.00, '2026-03-05', 'completed'),
            (1006, 3, 105, 2, 198.00, '2026-03-21', 'pending'),
            (1007, 5, 103, 3, 147.00, '2026-04-01', 'completed'),
            (1008, 6, 104, 2, 798.00, '2026-04-12', 'completed')
        ) AS t(order_id, customer_id, product_id, quantity, total_amount, order_date, status);
    """)

    schemas = []
    for tbl in ("sample_customers", "sample_products", "sample_orders"):
        cols = duck_db_conn.execute(f'DESCRIBE "{tbl}"').fetchall()
        schemas.append(
            {
                "table_name": tbl,
                "schema": [{col[0]: col[1]} for col in cols],
            }
        )

    xml_str = schemas_to_xml_str({"schemas": schemas})
    return jsonable_encoder({"tables_schema_xml": xml_str})
