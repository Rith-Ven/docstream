import re

from io import BytesIO
from collections import Counter
from pypdf import PdfReader


STOP_WORDS = {
    "the", "a", "an", "and", "or", "is", "are",
    "was", "were", "to", "of", "in", "for",
    "on", "with", "that", "this", "it", "as",
    "at", "by", "from", "be", "has", "have",
    "not", "but", "can", "will", "which",
    "their", "they", "you", "we", "our"
}


def process_document(contents: bytes):
    """Extract text and metadata from a PDF."""

    # Read PDF directly from memory
    reader = PdfReader(BytesIO(contents))

    # Extract text from every page
    pages = []

    for page in reader.pages:
        pages.append(page.extract_text() or "")

    full_text = "\n".join(pages)

    # Tokenize text using regular expressions
    words = re.findall(r"\b[a-zA-Z]+\b", full_text.lower())

    # Remove common words for keyword extraction
    filtered_words = [
        word for word in words
        if word not in STOP_WORDS and len(word) > 2
    ]

    # Calculate word frequencies
    frequencies = Counter(filtered_words)

    # Retrieve the ten most frequent keywords
    keywords = [
        word for word, count in frequencies.most_common(10)
    ]

    return {
        "page_count": len(reader.pages),
        "word_count": len(words),
        "character_count": len(full_text),
        "unique_word_count": len(set(words)),
        "keywords": keywords,
        "text_preview": full_text[:1000],
    }