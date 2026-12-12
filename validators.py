"""입력값 유효성 검증 모듈."""

from datetime import date, datetime
from typing import Optional, Tuple


def _parse_int(value: object, field_label: str) -> int:
    """값을 정수로 변환하고, 변환할 수 없으면 ValueError를 발생시킨다."""
    if value is None or isinstance(value, bool):
        raise ValueError(f"{field_label}은(는) 필수 입력값입니다.")
    if isinstance(value, float) and not value.is_integer():
        raise ValueError(f"{field_label}은(는) 정수여야 합니다.")
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_label}은(는) 유효한 정수여야 합니다.") from exc


def _parse_date(value: object, field_label: str) -> date:
    """날짜 입력값(date, datetime, YYYY-MM-DD 문자열)을 date 객체로 검증 및 변환한다."""
    if value is None or (isinstance(value, str) and not value.strip()):
        raise ValueError(f"{field_label}은(는) 필수 입력값입니다.")
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip())
        except ValueError as exc:
            raise ValueError(
                f"{field_label}은(는) YYYY-MM-DD 형식의 유효한 날짜여야 합니다."
            ) from exc
    raise ValueError(f"{field_label}은(는) 유효한 날짜여야 합니다.")


def _normalize_memo(memo: Optional[str]) -> Optional[str]:
    """선택 입력 메모를 정제하고 255자 제한을 검증한다."""
    if memo is None:
        return None
    cleaned = str(memo).strip()
    if not cleaned:
        return None
    if len(cleaned) > 255:
        raise ValueError("메모(memo)는 255자 이하로 입력해 주세요.")
    return cleaned


def validate_product_input(
    product_name: Optional[str],
    stock_qty: Optional[object],
) -> Tuple[str, int]:
    """상품 등록/수정 입력값을 검증하고 정제된 (product_name, stock_qty)를 반환한다."""
    if product_name is None or not str(product_name).strip():
        raise ValueError("상품명(product_name)은 필수 입력값입니다.")

    cleaned_name = str(product_name).strip()
    if len(cleaned_name) > 255:
        raise ValueError("상품명(product_name)은 255자 이하로 입력해 주세요.")

    parsed_qty = _parse_int(stock_qty, "재고 수량(stock_qty)")
    if parsed_qty < 0:
        raise ValueError("재고 수량(stock_qty)은 0 이상이어야 합니다. 음수는 입력할 수 없습니다.")

    return cleaned_name, parsed_qty


def validate_stock_log_input(
    product_id: Optional[object],
    change_type: Optional[str],
    quantity: Optional[object],
    expiration_date: Optional[object],
    log_date: Optional[object],
    memo: Optional[str] = None,
) -> Tuple[int, str, int, date, date, Optional[str]]:
    """재고 변동 이력 입력값을 검증하고 정제된 튜플을 반환한다."""
    parsed_product_id = _parse_int(product_id, "상품(product_id)")
    if parsed_product_id <= 0:
        raise ValueError("유효한 상품(product_id)을 선택해 주세요.")

    normalized_type = (change_type or "").strip().upper()
    if normalized_type not in ("IN", "OUT"):
        raise ValueError("변동 유형(change_type)은 'IN' 또는 'OUT'만 가능합니다.")

    parsed_qty = _parse_int(quantity, "변동 수량(quantity)")
    if parsed_qty <= 0:
        raise ValueError("변동 수량(quantity)은 1 이상의 양수여야 합니다. (0 또는 음수 불가)")

    parsed_expiration_date = _parse_date(expiration_date, "유통기한(expiration_date)")
    parsed_log_date = _parse_date(log_date, "기록일(log_date)")
    cleaned_memo = _normalize_memo(memo)

    return (
        parsed_product_id,
        normalized_type,
        parsed_qty,
        parsed_expiration_date,
        parsed_log_date,
        cleaned_memo,
    )
