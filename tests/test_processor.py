import pytest

from app.processor import process_document

def test_page_count(sample_pdf):
    results = process_document(sample_pdf)
    assert results["page_count"] == 1

def test_word_count(sample_pdf):
    results = process_document(sample_pdf)
    assert results["word_count"] == 10

def test_keyword_extraction(sample_pdf):
    results = process_document(sample_pdf)
    assert "cloud" in results["keywords"]
    assert "systems" in results["keywords"]

def test_text_preview(sample_pdf):
    results = process_document(sample_pdf)
    assert "Cloud computing" in results["text_preview"]

def test_invalid_pdf():
    with pytest.raises(Exception):
        process_document(b"Invalid PDF contents")