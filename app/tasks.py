import logging

from app.celery_app import celery_app
from app.database import SessionLocal
from app.models import AccessLog

logger = logging.getLogger(__name__)


@celery_app.task(name="app.tasks.log_access")
def log_access(message: str) -> None:
    db = SessionLocal()
    try:
        db.add(AccessLog(text=message))
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Failed to write access log")
        raise
    finally:
        db.close()
