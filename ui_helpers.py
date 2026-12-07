import os
from datetime import datetime, timedelta

import streamlit as st

MAX_HISTORY_ITEMS = 5
_dialog_decorator = getattr(st, "dialog", getattr(st, "experimental_dialog", None))


def render_html(html_str: str):
    """Xóa khoảng trắng đầu dòng để Streamlit luôn hiển thị đúng HTML."""
    clean_html = "\n".join(line.lstrip() for line in html_str.splitlines() if line.strip())
    st.markdown(clean_html, unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def _load_css_parts(css_path: str, file_mtime: float) -> tuple[str, str]:
    with open(css_path, "r", encoding="utf-8") as f:
        raw = f.read()
    marker = "/* === MOBILE_OVERRIDE === */"
    if marker in raw:
        base_css, mobile_css = raw.split(marker, 1)
        return base_css, mobile_css
    return raw, ""


def inject_custom_css(is_mobile: bool = False):
    css_path = os.path.join(os.path.dirname(__file__), "styles.css")
    if not os.path.exists(css_path):
        return
    base_css, mobile_css = _load_css_parts(css_path, os.path.getmtime(css_path))
    full_css = f"{base_css}\n{mobile_css}" if is_mobile else base_css
    render_html(f"<style>\n{full_css}\n</style>")


def render_page_banner(title: str, desc: str, is_mobile: bool = False):
    desc_html = f'<div class="page-banner-desc">{desc}</div>' if (desc and not is_mobile) else ""
    render_html(f"""
    <div class="page-banner">
        <div class="page-banner-title">{title}</div>
        {desc_html}
    </div>
    """)


# ==============================================================================
# HỆ THỐNG POP-UP THÔNG BÁO
# ==============================================================================
def queue_popup(title: str, message: str, status_type: str = "success"):
    st.session_state["pending_popup"] = {
        "title": title,
        "message": message,
        "status_type": status_type,
    }


if _dialog_decorator is not None:
    @_dialog_decorator("Thông báo")
    def _show_notification_modal(title: str, message: str, status_type: str):
        icon_map = {
            "success": ("✅", "#15803D", "#DCFCE7", "#86EFAC"),
            "warning": ("⚠️", "#B45309", "#FEF3C7", "#FDE68A"),
            "error": ("❌", "#B91C1C", "#FEE2E2", "#FCA5A5"),
            "info": ("ℹ️", "#0369A1", "#E0F2FE", "#BAE6FD"),
        }
        ic, color_text, bg_box, border_box = icon_map.get(status_type, icon_map["success"])
        render_html(f"""
        <div style="background-color:{bg_box}; border:1.5px solid {border_box}; border-radius:10px; padding:16px; text-align:center; margin-bottom:14px;">
            <div style="font-size:2rem; line-height:1.1; margin-bottom:8px;">{ic}</div>
            <div style="color:{color_text}; font-size:1.02rem; font-weight:800; margin-bottom:6px;">{title}</div>
            <div style="color:#0A2540; font-size:0.86rem; font-weight:500; line-height:1.45;">{message}</div>
        </div>
        """)
        if st.button("OK", type="primary", use_container_width=True, key="popup_ok_btn"):
            st.rerun()


def render_pending_popup():
    if "pending_popup" in st.session_state and st.session_state["pending_popup"] is not None:
        data = st.session_state.pop("pending_popup")
        if _dialog_decorator is not None:
            _show_notification_modal(data["title"], data["message"], data["status_type"])
        else:
            st.info(f"**{data['title']}**: {data['message']}")


# ==============================================================================
# LỊCH SỬ PHIÊN TẠM TRONG RAM (MỨC 2 — TỐI ĐA 5 FILE GẦN NHẤT)
# ==============================================================================
def add_to_session_history(filename: str, data_bytes: bytes, mime: str, tool_label: str):
    """Lưu file vừa xử lý vào lịch sử phiên, tự động xóa file cũ nhất nếu quá 5 file."""
    if "session_history" not in st.session_state:
        st.session_state["session_history"] = []

    vn_time = (datetime.utcnow() + timedelta(hours=7)).strftime("%H:%M:%S")
    item = {
        "id": f"{datetime.utcnow().strftime('%H%M%S%f')}",
        "filename": filename,
        "tool": tool_label,
        "size_kb": round(len(data_bytes) / 1024, 1),
        "mime": mime,
        "bytes": data_bytes,
        "created_at": vn_time,
    }
    history = st.session_state["session_history"]
    history.insert(0, item)
    st.session_state["session_history"] = history[:MAX_HISTORY_ITEMS]


def get_session_pdf_items() -> list:
    """Trả về các file PDF đang có trong lịch sử phiên để tái sử dụng nối tiếp."""
    history = st.session_state.get("session_history", [])
    return [item for item in history if item["filename"].lower().endswith(".pdf")]


def render_session_history_sidebar():
    """Hiển thị danh sách file vừa xử lý ngay trên Sidebar."""
    history = st.session_state.get("session_history", [])
    render_html(f'<div class="sidebar-section-label">LỊCH SỬ PHIÊN ({len(history)}/{MAX_HISTORY_ITEMS})</div>')

    if not history:
        st.caption("Chưa có file nào được xử lý trong phiên này. File sẽ tự xóa khi đóng tab.")
        return

    for item in history:
        render_html(f"""
        <div class="history-item-card">
            <div class="history-item-name">📄 {item['filename']}</div>
            <div class="history-item-meta">{item['tool']} • {item['size_kb']} KB • {item['created_at']}</div>
        </div>
        """)
        st.download_button(
            label="📥 Tải lại",
            data=item["bytes"],
            file_name=item["filename"],
            mime=item["mime"],
            use_container_width=True,
            key=f"hist_dl_{item['id']}",
        )

    if st.button("🗑️ Xóa lịch sử phiên", use_container_width=True, key="btn_clear_session_hist"):
        st.session_state["session_history"] = []
        st.rerun()


# ==============================================================================
# HELPER DÙNG CHUNG CHO CÁC WORKSPACE (TẢI TỆP, LÀM MỚI & HIỂN THỊ KẾT QUẢ)
# ==============================================================================
def get_tool_nonce(tool_key: str) -> int:
    """Số phiên hiện tại của từng công cụ để reset sạch file_uploader khi bấm Làm mới."""
    return int(st.session_state.get(f"nonce_{tool_key}", 0))


def reset_tool_state(tool_key: str, extra_keys: list[str] | None = None):
    """Dọn tệp đang chọn và hộp kết quả để làm lượt mới (vẫn giữ nguyên Lịch sử phiên)."""
    st.session_state[f"nonce_{tool_key}"] = get_tool_nonce(tool_key) + 1
    st.session_state.pop(f"last_result_id_{tool_key}", None)
    st.session_state.pop(f"src_mode_{tool_key}", None)
    if extra_keys:
        for k in extra_keys:
            st.session_state.pop(k, None)


def pick_single_pdf(tool_key: str):
    """Chọn 1 tệp PDF từ máy tính hoặc tái sử dụng từ Lịch sử phiên (Mức 2)."""
    session_pdfs = get_session_pdf_items()
    source_mode = "upload"

    if session_pdfs:
        source_mode = st.radio(
            "Nguồn tệp PDF:",
            options=["upload", "history"],
            format_func=lambda x: "📤 Tải tệp từ máy" if x == "upload" else "🕒 Chọn từ Lịch sử phiên",
            horizontal=True,
            key=f"src_mode_{tool_key}",
        )

    if source_mode == "history" and session_pdfs:
        picked = st.selectbox(
            "Chọn tệp đã xử lý trong phiên này:",
            options=session_pdfs,
            format_func=lambda item: f"{item['filename']} ({item['size_kb']} KB • {item['created_at']})",
            key=f"hist_pick_{tool_key}",
        )
        return picked["filename"], picked["bytes"]

    nonce = get_tool_nonce(tool_key)
    uploaded = st.file_uploader(
        "Chọn tệp PDF cần xử lý",
        type=["pdf"],
        accept_multiple_files=False,
        key=f"up_{tool_key}_{nonce}",
    )
    if uploaded is None:
        return None, None
    return uploaded.name, uploaded.getvalue()


def save_and_track(tool_key: str, filename: str, data_bytes: bytes, mime: str, tool_label: str):
    add_to_session_history(filename, data_bytes, mime, tool_label)
    newest_id = st.session_state["session_history"][0]["id"]
    st.session_state[f"last_result_id_{tool_key}"] = newest_id


def render_last_result(tool_key: str, extra_note: str = "", extra_reset_keys: list[str] | None = None):
    """Hiển thị hộp tải xuống kèm nút Làm mới để tiếp tục xử lý tệp khác."""
    last_id = st.session_state.get(f"last_result_id_{tool_key}")
    if not last_id:
        return
    history = st.session_state.get("session_history", [])
    item = next((h for h in history if h["id"] == last_id), None)
    if not item:
        return

    with st.container(border=True):
        msg = f"Hoàn tất: **{item['filename']}** ({item['size_kb']} KB)"
        if extra_note:
            msg += f" — {extra_note}"
        st.success(msg)
        c_dl, c_reset = st.columns([2, 1])
        with c_dl:
            st.download_button(
                label=f"📥 Tải xuống {item['filename']}",
                data=item["bytes"],
                file_name=item["filename"],
                mime=item["mime"],
                type="primary",
                use_container_width=True,
                key=f"dl_res_{tool_key}_{item['id']}",
            )
        with c_reset:
            if st.button(
                "🔄 Làm mới",
                use_container_width=True,
                help="Dọn tệp hiện tại để xử lý tệp khác (file cũ vẫn lưu trong Lịch sử phiên)",
                key=f"btn_reset_{tool_key}_{item['id']}",
            ):
                reset_tool_state(tool_key, extra_reset_keys)
                st.rerun()


def responsive_columns(n: int, is_mobile: bool = False):
    """Xếp dọc n khối trên Mobile và chia n cột ngang trên Desktop."""
    if is_mobile:
        return [st.container() for _ in range(n)]
    return st.columns(n)