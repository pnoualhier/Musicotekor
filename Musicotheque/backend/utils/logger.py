"""Structured logging setup with rotating XDG log files."""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler

from .paths import get_log_file

_CONFIGURED = False


def configure_logging(level: str = "INFO") -> logging.Logger:
    """Configure root logger for Musicotheque once with console + rotating file handlers."""
    global _CONFIGURED
    root_logger = logging.getLogger("musicotheque")
    resolved_level = getattr(logging, level.upper(), logging.INFO)
    root_logger.setLevel(resolved_level)

    if _CONFIGURED:
        for handler in root_logger.handlers:
            handler.setLevel(resolved_level)
        return root_logger

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(resolved_level)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    try:
        log_path = get_log_file()
        file_handler = RotatingFileHandler(
            log_path,
            maxBytes=5 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        file_handler.setLevel(resolved_level)
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)
    except OSError as exc:
        root_logger.warning("Impossible d'ouvrir le fichier de journalisation : %s", exc)

    root_logger.propagate = False
    _CONFIGURED = True
    return root_logger


def get_logger(name: str) -> logging.Logger:
    """Return a child logger under the musicotheque namespace."""
    return logging.getLogger(f"musicotheque.{name}")
