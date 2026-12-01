"""Account endpoints (/users)."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi_rfc9457 import InternalServerError
from fastapi_rfc9457.builtins import ValidationProblem
from fastapi_rfc9457.server import problems

from yagsvc.account.errors import UserNotFound
from yagsvc.account.repository import OAuthRepository, UserRepository
from yagsvc.account.schemas import OAuthSignIn, UserPatch, UserRead, UserUpdate
from yagsvc.account.service import OAuthService, UserService
from yagsvc.api.dependencies import SessionDep

router = APIRouter(prefix="/users")


def get_user_service(session: SessionDep) -> UserService:
    return UserService(UserRepository(session))


UserServiceDep = Annotated[UserService, Depends(get_user_service)]


def get_oauth_service(session: SessionDep) -> OAuthService:
    return OAuthService(OAuthRepository(session))


OAuthServiceDep = Annotated[OAuthService, Depends(get_oauth_service)]


@router.get(
    "/{user_id}",
    status_code=status.HTTP_200_OK,
    operation_id="get_user",
    summary="Retrieve a user by identifier",
    responses=problems(UserNotFound, ValidationProblem, InternalServerError),
)
def get_user(user_id: int, service: UserServiceDep) -> UserRead:
    """Return the user identified by ``user_id``."""
    return service.get_user(user_id)


@router.put(
    "/{user_id}",
    status_code=status.HTTP_200_OK,
    operation_id="replace_user",
    summary="Replace a user in full",
    responses=problems(UserNotFound, ValidationProblem, InternalServerError),
)
def replace_user(user_id: int, payload: UserUpdate, service: UserServiceDep) -> UserRead:
    """Replace every mutable field of ``user_id`` with the request body."""
    return service.replace_user(user_id, payload)


@router.patch(
    "/{user_id}",
    status_code=status.HTTP_200_OK,
    operation_id="patch_user",
    summary="Partially update a user",
    responses=problems(UserNotFound, ValidationProblem, InternalServerError),
)
def patch_user(user_id: int, payload: UserPatch, service: UserServiceDep) -> UserRead:
    """Apply only the fields present in the request body to ``user_id``."""
    return service.patch_user(user_id, payload)


@router.post(
    "/oauth/sign_in",
    status_code=status.HTTP_200_OK,
    operation_id="oauth_sign_in",
    summary="Sign in a user through an OAuth provider",
    responses=problems(ValidationProblem, InternalServerError),
)
def oauth_sign_in(payload: OAuthSignIn, service: OAuthServiceDep) -> UserRead:
    """Return the user bound to the ``provider``/``provider_user_id`` account, creating the OAuth link and the user (from ``email`` and ``name``) when missing. The provider ``token`` is stored on the OAuth link. Inactive users are returned as is; callers must check ``is_active``."""  # noqa: E501
    return service.sign_in(payload)
