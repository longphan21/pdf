import os
import re

import streamlit as st

# ==============================================================================
# TỰ ĐỘNG NHẬN DIỆN THIẾT BỊ (DESKTOP / MOBILE)
# ==============================================================================
MOBILE_UA_PATTERN = re.compile(
    r"android|iphone|ipod|ipad|mobile|blackberry|iemobile|opera mini|windows phone",
    re.IGNORECASE,
)


def _detect_mobile_from_request() -> bool:
    try:
        v_param = str(st.query_params.get("view", "")).strip().lower()
        if v_param == "mobile":
            return True
        if v_param == "desktop":
            return False
    except Exception:
        pass

    try:
        headers = st.context.headers
        ua = (headers.get("User-Agent") or headers.get("user-agent") or "") if headers else ""
        return bool(MOBILE_UA_PATTERN.search(str(ua)))
    except Exception:
        return False


_INITIAL_IS_MOBILE = _detect_mobile_from_request()
_ICON_PATH = os.path.join(os.path.dirname(__file__), "icon.png")

st.set_page_config(
    page_title="PDF Studio",
    page_icon=_ICON_PATH if os.path.exists(_ICON_PATH) else "📄",
    layout="wide",
    initial_sidebar_state="collapsed" if _INITIAL_IS_MOBILE else "expanded",
)

from ui_helpers import (
    inject_custom_css,
    render_html,
    render_page_banner,
    render_pending_popup,
    render_session_history_sidebar,
)

from views.organize_views import (
    render_merge_view,
    render_organize_view,
    render_rotate_view,
    render_split_view,
)

from views.convert_views import (
    render_compress_view,
    render_img_to_pdf_view,
    render_pdf_to_img_view,
    render_pdf_to_word_view,
)

from views.edit_sec_views import (
    render_page_numbers_view,
    render_protect_view,
    render_unlock_view,
    render_watermark_view,
)
# ==============================================================================
# DANH MỤC 12 CÔNG CỤ (CHUẨN LƯỚI 4x3 TRÊN DESKTOP)
# ==============================================================================
CATEGORIES = ["Tất cả", "Sắp xếp PDF", "Tối ưu hóa", "Chuyển đổi", "Chỉnh sửa", "Bảo mật"]

TOOLS = [
    {
        "id": "merge",
        "title": "Nối PDF",
        "category": "Sắp xếp PDF",
        "icon": "🔗",
        "bg": "#FFEDE9",
        "desc": "Kết hợp nhiều tệp PDF thành một tài liệu duy nhất theo thứ tự bạn muốn.",
    },
    {
        "id": "split",
        "title": "Tách PDF",
        "category": "Sắp xếp PDF",
        "icon": "✂️",
        "bg": "#FFEDE9",
        "desc": "Tách theo khoảng trang tùy chọn hoặc tách từng trang thành tệp độc lập.",
    },
    {
        "id": "organize",
        "title": "Sắp xếp & Xóa trang",
        "category": "Sắp xếp PDF",
        "icon": "📑",
        "bg": "#FFEDE9",
        "desc": "Xem trước từng trang, sắp xếp lại thứ tự hoặc loại bỏ các trang thừa.",
    },
    {
        "id": "rotate",
        "title": "Xoay PDF",
        "category": "Sắp xếp PDF",
        "icon": "🔄",
        "bg": "#F3E8FF",
        "desc": "Xoay toàn bộ tệp hoặc xoay riêng từng trang theo góc 90°, 180°, 270°.",
    },
    {
        "id": "compress",
        "title": "Nén PDF",
        "category": "Tối ưu hóa",
        "icon": "🗜️",
        "bg": "#ECFDF5",
        "desc": "Giảm dung lượng tệp PDF nhanh chóng với các mức nén tùy chọn.",
    },
    {
        "id": "img_to_pdf",
        "title": "Ảnh sang PDF",
        "category": "Chuyển đổi",
        "icon": "🖼️",
        "bg": "#FEF9C3",
        "desc": "Ghép nhiều ảnh JPG/PNG thành tệp PDF, tùy chỉnh khổ giấy A4 và lề.",
    },
    {
        "id": "pdf_to_img",
        "title": "PDF sang Ảnh",
        "category": "Chuyển đổi",
        "icon": "📸",
        "bg": "#FEF9C3",
        "desc": "Chuyển từng trang PDF thành ảnh JPG/PNG sắc nét, đóng gói tệp ZIP.",
    },
    {
        "id": "pdf_to_word",
        "title": "PDF sang Word",
        "category": "Chuyển đổi",
        "icon": "📘",
        "bg": "#DBEAFE",
        "desc": "Chuyển đổi tệp PDF sang định dạng Word (.docx) dễ dàng chỉnh sửa.",
    },
    {
        "id": "page_numbers",
        "title": "Đánh số trang",
        "category": "Chỉnh sửa",
        "icon": "🔢",
        "bg": "#F3E8FF",
        "desc": "Chèn số trang vào PDF, tùy chỉnh vị trí, cỡ chữ và trang bắt đầu.",
    },
    {
        "id": "watermark",
        "title": "Đóng dấu bản quyền",
        "category": "Chỉnh sửa",
        "icon": "🏷️",
        "bg": "#F3E8FF",
        "desc": "Đóng dấu chữ mờ hoặc logo ảnh lên các trang PDF với góc xoay tùy ý.",
    },
    {
        "id": "protect",
        "title": "Bảo vệ PDF",
        "category": "Bảo mật",
        "icon": "🔒",
        "bg": "#E0F2FE",
        "desc": "Mã hóa và đặt mật khẩu cho tệp PDF để ngăn truy cập trái phép.",
    },
    {
        "id": "unlock",
        "title": "Mở khóa PDF",
        "category": "Bảo mật",
        "icon": "🔓",
        "bg": "#E0F2FE",
        "desc": "Gỡ bỏ mật khẩu bảo vệ khỏi tệp PDF (khi bạn có mật khẩu gốc).",
    },
]

TOOL_MAP = {t["id"]: t for t in TOOLS}

# ==============================================================================
# KHỞI TẠO TRẠNG THÁI & GIAO DIỆN
# ==============================================================================
if "ui_mode_override" not in st.session_state:
    st.session_state["ui_mode_override"] = "auto"
if "active_tool" not in st.session_state:
    st.session_state["active_tool"] = "home"
if "active_category" not in st.session_state:
    st.session_state["active_category"] = "Tất cả"

if st.session_state["ui_mode_override"] == "mobile":
    IS_MOBILE = True
elif st.session_state["ui_mode_override"] == "desktop":
    IS_MOBILE = False
else:
    IS_MOBILE = _detect_mobile_from_request()

inject_custom_css(is_mobile=IS_MOBILE)
render_pending_popup()


def _go_to(tool_id: str):
    st.session_state["active_tool"] = tool_id


# ==============================================================================
# SIDEBAR ĐIỀU HƯỚNG NHANH + LỊCH SỬ PHIÊN + CHUYỂN CHẾ ĐỘ
# ==============================================================================
with st.sidebar:
    render_html("""
    <div class="sidebar-brand">
        <div class="sidebar-brand-title">📄 PDF Studio</div>
        <div class="sidebar-brand-sub">All-in-One PDF Toolkit</div>
    </div>
    """)

    st.button(
        "🏠  Trang chủ (Tất cả công cụ)",
        key="nav_home",
        type="primary" if st.session_state["active_tool"] == "home" else "secondary",
        use_container_width=True,
        on_click=_go_to,
        args=("home",),
    )

    render_html('<div class="sidebar-section-label">CÔNG CỤ NHANH</div>')
    for t in TOOLS:
        is_active = st.session_state["active_tool"] == t["id"]
        st.button(
            f"{t['icon']}  {t['title']}",
            key=f"nav_{t['id']}",
            type="primary" if is_active else "secondary",
            use_container_width=True,
            on_click=_go_to,
            args=(t["id"],),
        )

    st.divider()
    render_session_history_sidebar()

    st.divider()
    render_html('<div class="sidebar-section-label">GIAO DIỆN HIỂN THỊ</div>')
    mode_choice_map = {
        "auto": f"🔄 Tự động ({'Mobile' if _detect_mobile_from_request() else 'Desktop'})",
        "desktop": "💻 Máy tính",
        "mobile": "📱 Điện thoại",
    }
    mode_keys = ["auto", "desktop", "mobile"]
    cur_idx = mode_keys.index(st.session_state["ui_mode_override"])
    picked_mode = st.selectbox(
        "Chế độ hiển thị:",
        options=mode_keys,
        index=cur_idx,
        format_func=lambda k: mode_choice_map[k],
        key="_w_ui_mode_sel",
        label_visibility="collapsed",
    )
    if picked_mode != st.session_state["ui_mode_override"]:
        st.session_state["ui_mode_override"] = picked_mode
        st.rerun()

# Thanh chuyển nhanh trên Mobile
if IS_MOBILE:
    render_html("""
    <div class="mobile-topbar">
        <div class="mobile-topbar-title">📄 PDF Studio</div>
        <span class="mobile-topbar-badge">📱 Mobile</span>
    </div>
    """)
    mob_keys = ["home"] + [t["id"] for t in TOOLS]
    mob_labels = {"home": "🏠 Trang chủ (Tất cả công cụ)"}
    mob_labels.update({t["id"]: f"{t['icon']} {t['title']}" for t in TOOLS})
    cur_mob_idx = mob_keys.index(st.session_state["active_tool"]) if st.session_state["active_tool"] in mob_keys else 0
    picked_tool = st.selectbox(
        "Chọn công cụ:",
        options=mob_keys,
        index=cur_mob_idx,
        format_func=lambda k: mob_labels[k],
        key="_w_mob_nav",
        label_visibility="collapsed",
    )
    if picked_tool != st.session_state["active_tool"]:
        st.session_state["active_tool"] = picked_tool
        st.rerun()


# ==============================================================================
# TRANG CHỦ LƯỚI THẺ (PHƯƠNG ÁN A)
# ==============================================================================
def render_home_page():
    render_html("""
    <div class="hero-box">
        <div class="hero-title">Tất cả công cụ xử lý PDF ở cùng một nơi</div>
        <div class="hero-sub">
            Nối, tách, nén, xoay, chuyển đổi sang Word/Ảnh và bảo mật tệp PDF ngay trên trình duyệt.
            Dữ liệu xử lý trực tiếp trên RAM, tự động xóa khi đóng tab.
        </div>
    </div>
    """)

    # Thanh lọc danh mục
    if IS_MOBILE:
        picked_cat = st.selectbox(
            "Lọc theo nhóm:",
            options=CATEGORIES,
            index=CATEGORIES.index(st.session_state["active_category"]),
            key="_w_cat_mob",
            label_visibility="collapsed",
        )
        if picked_cat != st.session_state["active_category"]:
            st.session_state["active_category"] = picked_cat
            st.rerun()
    else:
        cat_cols = st.columns(len(CATEGORIES))
        for idx, cat in enumerate(CATEGORIES):
            is_sel = st.session_state["active_category"] == cat
            with cat_cols[idx]:
                if st.button(
                    cat,
                    key=f"cat_btn_{idx}",
                    type="primary" if is_sel else "secondary",
                    use_container_width=True,
                ):
                    st.session_state["active_category"] = cat
                    st.rerun()

    st.write("")

    # Lưới thẻ công cụ (4 cột trên Desktop, 1 cột trên Mobile)
    filtered_tools = (
        TOOLS
        if st.session_state["active_category"] == "Tất cả"
        else [t for t in TOOLS if t["category"] == st.session_state["active_category"]]
    )

    n_cols = 1 if IS_MOBILE else 4
    for row_start in range(0, len(filtered_tools), n_cols):
        cols = st.columns(n_cols)
        for col_idx, tool in enumerate(filtered_tools[row_start : row_start + n_cols]):
            with cols[col_idx]:
                with st.container(border=True):
                    render_html(f"""
                    <div class="tool-card-body">
                        <div class="tool-icon-badge" style="background-color:{tool['bg']};">{tool['icon']}</div>
                        <div class="tool-card-title">{tool['title']}</div>
                        <div class="tool-card-desc">{tool['desc']}</div>
                    </div>
                    """)
                    st.button(
                        "Mở công cụ →",
                        key=f"open_card_{tool['id']}",
                        use_container_width=True,
                        on_click=_go_to,
                        args=(tool["id"],),
                    )


# ==============================================================================
# ĐIỀU HƯỚNG WORKSPACE
# ==============================================================================
active = st.session_state["active_tool"]

if active == "home":
    render_home_page()
else:
    tool_info = TOOL_MAP[active]
    if not IS_MOBILE:
        if st.button("← Quay lại tất cả công cụ", key="btn_back_home"):
            _go_to("home")
            st.rerun()

    render_page_banner(
        f"{tool_info['icon']} {tool_info['title']}",
        tool_info["desc"],
        is_mobile=IS_MOBILE,
    )
    TOOL_HANDLERS = {
        "merge": render_merge_view,
        "split": render_split_view,
        "organize": render_organize_view,
        "rotate": render_rotate_view,
    }

    if active in TOOL_HANDLERS:
        TOOL_HANDLERS[active](is_mobile=IS_MOBILE)
    else:
        st.info("Module xử lý cho công cụ này sẽ được nạp ở Bước 3–4.")

TOOL_HANDLERS = {
        "merge": render_merge_view,
        "split": render_split_view,
        "organize": render_organize_view,
        "rotate": render_rotate_view,
        "compress": render_compress_view,
        "img_to_pdf": render_img_to_pdf_view,
        "pdf_to_img": render_pdf_to_img_view,
        "pdf_to_word": render_pdf_to_word_view,
        "page_numbers": render_page_numbers_view,
        "watermark": render_watermark_view,
        "protect": render_protect_view,
        "unlock": render_unlock_view,
    }

TOOL_HANDLERS[active](is_mobile=IS_MOBILE)