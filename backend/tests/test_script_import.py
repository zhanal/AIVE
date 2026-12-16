import io
import zipfile

import pytest

from app.script_import import import_script, MAX_SCRIPT_BYTES


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16", "cp1250"])
def test_polish_text_and_paragraphs(encoding):
    text = "Zażółć gęślą jaźń.\r\n\r\nDruga scena."
    result = import_script("C:\\scripts\\essay.TXT", text.encode(encoding))
    assert result == {"name": "essay.TXT", "script": text.replace("\r\n", "\n"), "words": 5}


def document(xml):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", xml)
    return data.getvalue()


def test_word_paragraphs_formatting_and_breaks():
    xml = '''<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>
    <w:p><w:r><w:t>Mikołaj </w:t></w:r><w:r><w:t>Kopernik.</w:t><w:br/><w:t>Astronom.</w:t></w:r></w:p>
    <w:p><w:r><w:t>Druga scena.</w:t></w:r></w:p></w:body></w:document>'''
    assert import_script("essay.docx", document(xml))["script"] == "Mikołaj Kopernik.\nAstronom.\n\nDruga scena."


@pytest.mark.parametrize("name,data", [
    ("essay.pdf", b"anything"), ("essay.txt", b""), ("essay.txt", b"\x00binary"),
    ("essay.txt", b"x" * (MAX_SCRIPT_BYTES + 1)), ("essay.txt", b"x" * 12001),
    ("essay.docx", b"invalid zip"), ("essay.docx", document(b"<broken>")),
    ("essay.docx", document(b'<!DOCTYPE x [<!ENTITY x "a">]><x/>')),
    ("essay.docx", document(b"x" * (MAX_SCRIPT_BYTES + 1))),
])
def test_unreadable_or_oversized_documents_rejected(name, data):
    with pytest.raises(ValueError):
        import_script(name, data)
