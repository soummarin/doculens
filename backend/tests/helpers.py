from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from app.services.classification.language import detect_language
from app.services.classification.rules import Classification, classify
from app.services.extraction.engine import FieldResult, extract_fields
from app.services.extraction.finders import Context
from app.services.layout import DocumentContent
from app.services.pdf_extraction import reader


def read_pdf(source: bytes | Path) -> DocumentContent:
    with TemporaryDirectory() as directory:
        path = Path(directory) / "file.pdf"
        path.write_bytes(source if isinstance(source, bytes) else source.read_bytes())
        content = DocumentContent([reader.read_native_page(path, i) for i in range(reader.page_count(path))])
    content.language = detect_language(content.text)
    return content


def analyse(source: bytes | Path, **context: Any) -> tuple[Classification, dict[str, FieldResult], DocumentContent]:
    content = read_pdf(source)
    kind = classify(content)
    fields = extract_fields(kind.type, Context(content, content.language, **context))
    return kind, {item.name: item for item in fields}, content


def values(fields: dict[str, FieldResult]) -> dict[str, Any]:
    return {name: item.value for name, item in fields.items()}
