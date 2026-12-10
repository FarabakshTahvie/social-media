"""Tests for phase 20: document uploads and text extraction."""

import io

import docx
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.workflows import documents, uploads
from apps.workflows.models import Upload

pytestmark = pytest.mark.django_db


def test_store_upload_decodes_cp1256_txt_to_utf8(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    # In Windows-1256, Arabic/Persian Yeh is U+064A (ي), which differs from U+06CC (ی)
    persian = "سلام دنيا! اين يک متن تستي است."
    raw = persian.encode("cp1256")
    up = uploads.store_upload(SimpleUploadedFile("notes.txt", raw))
    assert up.kind == Upload.Kind.DOCUMENT
    assert up.abspath().read_bytes().decode("utf-8") == persian


def test_store_upload_rejects_invalid_pdf_docx_and_oversized_document(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    with pytest.raises(uploads.UploadError, match="PDF"):
        uploads.store_upload(SimpleUploadedFile("bad.pdf", b"NOT_A_PDF"))
    with pytest.raises(uploads.UploadError, match="docx"):
        uploads.store_upload(SimpleUploadedFile("bad.docx", b"NOT_A_ZIP"))
    big = b"a" * (11 * 1024 * 1024)
    with pytest.raises(uploads.UploadError, match="۱۰ مگابایت"):
        uploads.store_upload(SimpleUploadedFile("huge.txt", big))


def test_extract_text_reads_docx_paragraphs_and_tables_and_rejects_empty_txt(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    d = docx.Document()
    d.add_paragraph("بخش اول مستندات پروژه")
    table = d.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "شاخص"
    table.cell(0, 1).text = "۴۳۵ متر"
    buf = io.BytesIO()
    d.save(buf)

    up_docx = uploads.store_upload(SimpleUploadedFile("report.docx", buf.getvalue()))
    extracted = documents.extract_text(up_docx)
    assert "بخش اول مستندات پروژه" in extracted
    assert "شاخص | ۴۳۵ متر" in extracted

    up_empty = uploads.store_upload(SimpleUploadedFile("empty.txt", b"   \n  "))
    with pytest.raises(documents.DocumentError, match="متنی در سند پیدا نشد"):
        documents.extract_text(up_empty)
