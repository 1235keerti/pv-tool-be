from typing import Annotated

from fastapi import APIRouter, Body, Depends, Path, status
from fastapi_pagination import Page, Params

from apps.mail_box_config.schemas import (
    CreateUpdateMailBoxConfigRequest,
    MailBoxConfigDetailsResponse,
    MailBoxConfigResponse,
    UpdateMailBoxConfigRequest,
)
from apps.mail_box_config.services.mail_box_config import MailBoxService
from apps.users.models.user import Users
from apps.users.utils import current_user
from core.utils import BaseResponse
from core.utils.schema import SuccessResponse

router = APIRouter(prefix="/mailboxes", tags=["Mailboxes"])


@router.post(
    "",
    name="Create mail box config",
    description="Create mail box config",
    status_code=status.HTTP_200_OK,
    operation_id="create-mail-box-config",
)
async def configure_mail_box(
    request: Annotated[CreateUpdateMailBoxConfigRequest, Body()],
    service: Annotated[MailBoxService, Depends()],
    user: Annotated[tuple[Users, str], Depends(current_user)],
) -> BaseResponse[SuccessResponse]:
    """This function configures a new  mail box.
    :param user_id: is of the mail box to be configured
    :param request: CreateUserRequest
    :param service: UserService
    :return: CreateUserResponse
    """
    return BaseResponse(
        data=await service.add_mail_box_config(
            client_id=user.get("client_id"), **request.model_dump()
        )
    )


@router.get(
    "",
    name="Get Mail Box Configurations",
    description="Get mail box configurations",
    operation_id="get-user-configurations",
    status_code=status.HTTP_200_OK,
)
async def get_mail_box_config_list(
    page_params: Annotated[Params, Depends()],
    service: Annotated[MailBoxService, Depends()],
    user: Annotated[tuple[Users, str], Depends(current_user)],
) -> BaseResponse[Page[MailBoxConfigResponse]]:
    """This function retrieves all mail boxes.
    :param mail_box_id:
    :param service: UserService
    :return: CreateUserResponse
    """
    return BaseResponse(
        data=await service.get_mail_box_config_list(
            client_id=user.get("client_id"), page_params=page_params
        )
    )


@router.put(
    "/{mailbox_id}",
    name="Update Mail Box Configurations",
    description="Update mail box configurations",
    operation_id="update-user-configurations",
    status_code=status.HTTP_200_OK,
)
async def update_mail_box_configurations(
    mailbox_id: Annotated[str, Path()],
    request: Annotated[UpdateMailBoxConfigRequest, Body()],
    service: Annotated[MailBoxService, Depends()],
    user: Annotated[tuple[Users, str], Depends(current_user)],
) -> BaseResponse[SuccessResponse]:
    """This function updates a user configuration.
    :param mail_box_config_id: is of the mail box configuration to be updated
    :param request: CreateUserRequest
    :param service: UserService
    :return: CreateUserResponse
    """
    return BaseResponse(
        data=await service.update_mail_box_config(
            client_id=user.get("client_id"),
            mail_box_config_id=mailbox_id,
            **request.model_dump()
        )
    )


@router.get(
    "/{mailbox_id}",
    name="Get Mail Box Configurations By Id",
    description="Get mail box configurations by id",
    operation_id="get-mail-box-configurations-by-id",
    status_code=status.HTTP_200_OK,
)
async def get_mail_box_configurations_by_id(
    service: Annotated[MailBoxService, Depends()],
    mailbox_id: Annotated[str, Path()],
    user: Annotated[tuple[Users, str], Depends(current_user)],
) -> BaseResponse[MailBoxConfigDetailsResponse]:
    """This function retrieves a mail box configuration by id.
    :param mail_box_config_id: is of the mail box configuration to be retrieved
    :param service: UserService
    :return: MailBoxConfigResponse
    """
    return BaseResponse(
        data=await service.get_mail_box_config(
            mail_box_config_id=mailbox_id, client_id=user.get("client_id")
        )
    )


@router.put(
    "/{mailbox_id}/status",
    name="Update Mail Box Configurations Status",
    description="Update mail box configurations status",
    operation_id="update-mail-box-configurations-status",
    status_code=status.HTTP_200_OK,
)
async def update_mail_box_configurations_status(
    mailbox_id: Annotated[str, Path()],
    service: Annotated[MailBoxService, Depends()],
    user: Annotated[tuple[Users, str], Depends(current_user)],
) -> BaseResponse[SuccessResponse]:
    """This function updates a user configuration.
    :param mail_box_config_id: is of the mail box configuration to be updated
    :param service: UserService
    :return: CreateUserResponse
    """
    return BaseResponse(
        data=await service.update_mail_box_config_status(
            client_id=user.get("client_id"), mail_box_config_id=mailbox_id
        )
    )
