"""Validation for authentication inputs and uploaded files."""
import io
import re
from zipfile import BadZipFile, ZipFile

from PIL import Image, UnidentifiedImageError


def valid_credentials(email, password):
    return (
        isinstance(email, str)
        and len(email.strip()) <= 254
        and re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email.strip()) is not None
        and isinstance(password, str)
        and 8 <= len(password) <= 128
    )


def verified_image(upload, suffix):
    """Decode and re-encode images so only image pixels reach public storage."""
    expected = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}
    if suffix not in expected:
        return None
    try:
        with Image.open(upload.stream) as image:
            if image.format != expected[suffix] or image.width * image.height > 12_000_000:
                return None
            mode = "RGBA" if suffix in (".png", ".webp") else "RGB"
            clean = Image.frombytes(mode, image.size, image.convert(mode).tobytes())
            output = io.BytesIO()
            clean.save(output, format=expected[suffix])
            return output.getvalue()
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError):
        return None


def valid_attachment(upload, suffix):
    """Check file format before storing a download. This is not malware scanning."""
    stream = upload.stream
    try:
        prefix = stream.read(16)
        stream.seek(0)
        if suffix == ".pdf":
            return prefix.startswith(b"%PDF-")
        if suffix in {".doc", ".xls", ".ppt"}:
            return prefix.startswith(bytes.fromhex("d0cf11e0a1b11ae1"))
        if suffix in {".docx", ".xlsx", ".pptx", ".zip"}:
            with ZipFile(stream) as archive:
                if len(archive.infolist()) > 5000:
                    return False
                if suffix == ".zip":
                    return True
                directory = {".docx": "word", ".xlsx": "xl", ".pptx": "ppt"}[suffix]
                names = archive.namelist()
                return "[Content_Types].xml" in names and any(name.startswith(directory + "/") for name in names)
        if suffix == ".txt":
            text = stream.read().decode("utf-8")
            return bool(text) and "\x00" not in text
        return verified_image(upload, suffix) is not None
    except (OSError, BadZipFile, UnicodeError):
        return False
    finally:
        stream.seek(0)
