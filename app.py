"""TiDB Cloud 기반 화장품 재고 관리 Streamlit 웹 애플리케이션."""

from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st

import db

st.set_page_config(
    page_title="화장품 재고 관리 시스템",
    page_icon="💄",
    layout="wide",
)


def _set_flash(level: str, message: str) -> None:
    """다음 rerun 이후에도 유지되는 알림 메시지를 저장한다."""
    st.session_state["flash"] = {"level": level, "message": message}


def _render_flash() -> None:
    """저장된 flash 메시지를 한 번 출력하고 초기화한다."""
    flash = st.session_state.pop("flash", None)
    if not flash:
        return
    level = flash.get("level", "info")
    message = flash.get("message", "")
    if level == "success":
        st.success(message)
    elif level == "warning":
        st.warning(message)
    elif level == "error":
        st.error(message)
    else:
        st.info(message)


def _format_product_option(product: Dict[str, Any]) -> str:
    """셀렉트박스 표시용 상품 라벨을 반환한다."""
    return f"[{product['product_id']}] {product['product_name']} (현재 재고: {product['stock_qty']})"


def _render_sidebar() -> None:
    """사이드바에 DB 연결 테스트 및 테이블 초기화 도구를 렌더링한다."""
    with st.sidebar:
        st.header("⚙️ TiDB Cloud 설정")
        st.caption(
            "접속 정보(`host`, `port`, `user`, `password`, `database`)는 "
            "환경변수(`.env`) 또는 `.streamlit/secrets.toml`에서 불러옵니다."
        )

        if st.button("🔌 DB 연결 테스트", use_container_width=True):
            ok, msg = db.test_connection()
            if ok:
                st.success(msg)
            else:
                st.error(msg)

        if st.button("🛠️ 테이블 초기화 (CREATE TABLE)", use_container_width=True):
            try:
                db.init_tables()
                _set_flash("success", "products 및 stock_logs 테이블 확인/생성이 완료되었습니다.")
                st.rerun()
            except Exception as exc:
                st.error(f"테이블 초기화 중 오류가 발생했습니다: {exc}")

        st.divider()
        st.markdown(
            "**환경변수 키 예시**\n"
            "- `TIDB_HOST`, `TIDB_PORT`\n"
            "- `TIDB_USER`, `TIDB_PASSWORD`\n"
            "- `TIDB_DATABASE`"
        )


def _render_kpis(all_products: List[Dict[str, Any]]) -> None:
    """상단 핵심 재고 지표를 표시한다."""
    total_products = len(all_products)
    total_stock = sum(p["stock_qty"] for p in all_products)
    total_change = sum(p["change_qty"] for p in all_products)
    out_of_stock = sum(1 for p in all_products if p["stock_qty"] == 0)

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("등록 상품 수", f"{total_products:,}종")
    col2.metric("총 현재 재고", f"{total_stock:,}개")
    col3.metric("누적 변동 합계 (change_qty)", f"{total_change:+,}개")
    col4.metric("품절 상품 (재고 0)", f"{out_of_stock:,}종")


def _render_list_and_logs_tab(all_products: List[Dict[str, Any]]) -> None:
    """1. 목록 조회/검색 및 특정 상품 변동 내역 조회 탭을 렌더링한다."""
    st.subheader("📋 상품 재고 목록 조회 및 검색")

    filter_col1, filter_col2, filter_col3, filter_col4 = st.columns([3, 2, 2, 1])
    with filter_col1:
        keyword = st.text_input(
            "상품명 검색 (product_name)",
            placeholder="예: 세럼, 토너, 립스틱...",
            key="search_keyword",
        )
    with filter_col2:
        stock_filter = st.selectbox(
            "재고 수량 조건 (stock_qty)",
            options=["전체", "이상 (>=)", "이하 (<=)", "범위 (최소~최대)", "품절 (0)"],
            key="stock_filter_mode",
        )

    min_qty: Optional[int] = None
    max_qty: Optional[int] = None
    with filter_col3:
        if stock_filter == "이상 (>=)":
            min_qty = int(st.number_input("최소 재고 수량", min_value=0, value=10, step=1))
        elif stock_filter == "이하 (<=)":
            max_qty = int(st.number_input("최대 재고 수량", min_value=0, value=10, step=1))
        elif stock_filter == "범위 (최소~최대)":
            sub_col1, sub_col2 = st.columns(2)
            with sub_col1:
                min_qty = int(st.number_input("최소", min_value=0, value=0, step=1))
            with sub_col2:
                max_qty = int(st.number_input("최대", min_value=0, value=100, step=1))
        else:
            st.caption("필터 조건 적용 중")

    with filter_col4:
        st.write("")
        st.write("")
        if st.button("🔄 새로고침", use_container_width=True):
            st.rerun()

    try:
        filtered_products = db.fetch_products(
            keyword=keyword,
            stock_filter=stock_filter,
            min_qty=min_qty,
            max_qty=max_qty,
        )
    except ValueError as exc:
        st.warning(str(exc))
        filtered_products = []
    except Exception as exc:
        st.error(f"상품 목록을 조회하는 중 오류가 발생했습니다: {exc}")
        filtered_products = []

    if filtered_products:
        df_products = pd.DataFrame(filtered_products).rename(
            columns={
                "product_id": "상품 ID (product_id)",
                "product_name": "상품명 (product_name)",
                "stock_qty": "현재 재고 (stock_qty)",
                "change_qty": "누적 변동량 (change_qty)",
            }
        )
        st.dataframe(df_products, use_container_width=True, hide_index=True)
        st.caption(f"조회 결과: 총 {len(filtered_products)}개 상품")
    else:
        st.info("조건에 해당하는 상품이 없습니다.")

    st.divider()
    st.subheader("🔎 특정 상품 재고 변동 내역 (stock_logs) 조회")

    if not all_products:
        st.info("먼저 상품을 등록하면 해당 상품의 변동 내역을 조회할 수 있습니다.")
        return

    product_map = {p["product_id"]: p for p in all_products}
    selected_id = st.selectbox(
        "변동 내역을 조회할 상품 선택",
        options=list(product_map.keys()),
        format_func=lambda pid: _format_product_option(product_map[pid]),
        key="log_viewer_product_id",
    )

    try:
        logs = db.fetch_stock_logs(selected_id)
    except Exception as exc:
        st.error(f"재고 변동 내역을 조회하는 중 오류가 발생했습니다: {exc}")
        return

    total_in = sum(int(row["quantity"]) for row in logs if row.get("change_type") == "IN")
    total_out = sum(int(row["quantity"]) for row in logs if row.get("change_type") == "OUT")
    net_change = total_in - total_out

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("현재 재고 (stock_qty)", f"{product_map[selected_id]['stock_qty']:,}")
    m2.metric("총 입고 (IN)", f"+{total_in:,}")
    m3.metric("총 출고 (OUT)", f"-{total_out:,}")
    m4.metric("합산 변동량 (change_qty)", f"{net_change:+,}")

    if logs:
        df_logs = pd.DataFrame(logs).rename(
            columns={
                "log_id": "이력 ID (log_id)",
                "product_id": "상품 ID (product_id)",
                "change_type": "변동 유형 (change_type)",
                "quantity": "수량 (quantity)",
                "expiration_date": "유통기한 (expiration_date)",
                "log_date": "기록일 (log_date)",
                "memo": "메모 (memo)",
                "created_at": "등록 일시 (created_at)",
            }
        )
        st.dataframe(df_logs, use_container_width=True, hide_index=True)
    else:
        st.info("선택한 상품의 재고 변동 이력이 아직 없습니다.")


def _render_create_tab(all_products: List[Dict[str, Any]]) -> None:
    """2. 새 상품 및 재고 변동 이력 등록 탭을 렌더링한다."""
    col_left, col_right = st.columns(2)

    with col_left:
        st.subheader("🆕 새 상품 등록 (products)")
        with st.form("create_product_form", clear_on_submit=False):
            new_name = st.text_input(
                "상품명 (product_name) *",
                placeholder="예: 히알루론산 수분 크림 50ml",
            )
            new_stock = st.number_input(
                "초기 재고 수량 (stock_qty) *",
                value=0,
                step=1,
                help="0 이상의 정수를 입력하세요.",
            )
            submitted_product = st.form_submit_button("상품 등록", type="primary", use_container_width=True)

        if submitted_product:
            try:
                created_id = db.create_product(new_name, new_stock)
                _set_flash(
                    "success",
                    f"새 상품이 등록되었습니다. (product_id={created_id}, 상품명='{new_name.strip()}', 재고={int(new_stock)})",
                )
                st.rerun()
            except ValueError as exc:
                st.warning(f"입력값 확인: {exc}")
            except Exception as exc:
                st.error(f"상품 등록 중 DB 오류가 발생했습니다: {exc}")

    with col_right:
        st.subheader("📦 재고 변동 이력 등록 (stock_logs)")
        if not all_products:
            st.info("재고 변동 이력을 등록하려면 먼저 상품을 1개 이상 등록해 주세요.")
            return

        product_map = {p["product_id"]: p for p in all_products}
        with st.form("create_stock_log_form", clear_on_submit=False):
            target_id = st.selectbox(
                "대상 상품 (product_id) *",
                options=list(product_map.keys()),
                format_func=lambda pid: _format_product_option(product_map[pid]),
            )
            change_type = st.radio(
                "변동 유형 (change_type) *",
                options=["IN", "OUT"],
                format_func=lambda t: "IN (입고 +)" if t == "IN" else "OUT (출고 -)",
                horizontal=True,
            )
            quantity = st.number_input(
                "변동 수량 (quantity) *",
                value=1,
                step=1,
                help="1 이상의 양수만 입력할 수 있습니다.",
            )
            date_col1, date_col2 = st.columns(2)
            with date_col1:
                expiration_date = st.date_input(
                    "유통기한 (expiration_date) *",
                    value=date.today() + timedelta(days=365),
                    help="필수 입력(DATE, NOT NULL)",
                )
            with date_col2:
                log_date = st.date_input(
                    "기록일 (log_date) *",
                    value=date.today(),
                    help="필수 입력(DATE, NOT NULL)",
                )
            memo = st.text_input(
                "메모 (memo, 선택)",
                placeholder="예: 정기 입고, 매장 출고 등 (최대 255자)",
                max_chars=255,
            )
            sync_stock = st.checkbox(
                "상품 현재 재고(stock_qty)에도 즉시 반영",
                value=True,
                help="체크 시 IN이면 stock_qty 증가, OUT이면 stock_qty 감소가 함께 트랜잭션으로 처리됩니다.",
            )
            submitted_log = st.form_submit_button("변동 이력 등록", type="primary", use_container_width=True)

        if submitted_log:
            try:
                db.create_stock_log(
                    product_id=target_id,
                    change_type=change_type,
                    quantity=quantity,
                    expiration_date=expiration_date,
                    log_date=log_date,
                    memo=memo,
                    sync_product_stock=sync_stock,
                )
                target_name = product_map[target_id]["product_name"]
                _set_flash(
                    "success",
                    (
                        f"재고 변동 이력이 등록되었습니다. "
                        f"(상품='{target_name}', 유형={change_type}, 수량={int(quantity)}, "
                        f"유통기한={expiration_date}, 기록일={log_date})"
                    ),
                )
                st.rerun()
            except ValueError as exc:
                st.warning(f"입력값 확인: {exc}")
            except Exception as exc:
                st.error(f"재고 변동 이력 등록 중 DB 오류가 발생했습니다: {exc}")


def _render_edit_delete_tab(all_products: List[Dict[str, Any]]) -> None:
    """3. 기존 상품 수정 및 4. 확인 절차를 포함한 삭제 탭을 렌더링한다."""
    if not all_products:
        st.info("수정하거나 삭제할 상품이 없습니다. 먼저 상품을 등록해 주세요.")
        return

    product_map = {p["product_id"]: p for p in all_products}
    selected_id = st.selectbox(
        "관리할 상품 선택",
        options=list(product_map.keys()),
        format_func=lambda pid: _format_product_option(product_map[pid]),
        key="manage_product_id",
    )
    selected_product = product_map[selected_id]

    if st.session_state.get("pending_delete_id") not in (None, selected_id):
        st.session_state.pop("pending_delete_id", None)

    col_edit, col_delete = st.columns(2)

    with col_edit:
        st.subheader("✏️ 기존 상품 수정")
        with st.form(f"edit_product_form_{selected_id}"):
            edited_name = st.text_input(
                "상품명 (product_name) *",
                value=selected_product["product_name"],
            )
            edited_stock = st.number_input(
                "재고 수량 (stock_qty) *",
                value=int(selected_product["stock_qty"]),
                step=1,
                help="0 이상의 정수를 입력하세요.",
            )
            submitted_edit = st.form_submit_button("수정 내용 저장", type="primary", use_container_width=True)

        if submitted_edit:
            try:
                db.update_product(selected_id, edited_name, edited_stock)
                _set_flash(
                    "success",
                    f"상품 정보가 수정되었습니다. (product_id={selected_id}, 상품명='{edited_name.strip()}', 재고={int(edited_stock)})",
                )
                st.rerun()
            except ValueError as exc:
                st.warning(f"입력값 확인: {exc}")
            except Exception as exc:
                st.error(f"상품 수정 중 DB 오류가 발생했습니다: {exc}")

    with col_delete:
        st.subheader("🗑️ 기존 상품 삭제")
        try:
            linked_logs_count = db.count_stock_logs(selected_id)
        except Exception as exc:
            st.error(f"연결된 재고 이력 건수를 조회하지 못했습니다: {exc}")
            linked_logs_count = 0

        st.write(f"- **선택 상품**: `[{selected_id}] {selected_product['product_name']}`")
        st.write(f"- **현재 재고**: `{selected_product['stock_qty']:,}개`")
        st.write(f"- **연결된 stock_logs 이력**: `{linked_logs_count:,}건`")

        if st.button("상품 삭제", type="secondary", use_container_width=True, key="request_delete_btn"):
            st.session_state["pending_delete_id"] = selected_id

        if st.session_state.get("pending_delete_id") == selected_id:
            st.warning(
                f"⚠️ **정말 삭제하시겠습니까?**\n\n"
                f"상품 `[{selected_id}] {selected_product['product_name']}` 삭제 시 "
                f"외래키로 연결된 `stock_logs` 이력 **{linked_logs_count}건**도 함께 삭제되며 복구할 수 없습니다."
            )
            confirm_col, cancel_col = st.columns(2)
            with confirm_col:
                if st.button("예, 삭제합니다", type="primary", use_container_width=True, key="confirm_delete_btn"):
                    try:
                        _, deleted_logs = db.delete_product(selected_id)
                        st.session_state.pop("pending_delete_id", None)
                        _set_flash(
                            "success",
                            f"상품 '[{selected_id}] {selected_product['product_name']}' 및 연결된 재고 이력 {deleted_logs}건이 삭제되었습니다.",
                        )
                        st.rerun()
                    except Exception as exc:
                        st.session_state.pop("pending_delete_id", None)
                        st.error(f"상품 삭제 중 DB 오류가 발생했습니다: {exc}")
            with cancel_col:
                if st.button("취소", use_container_width=True, key="cancel_delete_btn"):
                    st.session_state.pop("pending_delete_id", None)
                    st.info("삭제가 취소되었습니다.")


def main() -> None:
    """애플리케이션 진입점."""
    st.title("💄 화장품 재고 관리 시스템")
    st.caption("TiDB Cloud (MySQL 호환) 연동 · 상품 재고 및 입출고 변동 이력 관리")

    _render_sidebar()
    _render_flash()

    try:
        all_products = db.fetch_products()
    except ValueError as exc:
        st.error(str(exc))
        st.info(
            "`.env` 파일 또는 `.streamlit/secrets.toml`에 TiDB Cloud 접속 정보를 설정한 뒤 "
            "페이지를 새로고침해 주세요."
        )
        return
    except Exception as exc:
        st.error(f"데이터베이스 연결 또는 조회에 실패했습니다: {exc}")
        st.info(
            "처음 실행하는 경우 사이드바의 **🛠️ 테이블 초기화 (CREATE TABLE)** 버튼을 누르거나 "
            "`schema.sql`을 TiDB Cloud에서 먼저 실행해 주세요."
        )
        return

    _render_kpis(all_products)

    tab_list, tab_create, tab_manage = st.tabs(
        ["📋 목록 조회 / 변동 내역", "➕ 새 데이터 등록", "✏️ 수정 / 🗑️ 삭제"]
    )
    with tab_list:
        _render_list_and_logs_tab(all_products)
    with tab_create:
        _render_create_tab(all_products)
    with tab_manage:
        _render_edit_delete_tab(all_products)


if __name__ == "__main__":
    main()
