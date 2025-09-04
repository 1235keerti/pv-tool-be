from fastapi import status
from fastapi.responses import JSONResponse
from fastapi.routing import APIRouter

from core.utils.celery_worker import celery_app

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("/worker/public", include_in_schema=False)
async def worker_health_check():
    """
    Simple health check endpoint for the worker that doesn't require authentication.
    This is used by the worker container's health check.
    """
    try:
        # Use a very short timeout to avoid hanging
        inspect = celery_app.control.inspect(timeout=1.0)

        # Just check ping - the most basic and fastest check
        ping_response = inspect.ping()

        if not ping_response:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"status": "unhealthy", "reason": "No workers responding"},
            )

        # Simple health data with minimal processing
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={"status": "healthy", "workers": list(ping_response.keys())},
        )

    except Exception as e:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "unhealthy", "reason": str(e)},
        )
