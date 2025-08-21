from celery.utils.log import get_task_logger

import constants
from config import settings
from core.db import redis
from core.utils.celery_worker import celery_app

logger = get_task_logger(__name__)


async def revoke_running_task(mail_box_config_id: str) -> None:
    """
    Revokes a running Celery task associated with the given mailbox config ID.
    Handles task termination differently based on the worker pool type:
    - For 'prefork' pool (Unix/Linux): Uses terminate=True for immediate termination
    - For 'solo' pool (Windows/Default): Uses terminate=False for graceful revocation
    """
    running_task_id = await redis.get(mail_box_config_id)
    if running_task_id is not None:
        try:
            if settings.WORKER_POOL == constants.UNIX_WORKER_POOL:
                # For Unix/Linux with prefork pool, use terminate=True
                logger.info(
                    f"Using prefork pool termination for task {running_task_id}"
                )
                celery_app.control.revoke(running_task_id, terminate=True)
            else:
                # For solo pool (Windows/Default), use graceful revocation
                logger.info(
                    f"Using solo pool graceful revocation for task {running_task_id}"
                )
                celery_app.control.revoke(running_task_id, terminate=False)

        except NotImplementedError:
            # Fallback to simple revocation if termination is not supported
            logger.warning(
                f"Termination not supported, using simple revocation for task {running_task_id}"
            )
            celery_app.control.revoke(running_task_id)
        except Exception as e:
            logger.error(f"Error revoking task {running_task_id}: {e}")
        finally:
            # Always clean up the Redis key
            await redis.delete(str(mail_box_config_id))
            logger.info(f"Cleaned up Redis key for task {running_task_id}")


def mask_password(password: str | None) -> str | None:
    """Mask a password string, showing only the last 4 characters."""
    if not password:
        return None
    if len(password) <= 4:
        return "*" * len(password)
    return "*" * (len(password) - 4) + password[-4:]
