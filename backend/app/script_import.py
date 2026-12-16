"""Bounded, local parsing of narration documents; no AI request is involved."""

import io
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

MAX_SCRIPT_BYTES = 2 * 1024 * 1024
MAX_SCRIPT_CHARACTERS = 12000
WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def import_script(filename: str, data: bytes) -> dict:
    name = Path(filename.replace("\\", "/")).name
    extension = Path(name).suffix.lower()
    if extension not in {".txt", ".docx"}:
        raise ValueError("Import a .txt or .docx narration script.")
    if not data or len(data) > MAX_SCRIPT_BYTES:
        raise ValueError("The script file must be nonempty and no larger than 2 MB.")
    if extension == ".txt":
        try:
            if data.startswith((b"\xff\xfe", b"\xfe\xff")):
                text = data.decode("utf-16")
            else:
                try:
                    text = data.decode("utf-8-sig")
                except UnicodeDecodeError:
                    text = data.decode("cp1250")
        except UnicodeError as error:
            raise ValueError("The text encoding is unreadable. Save the script as UTF-8 and retry.") from error
    else:
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                info = archive.getinfo("word/document.xml")
                if info.file_size > MAX_SCRIPT_BYTES or info.flag_bits & 1:
                    raise ValueError("The Word document is too large or encrypted.")
                with archive.open(info) as source:
                    xml = source.read(MAX_SCRIPT_BYTES + 1)
                if len(xml) > MAX_SCRIPT_BYTES or re.search(br"<!\s*(DOCTYPE|ENTITY)\b", xml, re.I):
                    raise ValueError("The Word document contains unsupported XML content.")
                document = ElementTree.fromstring(xml)
                paragraphs = []
                for paragraph in document.iter(WORD + "p"):
                    parts = []
                    for node in paragraph.iter():
                        if node.tag == WORD + "t":
                            parts.append(node.text or "")
                        elif node.tag in {WORD + "br", WORD + "cr"}:
                            parts.append("\n")
                        elif node.tag == WORD + "tab":
                            parts.append("\t")
                    if value := "".join(parts).strip():
                        paragraphs.append(value)
                text = "\n\n".join(paragraphs)
        except (zipfile.BadZipFile, KeyError, ElementTree.ParseError, RuntimeError, NotImplementedError) as error:
            raise ValueError("This is not a readable Word .docx document. Export it as .txt and retry.") from error
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if any(ord(character) < 32 and character not in "\n\t" for character in text):
        raise ValueError("The script contains binary or unsupported control characters.")
    if not text:
        raise ValueError("The document contains no narration text.")
    if len(text) > MAX_SCRIPT_CHARACTERS:
        raise ValueError("The script exceeds 12,000 characters. Shorten it before importing.")
    return {"name": name[:180], "script": text, "words": len(text.split())}
