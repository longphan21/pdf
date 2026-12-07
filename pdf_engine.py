import io
import zipfile
import os
import tempfile
from PIL import Image, ImageOps

import fitz  # PyMuPDF
from pypdf import PdfReader, PdfWriter


def _open_unencrypted_reader(pdf_bytes: bytes) -> PdfReader:
    reader = PdfReader(io.BytesIO(pdf_bytes))
    if reader.is_encrypted:
        raise ValueError("Tệp PDF đang được bảo vệ bằng mật khẩu. Vui lòng dùng công cụ 'Mở khóa PDF' trước.")
    return reader


def get_pdf_page_count(pdf_bytes: bytes) -> int:
    reader = _open_unencrypted_reader(pdf_bytes)
    return len(reader.pages)


def render_page_thumbnails(pdf_bytes: bytes, dpi: int = 65) -> list[bytes]:
    """Tạo ảnh thu nhỏ PNG cho từng trang PDF bằng PyMuPDF."""
    images = []
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if doc.is_encrypted:
            raise ValueError("Tệp PDF đang khóa mật khẩu, không thể xem trước.")
        zoom = dpi / 72.0
        matrix = fitz.Matrix(zoom, zoom)
        for page in doc:
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            images.append(pix.tobytes("png"))
    return images


def parse_page_ranges(range_str: str, total_pages: int) -> list[int]:
    """
    Chuyển chuỗi khoảng trang (VD: '1-3, 5, 8-6') thành danh sách chỉ số 0-based.
    Hỗ trợ cả khoảng đảo ngược (VD: '5-3' -> trang 5, 4, 3).
    """
    raw = str(range_str or "").strip()
    if not raw:
        raise ValueError("Vui lòng nhập ít nhất một số trang hoặc khoảng trang (VD: 1-3, 5).")

    indices = []
    for part in raw.split(","):
        token = part.strip()
        if not token:
            continue
        if "-" in token:
            bounds = token.split("-")
            if len(bounds) != 2 or not bounds[0].strip().isdigit() or not bounds[1].strip().isdigit():
                raise ValueError(f"Khoảng trang không hợp lệ: '{token}'. Định dạng đúng: 1-3.")
            start, end = int(bounds[0].strip()), int(bounds[1].strip())
            if start < 1 or end < 1 or start > total_pages or end > total_pages:
                raise ValueError(f"Khoảng trang '{token}' vượt quá tổng số trang ({total_pages}).")
            step = 1 if start <= end else -1
            for p in range(start, end + step, step):
                indices.append(p - 1)
        else:
            if not token.isdigit():
                raise ValueError(f"Số trang không hợp lệ: '{token}'.")
            p = int(token)
            if p < 1 or p > total_pages:
                raise ValueError(f"Trang {p} vượt quá tổng số trang ({total_pages}).")
            indices.append(p - 1)

    if not indices:
        raise ValueError("Không tìm thấy số trang hợp lệ.")
    return indices


def merge_pdfs(pdf_bytes_list: list[bytes]) -> bytes:
    """Nối nhiều tệp PDF theo đúng thứ tự danh sách đầu vào."""
    writer = PdfWriter()
    for idx, b in enumerate(pdf_bytes_list, start=1):
        try:
            reader = _open_unencrypted_reader(b)
        except ValueError as e:
            raise ValueError(f"Tệp thứ {idx}: {e}")
        for page in reader.pages:
            writer.add_page(page)

    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def split_pdf_extract(pdf_bytes: bytes, page_indices: list[int]) -> bytes:
    """Trích xuất các trang đã chọn (0-based) thành một tệp PDF mới."""
    reader = _open_unencrypted_reader(pdf_bytes)
    writer = PdfWriter()
    for idx in page_indices:
        writer.add_page(reader.pages[idx])

    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def split_pdf_all_to_zip(pdf_bytes: bytes, base_name: str = "page") -> bytes:
    """Tách mỗi trang thành 1 tệp PDF độc lập và đóng gói thành tệp ZIP."""
    reader = _open_unencrypted_reader(pdf_bytes)
    total = len(reader.pages)
    pad = max(2, len(str(total)))

    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for i, page in enumerate(reader.pages, start=1):
            writer = PdfWriter()
            writer.add_page(page)
            page_buf = io.BytesIO()
            writer.write(page_buf)
            zf.writestr(f"{base_name}_trang_{i:0{pad}d}.pdf", page_buf.getvalue())

    return zip_buf.getvalue()


def organize_pdf(pdf_bytes: bytes, ordered_indices: list[int]) -> bytes:
    """Sắp xếp lại hoặc xóa trang dựa trên danh sách chỉ số 0-based được giữ lại."""
    if not ordered_indices:
        raise ValueError("Cần giữ lại ít nhất 1 trang để tạo tệp PDF.")
    return split_pdf_extract(pdf_bytes, ordered_indices)


def rotate_pdf(pdf_bytes: bytes, rotation_map: dict[int, int]) -> bytes:
    """Xoay các trang theo từ điển {page_index_0_based: góc_xoay_thuận_chiều_90_180_270}."""
    reader = _open_unencrypted_reader(pdf_bytes)
    writer = PdfWriter()
    for i, page in enumerate(reader.pages):
        angle = rotation_map.get(i, 0) % 360
        if angle:
            page.rotate(angle)
        writer.add_page(page)

    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _pil_to_rgb(img: Image.Image) -> Image.Image:
    """Chuyển ảnh (kể cả PNG nền trong suốt) sang RGB nền trắng và chuẩn hóa hướng EXIF."""
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.split()[-1])
        return bg
    return img.convert("RGB")


def compress_pdf(pdf_bytes: bytes, level: str = "medium") -> bytes:
    """
    Nén PDF giữ nguyên khả năng chọn/tìm kiếm văn bản:
    - low: Dọn rác, gộp đối tượng trùng lặp, nén luồng (giữ nguyên chất lượng ảnh).
    - medium: Tối ưu cấu trúc + nén lại ảnh nhúng (tối đa 1600px, JPEG 65%).
    - high: Tối ưu cấu trúc + nén mạnh ảnh nhúng (tối đa 1100px, JPEG 40%).
    """
    presets = {
        "low": (None, None),
        "medium": (1600, 65),
        "high": (1100, 40),
    }
    max_dim, quality = presets.get(level, presets["medium"])

    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if doc.is_encrypted:
            raise ValueError("Tệp PDF đang được bảo vệ bằng mật khẩu. Vui lòng dùng công cụ 'Mở khóa PDF' trước.")

        if max_dim is not None and quality is not None:
            processed_xrefs = set()
            for page in doc:
                for img_info in page.get_images(full=True):
                    xref = img_info[0]
                    if xref in processed_xrefs:
                        continue
                    processed_xrefs.add(xref)
                    try:
                        base_img = doc.extract_image(xref)
                        # Bỏ qua ảnh có lớp mặt nạ trong suốt để tránh bị nền đen
                        if not base_img or base_img.get("smask", 0) != 0:
                            continue
                        orig_bytes = base_img["image"]
                        pil_img = Image.open(io.BytesIO(orig_bytes))
                        if pil_img.mode not in ("RGB", "L"):
                            pil_img = pil_img.convert("RGB")

                        w, h = pil_img.size
                        if max(w, h) > max_dim:
                            scale = max_dim / float(max(w, h))
                            pil_img = pil_img.resize(
                                (max(1, int(w * scale)), max(1, int(h * scale))),
                                Image.Resampling.LANCZOS,
                            )

                        buf = io.BytesIO()
                        pil_img.save(buf, format="JPEG", quality=quality, optimize=True)
                        new_bytes = buf.getvalue()
                        if len(new_bytes) < len(orig_bytes):
                            page.replace_image(xref, stream=new_bytes)
                    except Exception:
                        continue

        out_bytes = doc.tobytes(
            garbage=4,
            deflate=True,
            deflate_images=True,
            deflate_fonts=True,
            clean=True,
        )

    # Không bao giờ trả về tệp nặng hơn tệp gốc
    return out_bytes if len(out_bytes) < len(pdf_bytes) else pdf_bytes


def _rotate_pil_cw(img: Image.Image, angle: int) -> Image.Image:
    """Xoay ảnh thuận chiều kim đồng hồ (90, 180, 270 độ) không suy hao."""
    deg = angle % 360
    if deg == 90:
        return img.transpose(Image.Transpose.ROTATE_270)
    if deg == 180:
        return img.transpose(Image.Transpose.ROTATE_180)
    if deg == 270:
        return img.transpose(Image.Transpose.ROTATE_90)
    return img


def get_rotated_image_preview(img_bytes: bytes, angle: int = 0, max_size: int = 240) -> bytes:
    """Tạo ảnh thu nhỏ đã chuẩn hóa EXIF và xoay đúng góc để hiển thị trên UI."""
    pil_img = _pil_to_rgb(Image.open(io.BytesIO(img_bytes)))
    pil_img = _rotate_pil_cw(pil_img, angle)
    pil_img.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    pil_img.save(buf, format="JPEG", quality=82)
    return buf.getvalue()


def images_to_pdf(
    image_bytes_list: list[bytes],
    page_size: str = "a4",
    orientation: str = "auto",
    margin_mm: int = 10,
    rotations: list[int] | None = None,
    quality_preset: str = "balanced",
) -> bytes:
    """
    Ghép nhiều ảnh (JPG/PNG/WEBP) thành 1 tệp PDF kèm tùy chọn giảm độ phân giải:
    - original: Giữ nguyên kích thước gốc, JPEG 92%
    - balanced: Cạnh dài tối đa 1600px, JPEG 75% (Khuyên dùng, giảm ~75-85% dung lượng)
    - light: Cạnh dài tối đa 1200px, JPEG 55% (Siêu nhẹ để gửi Zalo/Email)
    """
    if not image_bytes_list:
        raise ValueError("Vui lòng chọn ít nhất 1 tệp ảnh.")

    presets = {
        "original": (None, 92),
        "balanced": (1600, 75),
        "light": (1200, 55),
    }
    max_dim, jpeg_quality = presets.get(quality_preset, presets["balanced"])

    margin_pt = margin_mm * 72.0 / 25.4
    out_doc = fitz.open()

    try:
        for idx, raw in enumerate(image_bytes_list):
            pil_img = _pil_to_rgb(Image.open(io.BytesIO(raw)))
            angle = rotations[idx] if (rotations and idx < len(rotations)) else 0
            pil_img = _rotate_pil_cw(pil_img, angle)

            if max_dim is not None and max(pil_img.size) > max_dim:
                pil_img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)

            w_px, h_px = pil_img.size

            img_buf = io.BytesIO()
            pil_img.save(img_buf, format="JPEG", quality=jpeg_quality, optimize=True)
            clean_img_bytes = img_buf.getvalue()

            if page_size == "fit":
                w_pt = w_px * 72.0 / 96.0
                h_pt = h_px * 72.0 / 96.0
                page = out_doc.new_page(width=w_pt + 2 * margin_pt, height=h_pt + 2 * margin_pt)
                rect = fitz.Rect(margin_pt, margin_pt, margin_pt + w_pt, margin_pt + h_pt)
            else:
                a4_w, a4_h = 595.28, 841.89
                is_landscape = (orientation == "landscape") or (orientation == "auto" and w_px > h_px)
                pw, ph = (a4_h, a4_w) if is_landscape else (a4_w, a4_h)
                page = out_doc.new_page(width=pw, height=ph)
                rect = fitz.Rect(margin_pt, margin_pt, pw - margin_pt, ph - margin_pt)

            page.insert_image(rect, stream=clean_img_bytes, keep_proportion=True)

        return out_doc.tobytes(garbage=3, deflate=True)
    finally:
        out_doc.close()


def pdf_to_images(
    pdf_bytes: bytes,
    img_format: str = "jpg",
    dpi: int = 150,
    page_indices: list[int] | None = None,
    base_name: str = "page",
) -> tuple[bytes, str, str]:
    """
    Xuất các trang PDF sang ảnh JPG/PNG.
    - Nếu chỉ có 1 trang: trả về trực tiếp tệp ảnh.
    - Nếu từ 2 trang trở lên: đóng gói thành tệp .ZIP.
    Trả về: (data_bytes, output_filename, mime_type).
    """
    fmt = "jpg" if img_format.lower() in ("jpg", "jpeg") else "png"
    pil_fmt = "JPEG" if fmt == "jpg" else "PNG"
    mime_single = "image/jpeg" if fmt == "jpg" else "image/png"

    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if doc.is_encrypted:
            raise ValueError("Tệp PDF đang được bảo vệ bằng mật khẩu. Vui lòng dùng công cụ 'Mở khóa PDF' trước.")

        total = len(doc)
        targets = page_indices if page_indices is not None else list(range(total))
        if not targets:
            raise ValueError("Không có trang hợp lệ để chuyển đổi.")

        zoom = dpi / 72.0
        matrix = fitz.Matrix(zoom, zoom)
        pad = max(2, len(str(total)))

        def _render_one(idx: int) -> bytes:
            pix = doc[idx].get_pixmap(matrix=matrix, alpha=False)
            pil_img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            buf = io.BytesIO()
            if pil_fmt == "JPEG":
                pil_img.save(buf, format="JPEG", quality=90, optimize=True)
            else:
                pil_img.save(buf, format="PNG", optimize=True)
            return buf.getvalue()

        if len(targets) == 1:
            p_num = targets[0] + 1
            return _render_one(targets[0]), f"{base_name}_trang_{p_num:0{pad}d}.{fmt}", mime_single

        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for idx in targets:
                p_num = idx + 1
                zf.writestr(f"{base_name}_trang_{p_num:0{pad}d}.{fmt}", _render_one(idx))

        return zip_buf.getvalue(), f"{base_name}_images_{fmt}.zip", "application/zip"


def pdf_to_word(pdf_bytes: bytes, start_page: int = 0, end_page: int | None = None) -> bytes:
    """Chuyển đổi PDF sang Word (.docx) bằng pdf2docx (nạp lazy để nhẹ app khi khởi động)."""
    _open_unencrypted_reader(pdf_bytes)
    from pdf2docx import Converter

    with tempfile.TemporaryDirectory() as tmpdir:
        pdf_path = os.path.join(tmpdir, "input.pdf")
        docx_path = os.path.join(tmpdir, "output.docx")

        with open(pdf_path, "wb") as f:
            f.write(pdf_bytes)

        cv = Converter(pdf_path)
        try:
            cv.convert(docx_path, start=start_page, end=end_page)
        finally:
            cv.close()

        with open(docx_path, "rb") as f:
            return f.read()


def _load_unicode_font(bold: bool = False) -> fitz.Font:
    """Tìm font hệ thống hỗ trợ tiếng Việt (Linux/Streamlit Cloud & Windows), fallback về Helvetica."""
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
        ]
    )
    for path in candidates:
        if os.path.exists(path):
            try:
                return fitz.Font(fontfile=path)
            except Exception:
                continue
    return fitz.Font("hebo" if bold else "helv")


def is_pdf_encrypted(pdf_bytes: bytes) -> tuple[bool, bool]:
    """Kiểm tra trạng thái khóa của PDF. Trả về (is_encrypted, needs_pass)."""
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        return bool(doc.is_encrypted), bool(doc.needs_pass)


def add_page_numbers(
    pdf_bytes: bytes,
    position: str = "bottom_center",
    template: str = "{n} / {total}",
    start_page: int = 1,
    start_number: int = 1,
    font_size: int = 11,
    margin_pt: float = 24.0,
    color_rgb: tuple[float, float, float] = (0.15, 0.15, 0.15),
) -> bytes:
    """Chèn số trang vào PDF theo vị trí, định dạng và trang bắt đầu."""
    font = _load_unicode_font(bold=False)

    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if doc.is_encrypted:
            raise ValueError("Tệp PDF đang được bảo vệ bằng mật khẩu. Vui lòng dùng công cụ 'Mở khóa PDF' trước.")

        total_pages = len(doc)
        for idx, page in enumerate(doc):
            page_num_1based = idx + 1
            if page_num_1based < start_page:
                continue

            display_num = start_number + (page_num_1based - start_page)
            label = template.format(n=display_num, total=total_pages)

            page.wrap_contents()
            pw, ph = page.rect.width, page.rect.height
            text_w = font.text_length(label, fontsize=font_size)

            if "left" in position:
                x = margin_pt
            elif "right" in position:
                x = max(margin_pt, pw - margin_pt - text_w)
            else:
                x = (pw - text_w) / 2.0

            if "top" in position:
                y = margin_pt + font_size * 0.85
            else:
                y = ph - margin_pt

            tw = fitz.TextWriter(page.rect)
            tw.append(fitz.Point(x, y), label, font=font, fontsize=font_size)
            tw.write_text(page, color=color_rgb)

        return doc.tobytes(garbage=3, deflate=True)


def add_text_watermark(
    pdf_bytes: bytes,
    text: str,
    font_size: int = 48,
    angle: float = 45.0,
    opacity: float = 0.22,
    color_rgb: tuple[float, float, float] = (0.45, 0.45, 0.45),
    layout: str = "center",
    page_indices: list[int] | None = None,
) -> bytes:
    """Đóng dấu chữ mờ (hỗ trợ tiếng Việt, góc xoay và bố cục chính giữa hoặc lặp lưới)."""
    clean_text = str(text or "").strip()
    if not clean_text:
        raise ValueError("Vui lòng nhập nội dung chữ cần đóng dấu.")

    font = _load_unicode_font(bold=True)

    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if doc.is_encrypted:
            raise ValueError("Tệp PDF đang được bảo vệ bằng mật khẩu. Vui lòng dùng công cụ 'Mở khóa PDF' trước.")

        target_set = set(page_indices) if page_indices is not None else set(range(len(doc)))
        text_w = font.text_length(clean_text, fontsize=font_size)
        rot_matrix = fitz.Matrix(angle)

        for idx, page in enumerate(doc):
            if idx not in target_set:
                continue
            page.wrap_contents()
            pw, ph = page.rect.width, page.rect.height
            clip_rect = fitz.Rect(-pw, -ph, 2 * pw, 2 * ph)

            if layout == "tile":
                pivots = [
                    fitz.Point(pw * fx, ph * fy)
                    for fy in (0.22, 0.50, 0.78)
                    for fx in (0.28, 0.72)
                ]
            else:
                pivots = [fitz.Point(pw / 2.0, ph / 2.0)]

            for pivot in pivots:
                tw = fitz.TextWriter(clip_rect)
                origin = fitz.Point(pivot.x - text_w / 2.0, pivot.y + font_size * 0.35)
                tw.append(origin, clean_text, font=font, fontsize=font_size)
                tw.write_text(page, color=color_rgb, opacity=opacity, morph=(pivot, rot_matrix))

        return doc.tobytes(garbage=3, deflate=True)


def add_image_watermark(
    pdf_bytes: bytes,
    img_bytes: bytes,
    scale_pct: int = 35,
    angle: float = 0.0,
    opacity: float = 0.30,
    position: str = "center",
    page_indices: list[int] | None = None,
) -> bytes:
    """Đóng dấu hình ảnh/logo mờ lên các trang PDF."""
    pil_img = ImageOps.exif_transpose(Image.open(io.BytesIO(img_bytes))).convert("RGBA")
    r, g, b, a = pil_img.split()
    a = a.point(lambda px: int(px * opacity))
    pil_img = Image.merge("RGBA", (r, g, b, a))

    if angle % 360 != 0:
        pil_img = pil_img.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC)

    img_buf = io.BytesIO()
    pil_img.save(img_buf, format="PNG")
    wm_png = img_buf.getvalue()
    aspect = pil_img.height / float(max(1, pil_img.width))

    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if doc.is_encrypted:
            raise ValueError("Tệp PDF đang được bảo vệ bằng mật khẩu. Vui lòng dùng công cụ 'Mở khóa PDF' trước.")

        target_set = set(page_indices) if page_indices is not None else set(range(len(doc)))
        margin = 24.0

        for idx, page in enumerate(doc):
            if idx not in target_set:
                continue
            page.wrap_contents()
            pw, ph = page.rect.width, page.rect.height

            w = pw * (scale_pct / 100.0)
            h = w * aspect
            if h > ph * 0.85:
                h = ph * 0.85
                w = h / max(aspect, 1e-6)

            if position == "top_left":
                x0, y0 = margin, margin
            elif position == "top_right":
                x0, y0 = pw - margin - w, margin
            elif position == "bottom_left":
                x0, y0 = margin, ph - margin - h
            elif position == "bottom_right":
                x0, y0 = pw - margin - w, ph - margin - h
            else:
                x0, y0 = (pw - w) / 2.0, (ph - h) / 2.0

            rect = fitz.Rect(x0, y0, x0 + w, y0 + h)
            page.insert_image(rect, stream=wm_png, keep_proportion=True, overlay=True)

        return doc.tobytes(garbage=3, deflate=True)


def protect_pdf(
    pdf_bytes: bytes,
    user_password: str,
    allow_print: bool = True,
    allow_copy: bool = False,
) -> bytes:
    """Mã hóa và đặt mật khẩu mở tệp PDF chuẩn AES-256."""
    if not user_password:
        raise ValueError("Mật khẩu không được để trống.")

    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if doc.is_encrypted:
            raise ValueError("Tệp PDF này đã được đặt mật khẩu sẵn. Vui lòng mở khóa trước khi đặt mật khẩu mới.")

        perm = fitz.PDF_PERM_ACCESSIBILITY
        if allow_print:
            perm |= fitz.PDF_PERM_PRINT
        if allow_copy:
            perm |= fitz.PDF_PERM_COPY

        return doc.tobytes(
            encryption=fitz.PDF_ENCRYPT_AES_256,
            user_pw=user_password,
            owner_pw=user_password,
            permissions=perm,
            deflate=True,
        )


def unlock_pdf(pdf_bytes: bytes, password: str = "") -> bytes:
    """Gỡ mật khẩu bảo vệ khỏi tệp PDF khi có mật khẩu gốc."""
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        if not doc.is_encrypted:
            raise ValueError("Tệp PDF này hiện không có mật khẩu bảo vệ.")

        if doc.needs_pass:
            if not password:
                raise ValueError("Vui lòng nhập mật khẩu gốc để mở khóa tệp PDF.")
            if doc.authenticate(password) == 0:
                raise ValueError("Mật khẩu không chính xác. Vui lòng kiểm tra lại.")
        elif password:
            doc.authenticate(password)

        return doc.tobytes(
            encryption=fitz.PDF_ENCRYPT_NONE,
            garbage=3,
            deflate=True,
        )