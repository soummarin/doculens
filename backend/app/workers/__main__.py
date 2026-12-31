"""Start the worker with ``python -m app.workers``."""

import sys

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.workers.supervisor import Supervisor

if __name__ == "__main__":
    configure_logging(get_settings().log_level)
    sys.exit(Supervisor().run())
