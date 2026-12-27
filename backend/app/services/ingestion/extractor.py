"""Text extraction for PDF, DOCX, TXT/MD and web URLs, plus upload validation and SSRF-safe fetching."""

import io
import ipaddress
import socket
import zipfile
from urllib.parse import urljoin, urlsplit, urlunsplit

import docx
import httpx
import pymupdf
from bs4 import BeautifulSoup

from app.core.config import settings

ALLOWED_UPLOAD_EXTENSIONS = {"pdf", "docx", "txt", "md"}
_MAX_REDIRECTS = 3
_FETCH_CONTENT_TYPES = ("text/html", "text/plain", "application/xhtml+xml", "application/pdf", "text/markdown")
_USER_AGENT = "QuickQ-Ingest/1.0"


class UnsafeURLError(ValueError):
    """Raised when a URL is not allowed to be fetched (scheme, private address, etc.)."""


class InvalidUploadError(ValueError):
    """Raised when uploaded bytes do not match an allowed document type."""


# ---------------------------------------------------------------- upload validation

def _looks_like_docx(file_bytes: bytes) -> bool:
    if not file_bytes.startswith(b"PK\x03\x04"):
        return False
    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as archive:
            return "word/document.xml" in archive.namelist()
    except zipfile.BadZipFile:
        return False


def _looks_like_text(file_bytes: bytes) -> bool:
    sample = file_bytes[:8192]
    if b"\x00" in sample:
        return False
    try:
        sample.decode("utf-8")
        return True
    except UnicodeDecodeError as exc:
        # A multi-byte character may be cut at the sample boundary.
        return exc.start >= len(sample) - 4


def detect_file_type(filename: str, file_bytes: bytes) -> str:
    """Validate extension AND magic bytes. Returns the stored file_type ('pdf'|'docx'|'txt'|'md')."""
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension not in ALLOWED_UPLOAD_EXTENSIONS:
        raise InvalidUploadError("Unsupported file type. Allowed: PDF, DOCX, TXT, MD.")
    if not file_bytes:
        raise InvalidUploadError("The uploaded file is empty.")
    content_ok = {
        "pdf": lambda data: data.startswith(b"%PDF-"),
        "docx": _looks_like_docx,
        "txt": _looks_like_text,
        "md": _looks_like_text,
    }[extension](file_bytes)
    if not content_ok:
        raise InvalidUploadError(f"File content does not match the .{extension} extension.")
    return extension


# ---------------------------------------------------------------- SSRF-safe URL fetching

def _is_public_ip(raw_ip: str) -> bool:
    ip = ipaddress.ip_address(raw_ip.split("%", 1)[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast and not ip.is_reserved


def resolve_public_host(url: str) -> tuple[str, str]:
    """Validate scheme/host and resolve DNS. Returns (hostname, a public IP) or raises UnsafeURLError.
    Every resolved address must be public, so a mixed public/private record is rejected."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise UnsafeURLError("Only http and https URLs are allowed")
    if not parts.hostname or parts.username or parts.password:
        raise UnsafeURLError("URL must have a host and no embedded credentials")
    port = parts.port or (443 if parts.scheme == "https" else 80)
    try:
        infos = socket.getaddrinfo(parts.hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise UnsafeURLError("Could not resolve host") from exc
    addresses = {info[4][0] for info in infos}
    if not addresses or not all(_is_public_ip(address) for address in addresses):
        raise UnsafeURLError("URL resolves to a private, loopback or link-local address")
    return parts.hostname, sorted(addresses)[0]


def _pinned_request(client: httpx.Client, url: str) -> httpx.Response:
    """Connect to the vetted IP (prevents DNS rebinding) while keeping Host header and TLS SNI."""
    hostname, ip = resolve_public_host(url)
    parts = urlsplit(url)
    ip_host = f"[{ip}]" if ":" in ip else ip
    netloc = f"{ip_host}:{parts.port}" if parts.port else ip_host
    pinned_url = urlunsplit((parts.scheme, netloc, parts.path or "/", parts.query, ""))
    host_header = parts.netloc.rsplit("@", 1)[-1]
    request = client.build_request(
        "GET",
        pinned_url,
        headers={"Host": host_header, "User-Agent": _USER_AGENT},
        extensions={"sni_hostname": hostname},
    )
    return client.send(request, stream=True)


def _read_limited(response: httpx.Response, max_bytes: int) -> bytes:
    declared = response.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > max_bytes:
        raise ValueError("Remote document is too large")
    body = bytearray()
    for chunk in response.iter_bytes():
        body.extend(chunk)
        if len(body) > max_bytes:
            raise ValueError("Remote document is too large")
    return bytes(body)


def fetch_url(url: str) -> tuple[bytes, str]:
    """GET a public URL with SSRF protection, manual redirect validation, timeout and size cap.
    Returns (body, content_type)."""
    max_bytes = settings.URL_FETCH_MAX_MB * 1024 * 1024
    current = url
    with httpx.Client(timeout=settings.URL_FETCH_TIMEOUT_SECONDS, follow_redirects=False) as client:
        for _ in range(_MAX_REDIRECTS + 1):
            response = _pinned_request(client, current)
            try:
                if response.is_redirect:
                    current = urljoin(current, response.headers.get("location", ""))
                    continue
                response.raise_for_status()
                content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
                if content_type and not content_type.startswith(_FETCH_CONTENT_TYPES):
                    raise ValueError(f"Unsupported remote content type: {content_type}")
                return _read_limited(response, max_bytes), content_type
            finally:
                response.close()
    raise ValueError("Too many redirects")


# ---------------------------------------------------------------- extractors

def extract_pdf_pages(file_bytes: bytes) -> list[tuple[int | None, str]]:
    pages = []
    with pymupdf.open(stream=file_bytes, filetype="pdf") as doc:
        for number, page in enumerate(doc, start=1):
            text = page.get_text().strip()
            if text:
                pages.append((number, text))
    if not pages:
        raise ValueError("Scanned or image-only PDF with no extractable text layer is not supported")
    return pages


def extract_pdf(file_bytes: bytes) -> str:
    return "\n".join(text for _, text in extract_pdf_pages(file_bytes))


def extract_docx(file_bytes: bytes) -> str:
    doc = docx.Document(io.BytesIO(file_bytes))
    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
            if row_text:
                paragraphs.append(row_text)
    return "\n".join(paragraphs).strip()


def extract_txt(file_bytes: bytes) -> str:
    try:
        return file_bytes.decode("utf-8").strip()
    except UnicodeDecodeError:
        return file_bytes.decode("latin-1").strip()


def html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for element in soup(["script", "style", "nav", "footer", "header", "noscript", "svg"]):
        element.decompose()
    lines = (line.strip() for line in soup.get_text(separator="\n").splitlines())
    chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
    return "\n".join(chunk for chunk in chunks if chunk).strip()


def extract_url_pages(url: str) -> list[tuple[int | None, str]]:
    body, content_type = fetch_url(url)
    if content_type == "application/pdf" or body.startswith(b"%PDF-"):
        return extract_pdf_pages(body)
    if content_type in ("text/plain", "text/markdown"):
        return [(None, extract_txt(body))]
    return [(None, html_to_text(body.decode("utf-8", errors="replace")))]


def extract_url(url: str) -> str:
    return "\n".join(text for _, text in extract_url_pages(url))


def extract_pages(source_input: bytes | str, file_type: str) -> list[tuple[int | None, str]]:
    """Like `extract`, but keeps page numbers (PDF) so chunks can cite pages. Non-paged types use None."""
    file_type = file_type.lower()
    if file_type == "url":
        url = source_input.decode("utf-8") if isinstance(source_input, bytes) else source_input
        return extract_url_pages(url)
    if not isinstance(source_input, bytes):
        raise ValueError(f"Unsupported file type or invalid input for type: {file_type}")
    if file_type == "pdf":
        return extract_pdf_pages(source_input)
    if file_type == "docx":
        return [(None, extract_docx(source_input))]
    if file_type in ("txt", "md"):
        return [(None, extract_txt(source_input))]
    raise ValueError(f"Unsupported file type or invalid input for type: {file_type}")


def extract(source_input: bytes | str, file_type: str) -> str:
    return "\n".join(text for _, text in extract_pages(source_input, file_type)).strip()
