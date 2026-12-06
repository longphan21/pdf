import hashlib
import os

import streamlit as st

from pdf_engine import (
    get_pdf_page_count,
    merge_pdfs,
    organize_pdf,
    parse_page_ranges,
    render_page_thumbnails,
    rotate_pdf,
    split_pdf_all_to_zip,
    split_pdf_extract,
)
from ui_helpers import add_to_session_history, get_session_pdf_items, responsive_columns


@st.cache_data(ttl=600, max_entries=5, show_spinner=False)
def _cached_thumbnails(file_hash: str, pdf_bytes: bytes, dpi: int = 65) -> list[bytes]:
    return render_page_thumbnails(pdf_bytes, dpi=dpi)


def _bytes_hash(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()[:10]


def _pick_single_pdf(tool_key: str):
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

    uploaded = st.file_uploader(
        "Chọn tệp PDF cần xử lý",
        type=["pdf"],
        accept_multiple_files=False,
        key=f"up_{tool_key}",
    )
    if uploaded is None:
        return None, None
    return uploaded.name, uploaded.getvalue()


def _render_last_result(tool_key: str):
    """Hiển thị hộp tải xuống cho kết quả vừa xử lý mà không nhân đôi bộ nhớ."""
    last_id = st.session_state.get(f"last_result_id_{tool_key}")
    if not last_id:
        return
    history = st.session_state.get("session_history", [])
    item = next((h for h in history if h["id"] == last_id), None)
    if not item:
        return

    with st.container(border=True):
        st.success(f"Hoàn tất: **{item['filename']}** ({item['size_kb']} KB)")
        st.download_button(
            label=f"📥 Tải xuống {item['filename']}",
            data=item["bytes"],
            file_name=item["filename"],
            mime=item["mime"],
            type="primary",
            use_container_width=True,
            key=f"dl_res_{tool_key}_{item['id']}",
        )


def _save_and_track(tool_key: str, filename: str, data_bytes: bytes, mime: str, tool_label: str):
    add_to_session_history(filename, data_bytes, mime, tool_label)
    newest_id = st.session_state["session_history"][0]["id"]
    st.session_state[f"last_result_id_{tool_key}"] = newest_id


# ==============================================================================
# 1. NỐI PDF (MERGE)
# ==============================================================================
def render_merge_view(is_mobile: bool = False):
    uploaded_files = st.file_uploader(
        "Chọn từ 2 tệp PDF trở lên để nối",
        type=["pdf"],
        accept_multiple_files=True,
        key="up_merge_files",
    )

    # Tùy chọn gộp thêm tệp PDF đang có trong lịch sử phiên
    session_pdfs = get_session_pdf_items()
    selected_hist_ids = []
    if session_pdfs:
        hist_map = {item["id"]: item for item in session_pdfs}
        selected_hist_ids = st.multiselect(
            "Hoặc chọn thêm tệp từ Lịch sử phiên (tùy chọn):",
            options=list(hist_map.keys()),
            format_func=lambda i: f"{hist_map[i]['filename']} ({hist_map[i]['size_kb']} KB)",
            key="merge_hist_extra",
        )

    # Gom danh sách tệp đầu vào kèm khóa định danh duy nhất
    file_pool = {}
    if uploaded_files:
        for f in uploaded_files:
            raw = f.getvalue()
            uid = f"up_{f.name}_{_bytes_hash(raw)}"
            file_pool[uid] = {"name": f.name, "bytes": raw}

    for hid in selected_hist_ids:
        item = next((h for h in session_pdfs if h["id"] == hid), None)
        if item:
            uid = f"hist_{item['id']}"
            file_pool[uid] = {"name": item["filename"], "bytes": item["bytes"]}

    if not file_pool:
        _render_last_result("merge")
        return

    # Đồng bộ thứ tự nối trong session_state
    order_key = "merge_file_order"
    cur_order = [uid for uid in st.session_state.get(order_key, []) if uid in file_pool]
    for uid in file_pool:
        if uid not in cur_order:
            cur_order.append(uid)
    st.session_state[order_key] = cur_order

    st.markdown(f"**Thứ tự nối tệp ({len(cur_order)} tệp):**")
    for idx, uid in enumerate(cur_order):
        info = file_pool[uid]
        try:
            n_pages = get_pdf_page_count(info["bytes"])
            page_note = f"{n_pages} trang"
        except ValueError:
            page_note = "🔒 Đang khóa mật khẩu"

        with st.container(border=True):
            if is_mobile:
                st.markdown(f"**{idx + 1}. {info['name']}** — `{page_note}`")
                c_up, c_dn = st.columns(2)
            else:
                c_txt, c_up, c_dn = st.columns([6, 1, 1], vertical_alignment="center")
                with c_txt:
                    st.markdown(f"**{idx + 1}. {info['name']}** &nbsp; `{page_note}`")

            with c_up:
                if st.button("⬆️", key=f"m_up_{uid}", disabled=(idx == 0), use_container_width=True):
                    cur_order[idx - 1], cur_order[idx] = cur_order[idx], cur_order[idx - 1]
                    st.session_state[order_key] = cur_order
                    st.rerun()
            with c_dn:
                if st.button("⬇️", key=f"m_dn_{uid}", disabled=(idx == len(cur_order) - 1), use_container_width=True):
                    cur_order[idx + 1], cur_order[idx] = cur_order[idx], cur_order[idx + 1]
                    st.session_state[order_key] = cur_order
                    st.rerun()

    out_name = st.text_input("Tên tệp đầu ra:", value="merged.pdf", key="merge_out_name").strip()
    if out_name and not out_name.lower().endswith(".pdf"):
        out_name += ".pdf"

    if len(cur_order) < 2:
        st.info("Cần chọn ít nhất 2 tệp PDF để thực hiện nối.")
    else:
        if st.button("🔗 Nối PDF ngay", type="primary", use_container_width=True, key="btn_run_merge"):
            try:
                with st.spinner("Đang nối các tệp PDF..."):
                    merged_bytes = merge_pdfs([file_pool[uid]["bytes"] for uid in cur_order])
                _save_and_track("merge", out_name or "merged.pdf", merged_bytes, "application/pdf", "Nối PDF")
                st.rerun()
            except Exception as e:
                st.error(f"Không thể nối tệp: {e}")

    _render_last_result("merge")


# ==============================================================================
# 2. TÁCH PDF (SPLIT)
# ==============================================================================
def render_split_view(is_mobile: bool = False):
    filename, pdf_bytes = _pick_single_pdf("split")
    if not pdf_bytes:
        _render_last_result("split")
        return

    try:
        total_pages = get_pdf_page_count(pdf_bytes)
    except ValueError as e:
        st.error(str(e))
        return

    base_name = os.path.splitext(filename)[0]
    st.info(f"Tệp hiện tại: **{filename}** — Tổng cộng **{total_pages} trang**.")

    split_mode = st.radio(
        "Chế độ tách:",
        options=["range", "all_zip"],
        format_func=lambda x: (
            "Trích xuất theo khoảng trang (ra 1 tệp PDF)"
            if x == "range"
            else "Tách từng trang lẻ (đóng gói thành tệp .ZIP)"
        ),
        key="split_mode_radio",
    )

    range_str = ""
    if split_mode == "range":
        range_str = st.text_input(
            "Nhập khoảng trang cần lấy (VD: 1-3, 5):",
            value=f"1-{min(2, total_pages)}",
            key="split_range_input",
        )

    if st.button("✂️ Thực hiện tách PDF", type="primary", use_container_width=True, key="btn_run_split"):
        try:
            with st.spinner("Đang tách tệp PDF..."):
                if split_mode == "range":
                    indices = parse_page_ranges(range_str, total_pages)
                    out_bytes = split_pdf_extract(pdf_bytes, indices)
                    out_name = f"{base_name}_split.pdf"
                    _save_and_track("split", out_name, out_bytes, "application/pdf", "Tách PDF")
                else:
                    out_bytes = split_pdf_all_to_zip(pdf_bytes, base_name=base_name)
                    out_name = f"{base_name}_tat_ca_trang.zip"
                    _save_and_track("split", out_name, out_bytes, "application/zip", "Tách PDF (ZIP)")
            st.rerun()
        except Exception as e:
            st.error(f"Lỗi khi tách PDF: {e}")

    _render_last_result("split")


# ==============================================================================
# 3. SẮP XẾP & XÓA TRANG (ORGANIZE)
# ==============================================================================
def render_organize_view(is_mobile: bool = False):
    filename, pdf_bytes = _pick_single_pdf("organize")
    if not pdf_bytes:
        _render_last_result("organize")
        return

    try:
        total_pages = get_pdf_page_count(pdf_bytes)
    except ValueError as e:
        st.error(str(e))
        return

    f_hash = _bytes_hash(pdf_bytes)
    base_name = os.path.splitext(filename)[0]
    st.info(f"Tệp hiện tại: **{filename}** — Tổng cộng **{total_pages} trang**.")

    default_mode = "visual" if total_pages <= 30 else "text"
    org_mode = st.radio(
        "Cách sắp xếp:",
        options=["visual", "text"],
        index=0 if default_mode == "visual" else 1,
        format_func=lambda x: (
            "🖼️ Trực quan (xem ảnh thu nhỏ, tích chọn giữ/xóa & đổi vị trí)"
            if x == "visual"
            else "⌨️ Nhập nhanh thứ tự trang (tiện cho tệp dày)"
        ),
        horizontal=not is_mobile,
        key=f"org_mode_{f_hash}",
    )

    if org_mode == "visual":
        if total_pages > 30:
            st.warning("Tệp có hơn 30 trang nên tải ảnh thu nhỏ sẽ hơi chậm; bạn có thể chuyển sang chế độ 'Nhập nhanh'.")

        with st.spinner("Đang tạo ảnh xem trước các trang..."):
            thumbs = _cached_thumbnails(f_hash, pdf_bytes, dpi=65)

        n_cols = 2 if is_mobile else 4
        kept_pages = []

        for row_start in range(0, total_pages, n_cols):
            cols = st.columns(n_cols)
            for offset, page_idx in enumerate(range(row_start, min(row_start + n_cols, total_pages))):
                page_num = page_idx + 1
                with cols[offset]:
                    with st.container(border=True):
                        st.image(thumbs[page_idx], use_container_width=True)
                        keep = st.checkbox(
                            f"Giữ trang {page_num}",
                            value=True,
                            key=f"org_keep_{f_hash}_{page_idx}",
                        )
                        order_val = st.number_input(
                            "Thứ tự",
                            min_value=1,
                            max_value=total_pages,
                            value=page_num,
                            step=1,
                            disabled=not keep,
                            key=f"org_pos_{f_hash}_{page_idx}",
                        )
                        if keep:
                            kept_pages.append((int(order_val), page_idx))

        if st.button("📑 Lưu thứ tự trang mới", type="primary", use_container_width=True, key="btn_run_org_visual"):
            try:
                kept_pages.sort(key=lambda pair: (pair[0], pair[1]))
                final_indices = [pair[1] for pair in kept_pages]
                with st.spinner("Đang tạo tệp PDF mới..."):
                    out_bytes = organize_pdf(pdf_bytes, final_indices)
                _save_and_track("organize", f"{base_name}_organized.pdf", out_bytes, "application/pdf", "Sắp xếp PDF")
                st.rerun()
            except Exception as e:
                st.error(f"Lỗi: {e}")

    else:
        seq_str = st.text_input(
            "Nhập thứ tự các trang muốn giữ lại (trang không nhập sẽ bị xóa — VD: 1, 3-5, 2):",
            value=f"1-{total_pages}",
            key=f"org_seq_{f_hash}",
        )
        if st.button("📑 Tạo tệp PDF theo thứ tự này", type="primary", use_container_width=True, key="btn_run_org_text"):
            try:
                final_indices = parse_page_ranges(seq_str, total_pages)
                with st.spinner("Đang sắp xếp lại các trang..."):
                    out_bytes = organize_pdf(pdf_bytes, final_indices)
                _save_and_track("organize", f"{base_name}_organized.pdf", out_bytes, "application/pdf", "Sắp xếp PDF")
                st.rerun()
            except Exception as e:
                st.error(f"Lỗi: {e}")

    _render_last_result("organize")


# ==============================================================================
# 4. XOAY PDF (ROTATE)
# ==============================================================================
def render_rotate_view(is_mobile: bool = False):
    filename, pdf_bytes = _pick_single_pdf("rotate")
    if not pdf_bytes:
        _render_last_result("rotate")
        return

    try:
        total_pages = get_pdf_page_count(pdf_bytes)
    except ValueError as e:
        st.error(str(e))
        return

    f_hash = _bytes_hash(pdf_bytes)
    base_name = os.path.splitext(filename)[0]
    st.info(f"Tệp hiện tại: **{filename}** — Tổng cộng **{total_pages} trang**.")

    c1, c2 = responsive_columns(2, is_mobile)
    with c1:
        angle = st.selectbox(
            "Góc xoay:",
            options=[90, 180, 270],
            format_func=lambda a: {
                90: "↻ Xoay phải 90° (thuận chiều kim đồng hồ)",
                180: "↕️ Lật ngược 180°",
                270: "↺ Xoay trái 90° (270° thuận chiều)",
            }[a],
            key="rot_angle_sel",
        )
    with c2:
        scope = st.radio(
            "Phạm vi áp dụng:",
            options=["all", "custom"],
            format_func=lambda s: "Toàn bộ trang" if s == "all" else "Chỉ các trang chỉ định",
            horizontal=not is_mobile,
            key="rot_scope_radio",
        )

    custom_pages_str = ""
    if scope == "custom":
        custom_pages_str = st.text_input(
            "Nhập số trang cần xoay (VD: 1, 3-4):",
            value="1",
            key="rot_custom_pages",
        )

    with st.expander("👁️ Xem nhanh ảnh thu nhỏ để kiểm tra hướng trang", expanded=(total_pages <= 8)):
        with st.spinner("Đang tải ảnh xem trước..."):
            thumbs = _cached_thumbnails(f_hash, pdf_bytes, dpi=60)
        n_cols = 2 if is_mobile else 4
        for row_start in range(0, min(total_pages, 24), n_cols):
            cols = st.columns(n_cols)
            for offset, page_idx in enumerate(range(row_start, min(row_start + n_cols, min(total_pages, 24)))):
                with cols[offset]:
                    st.image(thumbs[page_idx], caption=f"Trang {page_idx + 1}", use_container_width=True)
        if total_pages > 24:
            st.caption(f"Đang hiển thị trước 24/{total_pages} trang để tiết kiệm RAM.")

    if st.button("🔄 Xoay PDF ngay", type="primary", use_container_width=True, key="btn_run_rotate"):
        try:
            if scope == "all":
                rot_map = {i: angle for i in range(total_pages)}
            else:
                target_indices = parse_page_ranges(custom_pages_str, total_pages)
                rot_map = {i: angle for i in target_indices}

            with st.spinner("Đang xoay các trang PDF..."):
                out_bytes = rotate_pdf(pdf_bytes, rot_map)
            _save_and_track("rotate", f"{base_name}_rotated.pdf", out_bytes, "application/pdf", f"Xoay PDF ({angle}°)")
            st.rerun()
        except Exception as e:
            st.error(f"Lỗi khi xoay PDF: {e}")

    _render_last_result("rotate")