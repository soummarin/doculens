"""Process-level configuration, read once from the environment.

These are deployment settings (paths, ports, hard limits). Preferences a user
changes in the interface live in the database: see ``services/preferences.py``.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.security import require_loopback_url

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DOCULENS_",
        env_file=PROJECT_ROOT / ".env",
        extra="ignore",
    )

    environment: Literal["development", "production", "test"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    data_dir: Path = PROJECT_ROOT / "data"
    database_url: str | None = None

    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    allowed_hosts: list[str] = ["localhost", "127.0.0.1"]
    frontend_dist: Path = PROJECT_ROOT / "frontend" / "dist"

    hard_max_upload_mb: int = Field(100, ge=1, le=1000)
    hard_max_pages: int = Field(300, ge=1, le=2000)
    max_image_megapixels: int = Field(80, ge=1, le=400)

    tesseract_cmd: str | None = None
    tessdata_dir: Path | None = None
    ocr_dpi: int = Field(300, ge=100, le=600)
    ocr_timeout_seconds: int = Field(120, ge=5)
    # "auto" uses the optional photo reader when it is installed. See ./doculens ocr-setup --photos.
    photo_ocr: Literal["auto", "off"] = "auto"
    # Pictures are reduced to this length for finding text. Reading uses the full picture.
    photo_ocr_side: int = Field(1600, ge=640, le=4000)

    ollama_url: str = "http://127.0.0.1:11434"
    ollama_timeout_seconds: int = Field(120, ge=5)

    worker_poll_seconds: float = Field(1.0, gt=0)
    worker_heartbeat_seconds: float = Field(5.0, gt=0)
    worker_stale_seconds: int = Field(45, ge=5)
    max_recoveries: int = Field(2, ge=0)
    # A worker that gets no further with a document for this long is replaced. One page may need three OCR runs.
    worker_stuck_seconds: int = Field(600, ge=10)

    # What ./doculens mcp shows to an assistant: approved documents, and with this also those nobody has checked yet.
    mcp_include_unreviewed: bool = False

    samples_dir: Path = PROJECT_ROOT / "samples" / "documents"

    @field_validator("data_dir", "samples_dir", "frontend_dist", mode="after")
    @classmethod
    def _anchor_relative_paths(cls, value: Path) -> Path:
        return value if value.is_absolute() else (PROJECT_ROOT / value).resolve()

    @field_validator("ollama_url", mode="after")
    @classmethod
    def _ollama_must_be_local(cls, value: str) -> str:
        return require_loopback_url(value)

    @property
    def sqlalchemy_url(self) -> str:
        return self.database_url or f"sqlite:///{self.data_dir / 'doculens.db'}"

    @property
    def files_dir(self) -> Path:
        return self.data_dir / "files"

    @property
    def derived_dir(self) -> Path:
        return self.data_dir / "derived"

    def ensure_directories(self) -> None:
        for path in (self.data_dir, self.files_dir, self.derived_dir):
            path.mkdir(parents=True, exist_ok=True, mode=0o700)


@lru_cache
def get_settings() -> Settings:
    return Settings()
