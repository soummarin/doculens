"""Headers for sending files back safely."""

import re
import unicodedata
from urllib.parse import quote


def attachment(filename: str, *, inline: bool = False) -> dict[str, str]:
    plain = unicodedata.normalize("NFKD", filename).encode("ascii", "ignore").decode()
    plain = re.sub(r'["\\\r\n;]', "", plain).strip() or "document"
    return {
        "Content-Disposition": f"{'inline' if inline else 'attachment'}; filename=\"{plain}\"; filename*=UTF-8''{quote(filename)}",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; sandbox",
        "Cache-Control": "private, no-store",
    }
