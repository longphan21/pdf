import os

import streamlit as st

from pdf_engine import (
    add_image_watermark,
    add_page_numbers,
    add_text_watermark,
    get_pdf_page_count,
    is_pdf_encrypted,
    parse_page_ranges,
    protect_pdf,
    unlock_pdf,
)
from ui_helpers import pick_single_pdf, render_last_result, save_and_track, responsive_columns


# ==============================================================================
# 9. ĐÁNH SỐ TRANG (PAGE NUMBERS)
# ==============================================================================
def render_page_numbers_view(is_mobile: bool = False):
    filename, pdf_bytes = pick_single_pdf("page_numbers")
    if not pdf_bytes:
        render_last_result("page_numbers")
        return

    try:
        total_pages = get_pdf_page_count(pdf_bytes)
    except ValueError as e:
        st.error(str(e))
        return

    base_name = os.path.splitext(filename)[0]
    st.info(f"Tệp hiện tại: **{filename}** — Tổng cộng **{total_pages} trang**.")

    c1, c2 = st.columns(1 if is_mobile else 2)
    with c1:
        pos = st.selectbox(
            "Vị trí số trang:",
            options=[
                "bottom_center",
                "bottom_right",
                "bottom_left",
                "top_center",
                "top_right",
                "top_left",
            ],
            format_func=lambda p: {
                "bottom_center": "Dưới — Chính giữa",
                "bottom_right": "Dưới — Góc phải",
                "bottom_left": "Dưới — Góc trái",
                "top_center": "Trên — Chính giữa",
                "top_right": "Trên — Góc phải",
                "top_left": "Trên — Góc trái",
            }[p],
            key="pn_pos",
        )
    with c2:
        fmt_template = st.selectbox(
            "Định dạng hiển thị:",
            options=["{n}", "{n} / {total}", "Trang {n}", "Trang {n} / {total}"],
            index=1,
            format_func=lambda f: f.format(n=1, total=total_pages),
            key="pn_fmt",
        )

    c3, c4, c5 = st.columns(1 if is_mobile else 3)
    with c3:
        start_page = int(
            st.number_input(
                "Bắt đầu đánh từ trang số:",
                min_value=1,
                max_value=total_pages,
                value=1,
                step=1,
                help="Chọn 2 nếu muốn bỏ qua trang bìa.",
                key="pn_start_page",
            )
        )
    with c4:
        start_num = int(
            st.number_input(
                "Số hiển thị đầu tiên:",
                min_value=1,
                value=1,
                step=1,
                key="pn_start_num",
            )
        )
    with c5:
        font_size = int(
            st.number_input(
                "Cỡ chữ (pt):",
                min_value=8,
                max_value=24,
                value=11,
                step=1,
                key="pn_fontsize",
            )
        )

    if st.button("🔢 Đánh số trang ngay", type="primary", use_container_width=True, key="btn_run_pn"):
        try:
            with st.spinner("Đang chèn số trang..."):
                out_bytes = add_page_numbers(
                    pdf_bytes,
                    position=pos,
                    template=fmt_template,
                    start_page=start_page,
                    start_number=start_num,
                    font_size=font_size,
                )
            save_and_track(
                "page_numbers",
                f"{base_name}_numbered.pdf",
                out_bytes,
                "application/pdf",
                "Đánh số trang",
            )
            st.rerun()
        except Exception as e:
            st.error(f"Lỗi khi đánh số trang: {e}")

    render_last_result("page_numbers")


# ==============================================================================
# 10. ĐÓNG DẤU BẢN QUYỀN (WATERMARK)
# ==============================================================================
def render_watermark_view(is_mobile: bool = False):
    filename, pdf_bytes = pick_single_pdf("watermark")
    if not pdf_bytes:
        render_last_result("watermark")
        return

    try:
        total_pages = get_pdf_page_count(pdf_bytes)
    except ValueError as e:
        st.error(str(e))
        return

    base_name = os.path.splitext(filename)[0]
    st.info(f"Tệp hiện tại: **{filename}** — Tổng cộng **{total_pages} trang**.")

    wm_type = st.radio(
        "Loại dấu bản quyền:",
        options=["text", "image"],
        format_func=lambda t: "🔤 Đóng dấu bằng Chữ" if t == "text" else "🖼️ Đóng dấu bằng Ảnh / Logo",
        horizontal=True,
        key="wm_type_radio",
    )

    wm_text = ""
    wm_font_size = 48
    wm_color = (0.45, 0.45, 0.45)
    wm_layout = "center"
    wm_img_file = None
    wm_scale = 35
    wm_pos = "center"

    if wm_type == "text":
        wm_text = st.text_input("Nội dung chữ đóng dấu:", value="BẢN NHÁP", key="wm_text_input")
        c1, c2, c3 = st.columns(1 if is_mobile else 3)
        with c1:
            wm_font_size = st.slider("Cỡ chữ:", min_value=16, max_value=96, value=48, step=2, key="wm_fontsize")
        with c2:
            color_key = st.selectbox(
                "Màu chữ:",
                options=["gray", "red", "navy"],
                format_func=lambda c: {"gray": "Xám trung tính", "red": "Đỏ cảnh báo", "navy": "Xanh navy"}[c],
                key="wm_color_sel",
            )
            wm_color = {
                "gray": (0.45, 0.45, 0.45),
                "red": (0.80, 0.12, 0.12),
                "navy": (0.04, 0.15, 0.38),
            }[color_key]
        with c3:
            wm_layout = st.selectbox(
                "Bố cục:",
                options=["center", "tile"],
                format_func=lambda l: "Chính giữa trang" if l == "center" else "Lặp đều khắp trang (lưới)",
                key="wm_layout_sel",
            )
    else:
        wm_img_file = st.file_uploader(
            "Chọn ảnh logo (ưu tiên PNG nền trong suốt)",
            type=["png", "jpg", "jpeg", "webp"],
            accept_multiple_files=False,
            key="wm_img_up",
        )
        c1, c2 = st.columns(1 if is_mobile else 2)
        with c1:
            wm_scale = st.slider("Kích thước (% chiều ngang trang):", min_value=10, max_value=80, value=35, step=5, key="wm_scale")
        with c2:
            wm_pos = st.selectbox(
                "Vị trí đặt logo:",
                options=["center", "bottom_right", "top_right", "bottom_left", "top_left"],
                format_func=lambda p: {
                    "center": "Chính giữa trang",
                    "bottom_right": "Góc dưới phải",
                    "top_right": "Góc trên phải",
                    "bottom_left": "Góc dưới trái",
                    "top_left": "Góc trên trái",
                }[p],
                key="wm_pos_sel",
            )

    c_ang, c_opa = st.columns(1 if is_mobile else 2)
    with c_ang:
        default_angle = 45 if wm_type == "text" else 0
        wm_angle = st.slider("Góc xoay (độ):", min_value=-90, max_value=90, value=default_angle, step=5, key=f"wm_ang_{wm_type}")
    with c_opa:
        wm_opacity = st.slider("Độ rõ (Opacity):", min_value=0.05, max_value=0.80, value=0.25, step=0.05, key="wm_opacity")

    scope = st.radio(
        "Phạm vi áp dụng:",
        options=["all", "custom"],
        format_func=lambda s: f"Toàn bộ ({total_pages} trang)" if s == "all" else "Chọn khoảng trang",
        horizontal=not is_mobile,
        key="wm_scope",
    )
    custom_range = ""
    if scope == "custom":
        custom_range = st.text_input("Nhập khoảng trang (VD: 1-3, 5):", value="1", key="wm_range")

    if st.button("🏷️ Đóng dấu bản quyền ngay", type="primary", use_container_width=True, key="btn_run_wm"):
        try:
            indices = None if scope == "all" else parse_page_ranges(custom_range, total_pages)
            with st.spinner("Đang đóng dấu lên tệp PDF..."):
                if wm_type == "text":
                    out_bytes = add_text_watermark(
                        pdf_bytes,
                        text=wm_text,
                        font_size=wm_font_size,
                        angle=float(wm_angle),
                        opacity=float(wm_opacity),
                        color_rgb=wm_color,
                        layout=wm_layout,
                        page_indices=indices,
                    )
                else:
                    if wm_img_file is None:
                        st.warning("Vui lòng chọn ảnh logo để đóng dấu.")
                        return
                    out_bytes = add_image_watermark(
                        pdf_bytes,
                        img_bytes=wm_img_file.getvalue(),
                        scale_pct=wm_scale,
                        angle=float(wm_angle),
                        opacity=float(wm_opacity),
                        position=wm_pos,
                        page_indices=indices,
                    )
            save_and_track("watermark", f"{base_name}_watermarked.pdf", out_bytes, "application/pdf", "Đóng dấu PDF")
            st.rerun()
        except Exception as e:
            st.error(f"Lỗi khi đóng dấu PDF: {e}")

    render_last_result("watermark")


# ==============================================================================
# 11. BẢO VỆ PDF (PROTECT)
# ==============================================================================
def render_protect_view(is_mobile: bool = False):
    filename, pdf_bytes = pick_single_pdf("protect")
    if not pdf_bytes:
        render_last_result("protect")
        return

    encrypted, _ = is_pdf_encrypted(pdf_bytes)
    if encrypted:
        st.error("Tệp PDF này đã có mật khẩu sẵn. Vui lòng dùng công cụ **Mở khóa PDF** trước nếu muốn đổi mật khẩu.")
        return

    base_name = os.path.splitext(filename)[0]
    total_pages = get_pdf_page_count(pdf_bytes)
    st.info(f"Tệp hiện tại: **{filename}** — **{total_pages} trang** (Chưa đặt mật khẩu).")

    c1, c2 = st.columns(1 if is_mobile else 2)
    with c1:
        pwd = st.text_input("Nhập mật khẩu mới:", type="password", key="prot_pwd")
    with c2:
        pwd_confirm = st.text_input("Xác nhận lại mật khẩu:", type="password", key="prot_pwd_confirm")

    p1, p2 = st.columns(2)
    with p1:
        allow_print = st.checkbox("Cho phép in tệp", value=True, key="prot_allow_print")
    with p2:
        allow_copy = st.checkbox("Cho phép sao chép chữ", value=False, key="prot_allow_copy")

    if st.button("🔒 Mã hóa & Bảo vệ PDF", type="primary", use_container_width=True, key="btn_run_protect"):
        if not pwd:
            st.warning("Vui lòng nhập mật khẩu.")
        elif pwd != pwd_confirm:
            st.error("Mật khẩu xác nhận không khớp.")
        else:
            try:
                with st.spinner("Đang mã hóa AES-256..."):
                    out_bytes = protect_pdf(
                        pdf_bytes,
                        user_password=pwd,
                        allow_print=allow_print,
                        allow_copy=allow_copy,
                    )
                save_and_track("protect", f"{base_name}_protected.pdf", out_bytes, "application/pdf", "Bảo vệ PDF")
                st.rerun()
            except Exception as e:
                st.error(f"Lỗi khi mã hóa PDF: {e}")

    render_last_result("protect")


# ==============================================================================
# 12. MỞ KHÓA PDF (UNLOCK)
# ==============================================================================
def render_unlock_view(is_mobile: bool = False):
    filename, pdf_bytes = pick_single_pdf("unlock")
    if not pdf_bytes:
        render_last_result("unlock")
        return

    encrypted, needs_pass = is_pdf_encrypted(pdf_bytes)
    if not encrypted:
        st.warning(f"Tệp **{filename}** hiện không có mật khẩu bảo vệ nên không cần mở khóa.")
        return

    base_name = os.path.splitext(filename)[0]
    if needs_pass:
        st.info(f"Tệp **{filename}** đang yêu cầu mật khẩu để mở.")
        pwd = st.text_input("Nhập mật khẩu gốc của tệp PDF:", type="password", key="unlock_pwd")
    else:
        st.info(f"Tệp **{filename}** chỉ bị khóa quyền chỉnh sửa/in (không cần mật khẩu mở). Bạn có thể gỡ khóa ngay.")
        pwd = ""

    if st.button("🔓 Mở khóa PDF ngay", type="primary", use_container_width=True, key="btn_run_unlock"):
        try:
            with st.spinner("Đang gỡ bỏ lớp bảo vệ..."):
                out_bytes = unlock_pdf(pdf_bytes, password=pwd)
            save_and_track("unlock", f"{base_name}_unlocked.pdf", out_bytes, "application/pdf", "Mở khóa PDF")
            st.rerun()
        except Exception as e:
            st.error(f"Không thể mở khóa: {e}")

    render_last_result("unlock")