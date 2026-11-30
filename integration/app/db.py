"""Integrationens egen databas."""

import logging
import time

from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from . import config

log = logging.getLogger("db")

engine = create_engine(config.DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def create_tables(wait_seconds: int = 60) -> None:
    """Skapar tabellerna. Väntar upp till wait_seconds på att databasen ska bli redo,
    eftersom alla containrar startar samtidigt när Docker startar."""
    from . import models  # noqa: F401  (registrerar tabellerna)

    deadline = time.monotonic() + wait_seconds
    while True:
        try:
            Base.metadata.create_all(engine)
            return
        except OperationalError:
            if time.monotonic() > deadline:
                raise
            log.warning("Databasen är inte redo än, försöker igen om 2 sekunder")
            time.sleep(2)
