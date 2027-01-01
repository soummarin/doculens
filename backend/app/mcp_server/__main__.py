"""``python -m app.mcp_server``: answer an assistant over standard input and output. Opens no port."""

import sys
from pathlib import Path

from sqlalchemy import make_url

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.mcp_server.server import build_server


def main() -> int:
    settings = get_settings()
    # Standard output belongs to the protocol. Everything else goes to standard error.
    configure_logging(settings.log_level)
    url = make_url(settings.sqlalchemy_url)
    if url.get_backend_name() == "sqlite" and not Path(url.database or "").is_file():
        print("There is no DocuLens workspace yet. Run ./doculens setup and add documents first.", file=sys.stderr)
        return 1
    build_server().run(transport="stdio")
    return 0


if __name__ == "__main__":
    sys.exit(main())
