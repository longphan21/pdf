import hashlib
import os

import streamlit as st

from pdf_engine import (
    compress_pdf,
    get_pdf_page_count,
    images_to_pdf,
    parse_page_ranges,
    pdf_to_images,
    pdf_to_word,
    get_rotated_image_preview
)
from ui_helpers import pick_single_pdf, render_last_result, save_and_track, responsive_columns


def _bytes_hash(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()[:10]


def _fmt_size(num_bytes: int) -> str:
    kb = num_bytes / 1024.0
    if kb >= 1024:
        return f"{kb / 1024.0:.2f} MB"
    return f"{kb:.1f} KB"


# ==============================================================================
# 5. NÉN PDF (COMPRESS)
# ==============================================================================
def render_compress_view(is_mobile: bool = False):
    filename, pdf_bytes = pick_single_pdf("compress")
    if not pdf_bytes:
        render_last_result("compress", st.session_state.get("compress_last_note", ""))
        return

    try:
        total_pages = get_pdf_page_count(pdf_bytes)
    except ValueError as e:
        st.error(str(e))
        return

    orig_size = len(pdf_bytes)
    base_name = os.path.splitext(filename)[0]
    st.info(f"Tệp gốc: **{filename}** — **{total_pages} trang** — Dung lượng: **{_fmt_size(orig_size)}**")

    level = st.radio(
        "Chọn mức độ nén:",
        options=["low", "medium", "high"],
        index=1,
        format_func=lambda lv: {
            "low": "🟢 Nhẹ — Giữ nguyên chất lượng ảnh, chỉ dọn rác cấu trúc PDF",
            "medium": "🟡 Vừa (Khuyên dùng) — Cân bằng độ nét và dung lượng",
            "high": "🔴 Mạnh — Giảm tối đa dung lượng (phù hợp gửi Zalo/Email)",
        }[lv],
        key="compress_level_radio",
    )

    if st.button("🗜️ Nén PDF ngay", type="primary", use_container_width=True, key="btn_run_compress"):
        try:
            with st.spinner("Đang nén tệp PDF..."):
                out_bytes = compress_pdf(pdf_bytes, level=level)

            new_size = len(out_bytes)
            saved_pct = ((orig_size - new_size) * 100.0 / orig_size) if orig_size > 0 else 0.0
            if saved_pct > 0.1:
                note = f"Giảm **{saved_pct:.1f}%** ({_fmt_size(orig_size)} → {_fmt_size(new_size)})"
            else:
                note = "Tệp gốc đã được tối ưu sẵn nên dung lượng giữ nguyên."

            st.session_state["compress_last_note"] = note
            save_and_track("compress", f"{base_name}_compressed.pdf", out_bytes, "application/pdf", "Nén PDF")
            st.rerun()
        except Exception as e:
            st.error(f"Lỗi khi nén PDF: {e}")

    render_last_result("compress", st.session_state.get("compress_last_note", ""))

@st.cache_data(ttl=600, max_entries=40, show_spinner=False)
def _cached_img_preview(uid: str, raw: bytes, angle: int) -> bytes:
    return get_rotated_image_preview(raw, angle=angle)

# ==============================================================================
# 6. ẢNH SANG PDF (JPG/PNG -> PDF)
# ==============================================================================
def render_img_to_pdf_view(is_mobile: bool = False):
    uploaded_imgs = st.file_uploader(
        "Chọn 1 hoặc nhiều ảnh (JPG, PNG, WEBP)",
        type=["jpg", "jpeg", "png", "webp"],
        accept_multiple_files=True,
        key="up_img_to_pdf",
    )

    if not uploaded_imgs:
        render_last_result("img_to_pdf")
        return

    img_pool = {}
    for f in uploaded_imgs:
        raw = f.getvalue()
        uid = f"{f.name}_{_bytes_hash(raw)}"
        img_pool[uid] = {"name": f.name, "bytes": raw, "size": len(raw)}

    order_key = "img2pdf_order"
    cur_order = [uid for uid in st.session_state.get(order_key, []) if uid in img_pool]
    for uid in img_pool:
        if uid not in cur_order:
            cur_order.append(uid)
    st.session_state[order_key] = cur_order

    rot_map = st.session_state.setdefault("img2pdf_rotations", {})

    st.markdown(f"**Thứ tự ảnh trong PDF ({len(cur_order)} ảnh):**")
    for idx, uid in enumerate(cur_order):
        info = img_pool[uid]
        cur_angle = rot_map.get(uid, 0) % 360
        preview_bytes = _cached_img_preview(uid, info["bytes"], cur_angle)
        angle_badge = f" &nbsp; `↻ {cur_angle}°`" if cur_angle else ""

        with st.container(border=True):
            if is_mobile:
                st.image(preview_bytes, width=120)
                st.markdown(f"**{idx + 1}. {info['name']}** (`{_fmt_size(info['size'])}`){angle_badge}")
                c_rot, c_up, c_dn = st.columns(3)
            else:
                c_img, c_txt, c_rot, c_up, c_dn = st.columns([1.2, 4.4, 1, 1, 1], vertical_alignment="center")
                with c_img:
                    st.image(preview_bytes, width=70)
                with c_txt:
                    st.markdown(f"**{idx + 1}. {info['name']}** &nbsp; `{_fmt_size(info['size'])}`{angle_badge}")

            with c_rot:
                if st.button("↻", key=f"i2p_rot_{uid}", help="Xoay ảnh phải 90°", use_container_width=True):
                    rot_map[uid] = (cur_angle + 90) % 360
                    st.rerun()
            with c_up:
                if st.button("⬆️", key=f"i2p_up_{uid}", disabled=(idx == 0), use_container_width=True):
                    cur_order[idx - 1], cur_order[idx] = cur_order[idx], cur_order[idx - 1]
                    st.session_state[order_key] = cur_order
                    st.rerun()
            with c_dn:
                if st.button("⬇️", key=f"i2p_dn_{uid}", disabled=(idx == len(cur_order) - 1), use_container_width=True):
                    cur_order[idx + 1], cur_order[idx] = cur_order[idx], cur_order[idx + 1]
                    st.session_state[order_key] = cur_order
                    st.rerun()

    st.markdown("**Cấu hình trang PDF:**")
    c1, c2, c3 = responsive_columns(3, is_mobile)
    with c1:
        page_size = st.selectbox(
            "Khổ giấy:",
            options=["a4", "fit"],
            format_func=lambda x: "Khổ A4 chuẩn" if x == "a4" else "Vừa khít kích thước ảnh",
            key="i2p_pagesize",
        )
    with c2:
        orientation = st.selectbox(
            "Hướng giấy:",
            options=["auto", "portrait", "landscape"],
            format_func=lambda x: {
                "auto": "Tự động theo từng ảnh",
                "portrait": "Dọc (Portrait)",
                "landscape": "Ngang (Landscape)",
            }[x],
            disabled=(page_size == "fit"),
            key="i2p_orient",
        )
    with c3:
        margin_mm = st.selectbox(
            "Lề trang:",
            options=[0, 10, 20],
            index=1,
            format_func=lambda m: "Không lề (0 mm)" if m == 0 else f"Lề {m} mm",
            key="i2p_margin",
        )

    out_name = st.text_input("Tên tệp đầu ra:", value="images_to_pdf.pdf", key="i2p_out_name").strip()
    if out_name and not out_name.lower().endswith(".pdf"):
        out_name += ".pdf"

    if st.button("🖼️ Tạo tệp PDF ngay", type="primary", use_container_width=True, key="btn_run_img2pdf"):
        try:
            with st.spinner("Đang ghép ảnh thành tệp PDF..."):
                out_bytes = images_to_pdf(
                    [img_pool[uid]["bytes"] for uid in cur_order],
                    page_size=page_size,
                    orientation=orientation,
                    margin_mm=margin_mm,
                    rotations=[rot_map.get(uid, 0) for uid in cur_order],
                )
            save_and_track("img_to_pdf", out_name or "images_to_pdf.pdf", out_bytes, "application/pdf", "Ảnh sang PDF")
            st.rerun()
        except Exception as e:
            st.error(f"Lỗi khi tạo PDF từ ảnh: {e}")

    render_last_result("img_to_pdf")

# ==============================================================================
# 7. PDF SANG ẢNH (PDF -> JPG/PNG)
# ==============================================================================
def render_pdf_to_img_view(is_mobile: bool = False):
    filename, pdf_bytes = pick_single_pdf("pdf_to_img")
    if not pdf_bytes:
        render_last_result("pdf_to_img")
        return

    try:
        total_pages = get_pdf_page_count(pdf_bytes)
    except ValueError as e:
        st.error(str(e))
        return

    base_name = os.path.splitext(filename)[0]
    st.info(f"Tệp hiện tại: **{filename}** — Tổng cộng **{total_pages} trang**.")

    c1, c2 = responsive_columns(2, is_mobile)
    with c1:
        img_fmt = st.selectbox(
            "Định dạng ảnh:",
            options=["jpg", "png"],
            format_func=lambda f: "JPG (nhẹ, phổ biến)" if f == "jpg" else "PNG (sắc nét hơn, nặng hơn)",
            key="p2i_fmt",
        )
    with c2:
        dpi = st.selectbox(
            "Độ phân giải (DPI):",
            options=[100, 150, 200],
            index=1,
            format_func=lambda d: {
                100: "100 DPI — Nhẹ, nhanh",
                150: "150 DPI — Chuẩn (Khuyên dùng)",
                200: "200 DPI — Sắc nét (tốn RAM hơn)",
            }[d],
            key="p2i_dpi",
        )

    scope = st.radio(
        "Phạm vi trang xuất:",
        options=["all", "custom"],
        format_func=lambda s: f"Tất cả ({total_pages} trang)" if s == "all" else "Chọn khoảng trang",
        horizontal=not is_mobile,
        key="p2i_scope",
    )

    custom_range = ""
    if scope == "custom":
        custom_range = st.text_input(
            "Nhập khoảng trang cần xuất (VD: 1-3, 5):",
            value="1",
            key="p2i_range",
        )
    elif total_pages > 40 and dpi == 200:
        st.warning("Tệp có hơn 40 trang ở mức 200 DPI sẽ mất thêm thời gian và RAM. Nên chọn 150 DPI hoặc tách từng khoảng.")

    if st.button("📸 Chuyển PDF sang Ảnh", type="primary", use_container_width=True, key="btn_run_p2i"):
        try:
            indices = None if scope == "all" else parse_page_ranges(custom_range, total_pages)
            with st.spinner("Đang xuất trang PDF sang ảnh..."):
                out_bytes, out_name, out_mime = pdf_to_images(
                    pdf_bytes,
                    img_format=img_fmt,
                    dpi=dpi,
                    page_indices=indices,
                    base_name=base_name,
                )
            save_and_track("pdf_to_img", out_name, out_bytes, out_mime, f"PDF → {img_fmt.upper()}")
            st.rerun()
        except Exception as e:
            st.error(f"Lỗi khi xuất ảnh: {e}")

    render_last_result("pdf_to_img")


# ==============================================================================
# 8. PDF SANG WORD (.DOCX)
# ==============================================================================
def render_pdf_to_word_view(is_mobile: bool = False):
    filename, pdf_bytes = pick_single_pdf("pdf_to_word")
    if not pdf_bytes:
        render_last_result("pdf_to_word")
        return

    try:
        total_pages = get_pdf_page_count(pdf_bytes)
    except ValueError as e:
        st.error(str(e))
        return

    base_name = os.path.splitext(filename)[0]
    st.info(f"Tệp hiện tại: **{filename}** — Tổng cộng **{total_pages} trang**.")
    st.caption("Lưu ý: Chuyển đổi đạt độ chính xác cao nhất với PDF chứa văn bản gốc (PDF scan dạng ảnh sẽ không nhận diện được chữ để sửa).")

    scope = st.radio(
        "Phạm vi chuyển đổi:",
        options=["all", "range"],
        format_func=lambda s: f"Toàn bộ ({total_pages} trang)" if s == "all" else "Chọn từ trang ... đến trang ...",
        horizontal=not is_mobile,
        key="p2w_scope",
    )

    start_p, end_p = 1, total_pages
    if scope == "range":
        c1, c2 = st.columns(2)
        with c1:
            start_p = int(st.number_input("Từ trang:", min_value=1, max_value=total_pages, value=1, step=1, key="p2w_start"))
        with c2:
            end_p = int(st.number_input("Đến trang:", min_value=start_p, max_value=total_pages, value=total_pages, step=1, key="p2w_end"))

    if st.button("📘 Chuyển sang Word (.docx)", type="primary", use_container_width=True, key="btn_run_p2w"):
        try:
            s_idx = 0 if scope == "all" else (start_p - 1)
            e_idx = None if scope == "all" else end_p
            with st.spinner("Đang phân tích bố cục và chuyển đổi sang Word..."):
                docx_bytes = pdf_to_word(pdf_bytes, start_page=s_idx, end_page=e_idx)

            out_name = f"{base_name}.docx"
            docx_mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            save_and_track("pdf_to_word", out_name, docx_bytes, docx_mime, "PDF → Word")
            st.rerun()
        except Exception as e:
            st.error(f"Lỗi khi chuyển PDF sang Word: {e}")

    render_last_result("pdf_to_word")