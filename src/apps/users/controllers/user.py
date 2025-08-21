"""Controller for user."""

from datetime import datetime
import logging
from datetime import datetime
from typing import Annotated

from authlib.integrations.base_client.errors import OAuthError
from fastapi import APIRouter, Body, Depends, Path, Query, Request, status
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.security import HTTPBearer as HttpBearer
from fastapi.responses import StreamingResponse
from fastapi_pagination import Page, Params
from sqlalchemy.future import select
from starlette.responses import JSONResponse, RedirectResponse

from apps.users.constants import UserSortBy
from apps.users.models.user import Users
from apps.clients.models.clients import Clients
from apps.roles.models.roles import Roles
from apps.users.schemas.request import (
    AssignUserClientsRequest,
    CreateUserRequest,
    UpdateUserRequest,
)
from apps.users.schemas.response import (
    AssignUserClientsResponse,
    CreateUserResponse,
    ListUserResponse,
    LoginActivityOut,
    UpdateUserResponse,
    UserSelfResponse,
    UserStatusResponse,
)
from apps.users.services import MicrosoftSSOService, UserService
from apps.users.utils import current_user, permission_required
from config import AppEnvironment, settings
from constants.config import MICROSOFT_GENERATE_CODE_SCOPE
from constants import DATETIME_FILENAME
from constants.messages import STATUS_CHANGED_REASON
from core.auth import refresh
from core.types import Providers
from core.utils.schema import BaseResponse, SuccessResponse
from core.utils.sso_client import SSOOAuthClient
from apps.system_audit_trial.constants import AuditLogModule
from apps.system_audit_trial.services import SystemAuditTrialService
from core.db import async_session

router = APIRouter(prefix="/users", tags=["User"])

logger = logging.getLogger(__name__)


@router.get(
    "/openid/login/{provider}/{client_id}",
    status_code=status.HTTP_200_OK,
    response_description="",
    name="login",
    description="endpoint for login using provider",
    operation_id="sso_login",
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
                    redirect_uri = f"{settings.SOCIAL_AUTH_REDIRECT_URL}/{settings.SOCIAL_AUTH_ENDPOINT}/sso/{provider}"
                redirect_uri = f"{redirect_uri}?client_slug={client_id}"
                return (
                    await SSOOAuthClient(provider.value)
                    .oauth.create_client(provider.value)
                    .authorize_redirect(request, redirect_uri)
                )
            case _:
                return RedirectResponse(url=settings.UI_LOGIN_SCREEN)
    except Exception as e:
        logger.error(f"SSO login error for provider {provider}: {str(e)}")
        return RedirectResponse(url=settings.UI_LOGIN_SCREEN)


@router.get(
    "/sso/{provider}",
    status_code=status.HTTP_200_OK,
    name="sso_auth_callback",
    description="callback endpoint for auth using provider",
    operation_id="sso_auth_callback",
)
async def auth(
    request: Request,
    client_slug: Annotated[str, Query()],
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
                    user_data = {}
                    # Get access token
                    token = (
                        await SSOOAuthClient(provider.value)
                        .oauth.create_client(provider.value)
                        .authorize_access_token(request)
                    )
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


@router.get(
    "/auth/generate-code",
    status_code=status.HTTP_200_OK,
    response_description="",
    name="generate code",
    description="endpoint for generate code",
    operation_id="generate_code",
)
async def generate_code(request: Request):
    """
    Open api generate code function
    """

    url = f"{settings.MICROSOFT_BASE_URL}/common/oauth2/v2.0/authorize?client_id={settings.MICROSOFT_CLIENT_ID}&response_type=code&redirect_uri={settings.GENERATE_CODE_REDIRECT_URL}&response_mode=query&scope={MICROSOFT_GENERATE_CODE_SCOPE}&state=12345&sso_reload=true"
    return {"url": url}


@router.get(
    "/auth/generate-code/callback",
    status_code=status.HTTP_200_OK,
    name="generate code callback",
    description="callback endpoint for generate code",
    operation_id="generate_code_callback",
)
async def generate_code_callback(request: Request) -> RedirectResponse:
    """
    get details by generate code callback
    """
    code = request.query_params.get("code")
    return RedirectResponse(url=settings.CODE_REDIRECT_URL + f"?code={code}")


@router.get(
    "/self", status_code=status.HTTP_200_OK, name="Get Self", operation_id="get-Self"
)
async def get_self(
    user: Annotated[tuple[Users, str], Depends(current_user)],
    service: Annotated[UserService, Depends()],
) -> BaseResponse[UserSelfResponse]:
    """
    Retrieves the profile information of the currently authenticated user.

    Args:
        - client_slug (str): The client slug means client_id or name. This is required.

    Returns:
        - BaseResponse[UserSelfResponse]: A response containing
        the user's profile information.

    Raises:
        - UserNotFoundError: If no user with the provided username is found.

    """

    return BaseResponse(
        data=await service.get_self(
            client_id=user.get("client_id"), user_id=user.get("user").id
        )
    )


@router.post(
    "/refresh",
    status_code=status.HTTP_200_OK,
    name="Refresh Token",
    description="Refresh Token",
    operation_id="user_refresh_token",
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
    operation_id="User_logout",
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


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    name="Create User",
    operation_id="create-user",
    dependencies=[Depends(permission_required(["user"], ["user-management"]))],
)
async def create_user(
    request: Request,
    body: Annotated[CreateUserRequest, Body()],
    service: Annotated[UserService, Depends()],
    user: Annotated[tuple[Users, str], Depends(current_user)],
    audit_service: Annotated[SystemAuditTrialService, Depends()],
) -> BaseResponse[CreateUserResponse]:
    """
    Creates a new user with basic information.

    Args:
        - first_name (str): The user's first name.
        - last_name (str): The user's last name.
        - phone (str): The user's phone number.
        - email (str): The user's email address.

    Returns:
        - BaseResponse[CreateUserResponse]: A response containing the created user's basic information.

    Raises:
        - PhoneAlreadyExistsError: If the provided phone number already exists.
        - EmailAlreadyExistsError: If the provided email address already exists.

    """

    result = await service.create_user(
        **body.model_dump(), user_id=user.get("user").id
    )

    # Create audit trail for user creation (with error handling)
    try:
        await audit_service.create_audit_trail(
            request=request,
            from_user_id=user.get("user").id,
            to_user_id=result.id,
            module_name=AuditLogModule.USERS,
            old_data=None,
            new_data=body.model_dump(),
            reason="",
            record_name=f"{body.first_name} {body.last_name}"
        )
    except Exception as e:
        # Log the audit trail error but don't fail the main operation
        logger.error(f"Failed to create audit trail for user creation: {str(e)}")

    return BaseResponse(data=result)


@router.put(
    "/{user_id}",
    status_code=status.HTTP_200_OK,
    name="Update user",
    operation_id="update-user",
    dependencies=[Depends(permission_required(["user"], ["user-management"]))],
)
async def update_user(
    request: Request,
    user: Annotated[tuple[Users, str], Depends(current_user)],
    body: Annotated[UpdateUserRequest, Body()],
    user_id: Annotated[str, Path()],
    service: Annotated[UserService, Depends()],
    audit_service: Annotated[SystemAuditTrialService, Depends()],
) -> BaseResponse[UpdateUserResponse]:
    """
    Updates the information of a specific user by their ID.

    Args:
      - user_id (str): The unique identifier of the user to retrieve.
      - first_name (str | None): The user's first name.
      - last_name (str | None): The user's last name.
      - phone (str | None): The user's phone number.
      - email (str | None): The user's email address.
      - reason (str): The reason for the update (required).

    Returns:
      - BaseResponse[UpdateUserResponse]: A response containing the updated user data.

    Raises:
      - UserNotFoundError: If no user with the provided ID is found.
      - PhoneAlreadyExistsError: If the provided phone number already exists.
      - EmailAlreadyExistsError: If the provided email address already exists.

    """

    # Get existing user data for audit comparison
    existing_user = await service.get_user_by_id(
        client_id=user.get("client_id"), user_id=user_id
    )
    old_data = {
        "first_name": existing_user.first_name,
        "last_name": existing_user.last_name,
        "phone": existing_user.phone,
        "email": existing_user.email,
    }

    result = await service.update_user(
        user_id=user_id, **body.model_dump(), current_user_id=user.get("user").id
    )

    # Create audit trail for user update (with error handling)
    try:
        await audit_service.create_audit_trail(
            request=request,
            from_user_id=user.get("user").id,
            to_user_id=result.id,
            module_name=AuditLogModule.USERS,
            old_data=old_data,
            new_data=body.model_dump(),
            reason=body.reason,
            record_name=f"{body.first_name or existing_user.first_name} {body.last_name or existing_user.last_name}"
        )
    except Exception as e:
        # Log the audit trail error but don't fail the main operation
        logger.error(f"Failed to create audit trail for user update: {str(e)}")

    return BaseResponse(data=result)


@router.put(
    "/{user_id}/assign-clients",
    status_code=status.HTTP_200_OK,
    name="Assign clients to user",
    operation_id="assign-user-clients",
    dependencies=[Depends(permission_required(["user"], ["user-management"]))],
)
async def assign_user_clients(
    request: Request,
    user: Annotated[tuple[Users, str], Depends(current_user)],
    body: Annotated[AssignUserClientsRequest, Body()],
    user_id: Annotated[str, Path()],
    service: Annotated[UserService, Depends()],
    audit_service: Annotated[SystemAuditTrialService, Depends()],
) -> BaseResponse[AssignUserClientsResponse]:
    """
    Assigns clients, roles, and user types to a user.

    Args:
        - user_id (str): The ID of the user to assign clients to.
        - assignments (list[UserClientAssignment]): List of client assignments with role and user type.

    Returns:
        - BaseResponse[AssignUserClientsResponse]: A response containing the assignment results.

    Raises:
        - UserNotFoundError: If no user with the provided ID is found.
        - RoleNotFoundError: If any of the provided role IDs do not exist.


    """

    # Get existing user data for audit comparison
    existing_user = await service.get_user_by_id(
        client_id=user.get("client_id"), user_id=user_id
    )
    
    # Build old_data with existing assignments
    old_data = {"assignments": []}
    if existing_user.assigns:
        for assign in existing_user.assigns:
            if assign.role and assign.client:
                old_data["assignments"].append({
                    "client_name": assign.client.name,
                    "role_name": assign.role.name
                })

    result = await service.assign_user_clients(
        user_id=user_id,
        assignments=body.assignments,
        current_user_id=user.get("user").id,
    )

    # Build new_data with updated assignments
    new_data = {"assignments": []}
    
    for assignment in body.assignments:
        async with async_session() as session:
            client_stmt = select(Clients).where(Clients.id == assignment.client_id)
            client_result = await session.execute(client_stmt)
            client = client_result.scalars().first().name
            
            role_stmt = select(Roles).where(Roles.id == assignment.role_id)
            role_result = await session.execute(role_stmt)
            role = role_result.scalars().first().name
            
            new_data["assignments"].append({
                "client_name": client,
                "role_name": role
            })

    # Create audit trail for user client assignment (with error handling)
    try:
        await audit_service.create_audit_trail(
            request=request,
            from_user_id=user.get("user").id,
            to_user_id=user_id,
            module_name=AuditLogModule.USERS,
            old_data=old_data,
            new_data=new_data,
            reason="Client assignments updated",
            record_name=f"{existing_user.first_name} {existing_user.last_name}"
        )
    except Exception as e:
        # Log the audit trail error but don't fail the main operation
        logger.error(f"Failed to create audit trail for user client assignment: {str(e)}")

    return BaseResponse(data=result)


@router.patch(
    "/{user_id}/status",
    name="Make user active/Inactive",
    operation_id="change-user-status",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(permission_required(["user"], ["user-management"]))],
)
async def change_user_status(
    request: Request,
    user: Annotated[tuple[Users, str], Depends(current_user)],
    user_id: Annotated[str, Path()],
    service: Annotated[UserService, Depends()],
    audit_service: Annotated[SystemAuditTrialService, Depends()],
) -> BaseResponse[UserStatusResponse]:
    """
    Toggles the active status of a user by their ID.

    Args:
        - user_id (str): The ID of the user whose status is to be changed.

    Returns:
        - BaseResponse[UserStatusResponse]: A response indicating
        the user's updated status.

    Raises:
        - UserNotFoundError: If no user with the provided username is found.

    """

    # Get existing user data for audit comparison
    existing_user = await service.get_user_by_id(
        client_id=user.get("client_id"), user_id=user_id
    )
    old_data = {
        "is_active": existing_user.is_active
    }

    result = await service.change_user_status(user_id=user_id, current_user_id=user.get("user").id)

    # Create audit trail for user status change (with error handling)
    try:
        await audit_service.create_audit_trail(
            request=request,
            from_user_id=user.get("user").id,
            to_user_id=user_id,
            module_name=AuditLogModule.USERS,
            old_data=old_data,
            new_data={"is_active": not old_data.get("is_active", False), "reason": STATUS_CHANGED_REASON},
            reason=STATUS_CHANGED_REASON,
            record_name=f"{existing_user.first_name} {existing_user.last_name}"
        )
    except Exception as e:
        # Log the audit trail error but don't fail the main operation
        logger.error(f"Failed to create audit trail for user status change: {str(e)}")

    return BaseResponse(data=result)


@router.get(
    "",
    status_code=status.HTTP_200_OK,
    name="Get all users",
    operation_id="get-all-users",
    dependencies=[Depends(permission_required(["user"], ["user-management"]))],
)
async def get_all_users(
    param: Annotated[Params, Depends()],
    service: Annotated[UserService, Depends()],
    user: Annotated[tuple[Users, str], Depends(current_user)],
    user_ids: Annotated[list[str] | None, Query()] = None,
    search: Annotated[str | None, Query()] = None,
    role: Annotated[str | None, Query()] = None,
    client: Annotated[str | None, Query()] = None,
    is_active: Annotated[bool | None, Query()] = None,
    sortby: Annotated[UserSortBy | None, Query()] = None,
) -> BaseResponse[Page[ListUserResponse]]:
    """
    Retrieves a paginated list of users with optional filtering and sorting.

    Args:
      - client_slug (str): The client slug means client_id or name. This is required.
      - param (Params): Pagination parameters including page number and size.
      - user_ids (list[str] | None): Optional list of user IDs to filter.
      - username (str | None): Optional filter by username.
      - email (str | None): Optional filter by email address.
      - phone (str | None): Optional filter by phone number.
      - role (str | None): Optional filter by user role.
      - type_name (str | None): Optional filter by user type.
      - sub_type (str | None): Optional filter by user sub_type.
      - is_active (bool | None): Optional filter by active status.
      - sortby (UserSortBy | None): Optional sorting field and direction.

    Returns:
      - BaseResponse[Page[ListUserResponse]]: A paginated response containing
        a list of users matching the provided criteria.

    Raises:
      - UserNotFoundError: If no user with the provided username is found.

    """

    return BaseResponse(
        data=await service.get_all_users(
            client_id=user.get("client_id"),
            page_param=param,
            user=user.get("user").id,
            user_ids=user_ids,
            search=search,
            role_slug=role,
            client_slug=client,
            is_active=is_active,
            sortby=sortby,
        )
    )


@router.get(
    "/{user_id}",
    status_code=status.HTTP_200_OK,
    name="Get user by id",
    operation_id="get-user-by-id",
    dependencies=[Depends(permission_required(["user"], ["user-management"]))],
)
async def get_user_by_id(
    user: Annotated[tuple[Users, str], Depends(current_user)],
    user_id: Annotated[str, Path()],
    service: Annotated[UserService, Depends()],
) -> BaseResponse[ListUserResponse]:
    """
    Retrieves detailed information about a specific user by their ID.

    Args:
      - client_slug (str): The client slug means client_id or name. This is required.
      - user_id (str): The unique identifier of the user to retrieve.

    Returns:
      - BaseResponse[ListUserResponse]: A response containing the user's information.

    Raises:
      - UserNotFoundError: If no user with the provided username is found.

    """

    return BaseResponse(
        data=await service.get_user_by_id(
            client_id=user.get("client_id"), user_id=user_id
        )
    )


@router.get(
    "/users/export",
    status_code=status.HTTP_200_OK,
    name="Export users",
    operation_id="export-users",
    dependencies=[Depends(permission_required(["user"], ["user-management"]))],
)
async def export_users(
    service: Annotated[UserService, Depends()],
    user: Annotated[tuple[Users, str], Depends(current_user)],
    user_ids: Annotated[list[str] | None, Query()] = None,
    search: Annotated[str | None, Query()] = None,
    role: Annotated[str | None, Query()] = None,
    client: Annotated[str | None, Query()] = None,
    is_active: Annotated[bool | None, Query()] = None,
    sortby: Annotated[UserSortBy | None, Query()] = None,
) -> StreamingResponse:
    """
    Export users to PDF format with optional filters.
    
    This endpoint exports users to a PDF file, supporting the same filters as the GET endpoint.
    Each page of the PDF contains details of users with all fields.
    
    Args:
        user_ids: Filter by user IDs
        search: Filter by search query
        role: Filter by role
        client: Filter by client
        is_active: Filter by active status
        sortby: Sort by field and direction
        
    Returns:
        PDF file as streaming response
        
    Example:
    GET /users/export?search=John&role=Admin&client=Client1&is_active=true&sortby=name_asc
    """
    
    # Export users to PDF
    pdf_bytes = await service.export_users(
        user_ids=user_ids,
        search=search,
        role=role,
        client=client,
        is_active=is_active,
        sortby=sortby
    )
    
    # Create filename with timestamp
    timestamp = datetime.now().strftime(DATETIME_FILENAME)
    filename = f"users_{timestamp}.pdf"
    
    # Return PDF as streaming response
    return StreamingResponse(
        iter([pdf_bytes]),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename={filename}",
            "Content-Length": str(len(pdf_bytes))
        }
    )