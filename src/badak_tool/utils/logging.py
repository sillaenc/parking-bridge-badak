"""Logging utilities."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from loguru import logger


def configure_logging(log_dir: Optional[Path] = None) -> None:
    """Configure loguru sinks for console and optional file output."""

    logger.remove()
    logger.add(sys.stderr, format="<level>{message}</level>")

    if log_dir:
        log_dir.mkdir(parents=True, exist_ok=True)
        logger.add(
            log_dir / "badak.log",
            rotation="10 MB",
            retention="30 days",
            encoding="utf-8",
            enqueue=True,
        )
