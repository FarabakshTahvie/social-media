"""Upload -> plain text. Never executes anything from the file."""

from apps.workflows.uploads import decode_text  # noqa: F401  (برای استفاده‌ی مجدد)

MAX_CHARS = 300_000


class DocumentError(Exception):
    """Message is shown to the agent (and the user)."""


def extract_text(upload) -> str:
    p = upload.abspath()
    ext = p.suffix.lower()
    if ext in (".txt", ".md"):
        text = p.read_text("utf-8")
    elif ext == ".pdf":
        from pypdf import PdfReader

        try:
            pages = PdfReader(str(p)).pages
            text = "\n\n".join(
                f"## صفحه {i}\n{pg.extract_text() or ''}" for i, pg in enumerate(pages, 1)
            )
        except Exception as exc:  # noqa: BLE001
            raise DocumentError(f"PDF خوانده نشد: {type(exc).__name__}") from exc
    elif ext == ".docx":
        import docx

        d = docx.Document(str(p))
        rows = [para.text for para in d.paragraphs]
        for t in d.tables:
            rows += [" | ".join(c.text for c in r.cells) for r in t.rows]
        text = "\n".join(rows)
    else:
        raise DocumentError("نوع سند پشتیبانی نمی‌شود")
    if len(text.strip()) < 20:
        raise DocumentError("متنی در سند پیدا نشد (اسکن‌شده؟ OCR پشتیبانی نمی‌شود)")
    return text[:MAX_CHARS]
