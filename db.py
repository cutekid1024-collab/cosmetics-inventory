"""TiDB Cloud(MySQL 호환) 연결 및 CRUD 데이터베이스 계층."""

from contextlib import contextmanager
import os
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional, Tuple

import pymysql
from pymysql.cursors import DictCursor

from validators import validate_product_input, validate_stock_log_input

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None

try:
    import certifi
except ImportError:  # pragma: no cover
    certifi = None

try:
    import streamlit as st
except ImportError:  # pragma: no cover
    st = None

try:
    import tomllib  # Python 3.11+
except ImportError:  # pragma: no cover
    tomllib = None  # type: ignore[assignment]

try:
    import toml as _toml
except ImportError:  # pragma: no cover
    _toml = None


PROJECT_DIR = Path(__file__).resolve().parent
LOCAL_ENV_PATH = PROJECT_DIR / ".env"
LOCAL_SECRETS_PATH = PROJECT_DIR / ".streamlit" / "secrets.toml"


_SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS products (
        product_id BIGINT AUTO_INCREMENT PRIMARY KEY,
        product_name VARCHAR(255) NOT NULL,
        stock_qty INT NOT NULL DEFAULT 0,
        CONSTRAINT chk_products_stock_qty CHECK (stock_qty >= 0)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS stock_logs (
        log_id BIGINT AUTO_INCREMENT PRIMARY KEY,
        product_id BIGINT NOT NULL,
        change_type ENUM('IN', 'OUT') NOT NULL,
        quantity INT NOT NULL,
        expiration_date DATE NOT NULL,
        log_date DATE NOT NULL,
        memo VARCHAR(255) NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT fk_stock_logs_product
            FOREIGN KEY (product_id) REFERENCES products(product_id)
            ON DELETE CASCADE,
        CONSTRAINT chk_stock_logs_quantity CHECK (quantity > 0)
    )
    """,
)

_ENV_KEY_ALIASES: Dict[str, Tuple[str, ...]] = {
    "host": ("TIDB_HOST", "DB_HOST"),
    "port": ("TIDB_PORT", "DB_PORT"),
    "user": ("TIDB_USER", "DB_USER"),
    "password": ("TIDB_PASSWORD", "DB_PASSWORD"),
    "database": ("TIDB_DATABASE", "DB_DATABASE", "DB_NAME"),
    "ssl_ca": ("TIDB_SSL_CA", "DB_SSL_CA"),
    "ssl_enabled": ("TIDB_SSL_ENABLED", "DB_SSL_ENABLED"),
}


def _clean_setting_value(value: Any) -> Optional[str]:
    """None, 공백, 빈 따옴표 문자열("", '')을 빈 값(None)으로 정규화한다."""
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    text = str(value).strip()
    if text in ("", '""', "''"):
        return None
    return text


def _extract_tidb_section(data: Any) -> Dict[str, Any]:
    """TOML/secrets 객체에서 [tidb] 섹션 또는 최상위 키 딕셔너리를 추출한다."""
    if data is None:
        return {}
    try:
        if "tidb" in data:
            return dict(data["tidb"])
        return {k: data[k] for k in data}
    except Exception:
        return {}


def _read_local_secrets_file() -> Dict[str, Any]:
    """프로젝트 폴더 내 .streamlit/secrets.toml 파일을 직접 읽어 [tidb] 설정을 반환한다."""
    if not LOCAL_SECRETS_PATH.is_file():
        return {}
    try:
        if tomllib is not None:
            with LOCAL_SECRETS_PATH.open("rb") as fp:
                parsed = tomllib.load(fp)
        elif _toml is not None:
            with LOCAL_SECRETS_PATH.open("r", encoding="utf-8") as fp:
                parsed = _toml.load(fp)
        else:
            return {}
    except Exception as exc:
        raise ValueError(f"로컬 secrets.toml 파싱에 실패했습니다 ({LOCAL_SECRETS_PATH}): {exc}") from exc
    return _extract_tidb_section(parsed)


def _read_from_secrets() -> Dict[str, Any]:
    """프로젝트 로컬 .streamlit/secrets.toml을 최우선으로 읽고, 누락 항목만 st.secrets에서 보완한다."""
    st_secrets: Dict[str, Any] = {}
    if st is not None:
        try:
            st_secrets = _extract_tidb_section(st.secrets)
        except Exception:
            st_secrets = {}

    local_secrets = _read_local_secrets_file()
    merged = dict(st_secrets)
    for key, value in local_secrets.items():
        if _clean_setting_value(value) is not None:
            merged[key] = value
    return merged


def _resolve_setting(
    key: str,
    secrets_map: Dict[str, Any],
    default: Optional[str] = None,
) -> Optional[str]:
    """유효한(비어 있지 않은) 환경변수(os.getenv) 우선, 미지정 시 secrets에서 설정값을 조회한다."""
    for env_key in _ENV_KEY_ALIASES.get(key, ()):
        cleaned_env = _clean_setting_value(os.getenv(env_key))
        if cleaned_env is not None:
            return cleaned_env

    for candidate in (key, *_ENV_KEY_ALIASES.get(key, ())):
        if candidate in secrets_map:
            cleaned_secret = _clean_setting_value(secrets_map[candidate])
            if cleaned_secret is not None:
                return cleaned_secret

    return default


def _parse_bool(value: Optional[str], default: bool = True) -> bool:
    """문자열 불리언 설정값을 bool로 변환한다."""
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "y", "on")


def load_db_config() -> Dict[str, Any]:
    """프로젝트 로컬 .env 또는 .streamlit/secrets.toml(st.secrets 포함)에서 TiDB Cloud 접속 정보를 로드한다."""
    if load_dotenv is not None and LOCAL_ENV_PATH.is_file():
        load_dotenv(dotenv_path=LOCAL_ENV_PATH)

    secrets_map = _read_from_secrets()

    host = _resolve_setting("host", secrets_map)
    port_raw = _resolve_setting("port", secrets_map, default="4000")
    user = _resolve_setting("user", secrets_map)
    password = _resolve_setting("password", secrets_map)
    database = _resolve_setting("database", secrets_map)
    ssl_ca = _resolve_setting("ssl_ca", secrets_map)
    ssl_enabled = _parse_bool(_resolve_setting("ssl_enabled", secrets_map), default=True)

    missing = [
        name
        for name, val in (
            ("host (TIDB_HOST)", host),
            ("user (TIDB_USER)", user),
            ("password (TIDB_PASSWORD)", password),
            ("database (TIDB_DATABASE)", database),
        )
        if not val
    ]
    if missing:
        raise ValueError(
            "TiDB 접속 정보가 누락되었습니다. 환경변수 또는 .streamlit/secrets.toml을 확인해 주세요: "
            + ", ".join(missing)
        )

    try:
        port = int(port_raw)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise ValueError(f"유효하지 않은 포트 번호입니다: {port_raw}") from exc

    config: Dict[str, Any] = {
        "host": host,
        "port": port,
        "user": user,
        "password": password,
        "database": database,
        "charset": "utf8mb4",
        "use_unicode": True,
        "cursorclass": DictCursor,
        "autocommit": False,
        "connect_timeout": 10,
    }

    if ssl_enabled:
        ca_path = ssl_ca or (certifi.where() if certifi is not None else None)
        config["ssl"] = {"ca": ca_path} if ca_path else {"check_hostname": False}

    return config


def get_connection() -> pymysql.connections.Connection:
    """TiDB Cloud 연결 객체를 생성해 반환한다."""
    config = load_db_config()
    return pymysql.connect(**config)


@contextmanager
def db_transaction() -> Generator[Tuple[pymysql.connections.Connection, Any], None, None]:
    """트랜잭션 단위로 커넥션과 커서를 제공하고 자동 commit/rollback을 수행한다."""
    conn = get_connection()
    cursor = conn.cursor()
    try:
        yield conn, cursor
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


def test_connection() -> Tuple[bool, str]:
    """TiDB Cloud 연결 상태를 점검하고 (성공 여부, 메시지)를 반환한다."""
    try:
        with db_transaction() as (_, cursor):
            cursor.execute("SELECT VERSION() AS version")
            row = cursor.fetchone() or {}
            version = row.get("version", "TiDB")
            return True, f"TiDB 연결 성공 ({version})"
    except Exception as exc:
        return False, f"DB 연결 실패: {exc}"


def init_tables() -> None:
    """products 및 stock_logs 테이블이 없으면 생성한다."""
    with db_transaction() as (_, cursor):
        for stmt in _SCHEMA_STATEMENTS:
            cursor.execute(stmt)


def fetch_products(
    keyword: str = "",
    stock_filter: str = "전체",
    min_qty: Optional[int] = None,
    max_qty: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """
    products와 stock_logs를 LEFT JOIN하여 상품 목록과 변동 합계(change_qty)를 조회한다.

    change_type이 'IN'이면 +quantity, 'OUT'이면 -quantity로 합산한다.
    """
    conditions: List[str] = []
    params: List[Any] = []

    cleaned_keyword = keyword.strip()
    if cleaned_keyword:
        conditions.append("p.product_name LIKE %s")
        params.append(f"%{cleaned_keyword}%")

    if stock_filter == "이상 (>=)" and min_qty is not None:
        conditions.append("p.stock_qty >= %s")
        params.append(int(min_qty))
    elif stock_filter == "이하 (<=)" and max_qty is not None:
        conditions.append("p.stock_qty <= %s")
        params.append(int(max_qty))
    elif stock_filter == "범위 (최소~최대)" and min_qty is not None and max_qty is not None:
        if int(min_qty) > int(max_qty):
            raise ValueError("최소 재고 수량은 최대 재고 수량보다 클 수 없습니다.")
        conditions.append("p.stock_qty BETWEEN %s AND %s")
        params.extend([int(min_qty), int(max_qty)])
    elif stock_filter == "품절 (0)":
        conditions.append("p.stock_qty = 0")

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    query = f"""
        SELECT
            p.product_id,
            p.product_name,
            p.stock_qty,
            CAST(
                COALESCE(
                    SUM(
                        CASE
                            WHEN l.change_type = 'IN' THEN l.quantity
                            WHEN l.change_type = 'OUT' THEN -l.quantity
                            ELSE 0
                        END
                    ),
                    0
                ) AS SIGNED
            ) AS change_qty
        FROM products p
        LEFT JOIN stock_logs l ON p.product_id = l.product_id
        {where_clause}
        GROUP BY p.product_id, p.product_name, p.stock_qty
        ORDER BY p.product_id ASC
    """

    with db_transaction() as (_, cursor):
        cursor.execute(query, tuple(params))
        rows = cursor.fetchall() or []

    return [
        {
            "product_id": int(row["product_id"]),
            "product_name": str(row["product_name"]),
            "stock_qty": int(row["stock_qty"]),
            "change_qty": int(row.get("change_qty") or 0),
        }
        for row in rows
    ]


def fetch_stock_logs(product_id: int) -> List[Dict[str, Any]]:
    """특정 상품의 stock_logs 변동 내역을 조회한다."""
    with db_transaction() as (_, cursor):
        cursor.execute("SHOW COLUMNS FROM stock_logs")
        column_rows = cursor.fetchall() or []
        existing_cols = {
            row.get("Field") or next(iter(row.values()), None)
            for row in column_rows
            if row
        }

        preferred_cols = [
            col
            for col in (
                "log_id",
                "product_id",
                "change_type",
                "quantity",
                "expiration_date",
                "log_date",
                "memo",
                "created_at",
            )
            if col in existing_cols
        ]
        if not preferred_cols:
            preferred_cols = [
                "product_id",
                "change_type",
                "quantity",
                "expiration_date",
                "log_date",
                "memo",
            ]

        order_parts = []
        if "log_date" in existing_cols:
            order_parts.append("log_date DESC")
        if "log_id" in existing_cols:
            order_parts.append("log_id DESC")
        order_clause = f"ORDER BY {', '.join(order_parts)}" if order_parts else ""

        query = f"""
            SELECT {', '.join(preferred_cols)}
            FROM stock_logs
            WHERE product_id = %s
            {order_clause}
        """
        cursor.execute(query, (int(product_id),))
        return list(cursor.fetchall() or [])


def create_product(product_name: str, stock_qty: object) -> int:
    """새 상품을 등록하고 생성된 product_id를 반환한다."""
    cleaned_name, parsed_qty = validate_product_input(product_name, stock_qty)

    with db_transaction() as (_, cursor):
        cursor.execute(
            "INSERT INTO products (product_name, stock_qty) VALUES (%s, %s)",
            (cleaned_name, parsed_qty),
        )
        return int(cursor.lastrowid)


def create_stock_log(
    product_id: object,
    change_type: str,
    quantity: object,
    expiration_date: object,
    log_date: object,
    memo: Optional[str] = None,
    sync_product_stock: bool = True,
) -> None:
    """재고 변동 이력을 등록하고 필요 시 상품의 현재 재고(stock_qty)에도 반영한다."""
    (
        parsed_id,
        normalized_type,
        parsed_qty,
        parsed_expiration_date,
        parsed_log_date,
        cleaned_memo,
    ) = validate_stock_log_input(
        product_id=product_id,
        change_type=change_type,
        quantity=quantity,
        expiration_date=expiration_date,
        log_date=log_date,
        memo=memo,
    )

    with db_transaction() as (_, cursor):
        cursor.execute(
            "SELECT product_id, stock_qty FROM products WHERE product_id = %s FOR UPDATE",
            (parsed_id,),
        )
        product = cursor.fetchone()
        if not product:
            raise ValueError(f"상품 ID {parsed_id}를 찾을 수 없습니다.")

        if sync_product_stock:
            current_qty = int(product["stock_qty"])
            delta = parsed_qty if normalized_type == "IN" else -parsed_qty
            next_qty = current_qty + delta
            if next_qty < 0:
                raise ValueError(
                    f"출고 수량({parsed_qty})이 현재 재고({current_qty})보다 많아 출고할 수 없습니다."
                )
            cursor.execute(
                "UPDATE products SET stock_qty = %s WHERE product_id = %s",
                (next_qty, parsed_id),
            )

        cursor.execute(
            """
            INSERT INTO stock_logs (
                product_id, change_type, quantity, expiration_date, log_date, memo
            )
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                parsed_id,
                normalized_type,
                parsed_qty,
                parsed_expiration_date,
                parsed_log_date,
                cleaned_memo,
            ),
        )


def update_product(product_id: object, product_name: str, stock_qty: object) -> None:
    """기존 상품의 product_name과 stock_qty를 수정한다."""
    if product_id is None:
        raise ValueError("수정할 상품을 선택해 주세요.")
    parsed_id = int(product_id)  # type: ignore[arg-type]
    cleaned_name, parsed_qty = validate_product_input(product_name, stock_qty)

    with db_transaction() as (_, cursor):
        cursor.execute(
            "SELECT product_id FROM products WHERE product_id = %s",
            (parsed_id,),
        )
        if not cursor.fetchone():
            raise ValueError(f"상품 ID {parsed_id}를 찾을 수 없습니다.")

        cursor.execute(
            "UPDATE products SET product_name = %s, stock_qty = %s WHERE product_id = %s",
            (cleaned_name, parsed_qty, parsed_id),
        )


def count_stock_logs(product_id: int) -> int:
    """특정 상품에 연결된 stock_logs 건수를 반환한다."""
    with db_transaction() as (_, cursor):
        cursor.execute(
            "SELECT COUNT(*) AS cnt FROM stock_logs WHERE product_id = %s",
            (int(product_id),),
        )
        row = cursor.fetchone() or {}
        return int(row.get("cnt", 0))


def delete_product(product_id: int) -> Tuple[int, int]:
    """
    외래키로 연결된 stock_logs를 먼저 정리한 뒤 products에서 상품을 삭제한다.

    반환값: (삭제된 상품 수, 함께 삭제된 재고 변동 이력 수)
    """
    parsed_id = int(product_id)

    with db_transaction() as (_, cursor):
        cursor.execute(
            "SELECT product_id FROM products WHERE product_id = %s FOR UPDATE",
            (parsed_id,),
        )
        if not cursor.fetchone():
            raise ValueError(f"상품 ID {parsed_id}를 찾을 수 없습니다.")

        cursor.execute("DELETE FROM stock_logs WHERE product_id = %s", (parsed_id,))
        deleted_logs = int(cursor.rowcount)

        cursor.execute("DELETE FROM products WHERE product_id = %s", (parsed_id,))
        deleted_products = int(cursor.rowcount)

        return deleted_products, deleted_logs
