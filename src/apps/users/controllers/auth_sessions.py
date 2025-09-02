"""Controller for user."""

import base64
import json
from datetime import datetime
from typing import Annotated

from authlib.integrations.base_client.errors import OAuthError
from fastapi import APIRouter, Depends, Path, Query, Request, status
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.security import HTTPBearer as HttpBearer
from fastapi_pagination import Page, Params
from starlette.responses import JSONResponse, RedirectResponse

from apps.users.models.user import Users
from apps.users.schemas.response import LoginActivityOut
from apps.users.services import MicrosoftSSOService, UserService
from apps.users.utils import current_user
from config import AppEnvironment, settings
from constants.config import MICROSOFT_GENERATE_CODE_SCOPE
from core.auth import refresh
from core.types import Providers
from core.utils import logger
from core.utils.schema import BaseResponse, SuccessResponse
from core.utils.sso_client import SSOOAuthClient

router = APIRouter(prefix="/auth", tags=["Auth & Sessions"])


@router.get(
    "/codes",
    status_code=status.HTTP_200_OK,
    response_description="",
    name="generate code",
    description="endpoint for generate code",
    operation_id="generate-code",
)
async def generate_code(request: Request):
    """
    Open api generate code function
    """

    url = f"{settings.MICROSOFT_GENERATE_CODE_URL}/oauth2/v2.0/authorize?client_id={settings.MICROSOFT_CLIENT_ID}&response_type=code&redirect_uri={settings.GENERATE_CODE_REDIRECT_URL}&response_mode=query&scope={MICROSOFT_GENERATE_CODE_SCOPE}&state=12345&sso_reload=true"
    return {"url": url}


@router.get(
    "/codes/callback",
    status_code=status.HTTP_200_OK,
    name="generate code callback",
    description="callback endpoint for generate code",
    operation_id="generate-code-callback",
)
async def generate_code_callback(request: Request) -> RedirectResponse:
    """
    get details by generate code callback
    """
    code = request.query_params.get("code")
    return RedirectResponse(url=settings.CODE_REDIRECT_URL + f"?code={code}")


@router.post(
    "/tokens/refresh",
    status_code=status.HTTP_200_OK,
    name="Refresh Token",
    description="Refresh Token",
    operation_id="user-refresh-token",
)
async def refresh_token_handler(
    token: Annotated[dict, Depends(refresh)],
    service: Annotated[UserService, Depends()],
    refresh_token: Annotated[
        HTTPAuthorizationCredentials, Depends(HttpBearer(auto_error=False))
    ],
) -> JSONResponse:
    """
    Refresh the admin access token.

    Args:
        token (dict): User information from the admin_refresh dependency.
        service (AuthService): AuthService instance from dependency injection.
        refresh_token (str | None): Refresh token from the "adminRefreshToken" cookie.

    Returns:
        JSONResponse: Response with the new access and refresh tokens.
    """
    response = await service.refresh_token(token, refresh_token.credentials)
    return response


@router.post(
    "/logout",
    status_code=status.HTTP_200_OK,
    name="User Logout",
    description="User logout",
    operation_id="user-logout",
    dependencies=[Depends(current_user)],
)
async def logout(
    request: Request,
    service: Annotated[UserService, Depends()],
    access_token: Annotated[
        HTTPAuthorizationCredentials, Depends(HttpBearer(auto_error=False))
    ],
) -> BaseResponse[SuccessResponse]:
    """
    Logout endpoint.
    :return: Success response.
    """
    await service.logout(access_token.credentials, request)
    return BaseResponse(data=SuccessResponse())


@router.get(
    "/login-activities",
    status_code=status.HTTP_200_OK,
    name="List Login Activities",
    description="List all login activities",
    operation_id="list-login-activities",
    response_model=BaseResponse[list[LoginActivityOut]],
)
async def get_all_login_activities(
    param: Annotated[Params, Depends()],
    user: Annotated[tuple[Users, str], Depends(current_user)],
    service: Annotated[UserService, Depends()],
    start_date: Annotated[datetime, Query(...)],
    end_date: Annotated[datetime, Query(...)],
    user_id: Annotated[str | None, Query()] = None,
    client_id: Annotated[str | None, Query()] = None,
    status: Annotated[str | None, Query()] = None,
    activity: Annotated[str | None, Query()] = None,
) -> BaseResponse[Page[LoginActivityOut]]:
    """
    Get all login activities.
    """
    return BaseResponse(
        data=await service.get_all_login_activities(
            page_param=param,
            start_date=start_date,
            end_date=end_date,
            user_id=user_id,
            client_id=client_id,
            status=status,
            activity=activity,
        )
    )


@router.get(
    "/login-activities/export",
    status_code=status.HTTP_200_OK,
    name="Export Login Activities",
    description="Export all login activities",
    operation_id="export-login-activities",
    dependencies=[Depends(current_user)],
)
async def export_login_activities(
    service: Annotated[UserService, Depends()],
    start_date: Annotated[datetime, Query(...)],
    end_date: Annotated[datetime, Query(...)],
    user_id: Annotated[str | None, Query()] = None,
    client_id: Annotated[str | None, Query()] = None,
    status: Annotated[str | None, Query()] = None,
    activity: Annotated[str | None, Query()] = None,
):
    """
    Get all login activities.
    """
    return await service.export_login_activities(
        start_date=start_date,
        end_date=end_date,
        user_id=user_id,
        client_id=client_id,
        status=status,
        activity=activity,
    )


@router.get(
    "/openid/{provider}/clients/{client_id}/authorize",
    status_code=status.HTTP_200_OK,
    response_description="",
    name="login",
    description="endpoint for login using provider",
    operation_id="sso-login",
)
async def login_by_provider(
    request: Request,
    provider: Annotated[Providers, Path()],
    client_id: Annotated[str, Path()],
) -> RedirectResponse:
    """
    Open api provider login function
    """
    try:
        match provider:
            case Providers.MICROSOFT:
                if settings.ENV == AppEnvironment.LOCAL:
                    redirect_uri = request.url_for(
                        "sso_auth_callback", provider=provider.value
                    )
                else:
                    redirect_uri = f"{settings.SOCIAL_AUTH_REDIRECT_URL}"
                state_payload = {"client_slug": client_id}
                state_details = base64.urlsafe_b64encode(
                    json.dumps(state_payload).encode()
                ).decode()
                return (
                    await SSOOAuthClient(provider.value)
                    .oauth.create_client(provider.value)
                    .authorize_redirect(
                        request, redirect_uri, prompt="login", state=state_details
                    )
                )
            case _:
                return RedirectResponse(url=settings.UI_LOGIN_SCREEN)
    except Exception as e:
        logger.error(f"SSO login error for provider {provider}: {str(e)}")
        return RedirectResponse(url=settings.UI_LOGIN_SCREEN)


@router.get(
    "/{provider}/callback",
    status_code=status.HTTP_200_OK,
    name="sso_auth_callback",
    description="callback endpoint for auth using provider",
    operation_id="sso-auth-callback",
)
async def auth(
    request: Request,
    service: Annotated[MicrosoftSSOService, Depends()],
    provider: Annotated[Providers, Path()],
) -> RedirectResponse:
    """
    get details by provider
    """
    try:
        match provider:
            case Providers.MICROSOFT:
                try:
                    raw_state = request.query_params.get("state")
                    if raw_state:
                        data = json.loads(base64.urlsafe_b64decode(raw_state + "=="))
                        client_slug = data.get("client_slug", None)
                        if not client_slug:
                            logger.info(
                                f"Invalid client in Microsoft callback: {client_slug}"
                            )
                            return RedirectResponse(
                                url=f"{settings.LOGIN_REDIRECT_URL_ERROR}?error=Invalid client in Microsoft callback"
                            )
                    else:
                        logger.info(f"Unexpected error during state: {raw_state}")
                        return RedirectResponse(
                            url=f"{settings.LOGIN_REDIRECT_URL_ERROR}?error=Error in state"
                        )
                    user_data = {}
                    logger.info(f"Request: {request.url}")
                    # Get access token
                    token = (
                        await SSOOAuthClient(provider.value)
                        .oauth.create_client(provider.value)
                        .authorize_access_token(request)
                    )
                    logger.info(f"Token: {token}")
                    if not token:
                        logger.error("Failed to get access token from Microsoft")
                        return RedirectResponse(url=settings.UI_LOGIN_SCREEN)

                    # Get ID token claims
                    user_data.update(
                        await SSOOAuthClient(provider.value)
                        .oauth.create_client(provider.value)
                        .parse_id_token(token, nonce=request.session.get("nonce"))
                    )

                    # Get user info
                    user_data.update(
                        await SSOOAuthClient(provider.value)
                        .oauth.create_client(provider.value)
                        .userinfo(token=token)
                    )
                    logger.info(f"User data: {user_data}")

                    logger.info(
                        f"Successfully got user data from Microsoft: {user_data.get('email')}"
                    )
                    return await service.sso_user(
                        client_slug=client_slug, request=request, **user_data
                    )

                except OAuthError as oauth_error:
                    logger.error(
                        f"OAuth error during Microsoft callback: {str(oauth_error)}"
                    )
                    return RedirectResponse(
                        url=f"{settings.LOGIN_REDIRECT_URL_ERROR}?error=Error in Microsoft callback"
                    )
                except Exception as e:
                    logger.error(
                        f"Unexpected error during Microsoft callback: {str(e)}"
                    )
                    return RedirectResponse(
                        url=f"{settings.LOGIN_REDIRECT_URL_ERROR}?error=Error in Microsoft callback"
                    )
                finally:
                    # Clean up session
                    request.session.clear()

            case _:
                logger.warning(f"Unsupported provider in callback: {provider}")
                return RedirectResponse(
                    url=f"{settings.LOGIN_REDIRECT_URL_ERROR}?error=Unsupported provider in callback"
                )
    except Exception as e:
        logger.error(f"Global error in auth callback: {str(e)}")
        return RedirectResponse(
            url=f"{settings.LOGIN_REDIRECT_URL_ERROR}?error=Global error in auth callback"
        )
