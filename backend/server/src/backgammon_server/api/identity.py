"""Guest sessions and the current user: who a browser is (FR-201).

- ``POST /api/v1/guest-sessions`` makes a browser a guest: a real user, kind ``guest``,
  with a session whose id the response sets in the session cookie. A browser whose
  cookie already names a valid session keeps it, and gets its user back.
- ``GET /api/v1/me`` returns the user behind the cookie.

Guests are unrated: nothing rates anyone in M2, and the ratings of M4 rate registered
users only. Both routes answer the protocol's ``UserView``.
"""

from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, Response

from backgammon_protocol import UserView
from backgammon_server.api.errors import NO_SESSION, documented_refusal
from backgammon_server.api.paths import API_PREFIX
from backgammon_server.api.sessions import (
    SessionCookie,
    optional_principal_dependency,
    principal_dependency,
)
from backgammon_server.api.views import user_view, wire_response
from backgammon_server.application import CreateGuest, Principal, ResolvePrincipal

__all__ = ["identity_router"]


def identity_router(
    create_guest: CreateGuest,
    resolve_principal: ResolvePrincipal,
    session_cookie: SessionCookie,
) -> APIRouter:
    """Build the router of guest sessions and of the current user.

    :param create_guest: Creates a guest and its session.
    :param resolve_principal: Resolves the session cookie.
    :param session_cookie: Writes the session cookie.
    """
    router = APIRouter(prefix=API_PREFIX, tags=["sessions"])
    current_principal = principal_dependency(resolve_principal)
    current_principal_if_any = optional_principal_dependency(resolve_principal)

    @router.post(
        "/guest-sessions",
        operation_id="create_guest_session",
        status_code=HTTPStatus.CREATED,
        response_model=UserView,
        response_description="The new guest; `Set-Cookie` carries its session.",
        summary="Start a guest session",
        description=(
            "Creates a guest, a real user who plays unrated, and sets the `bg_session` "
            "cookie of its session: HttpOnly, SameSite=Lax, Secure outside local "
            "development, and as long-lived as the session (30 days). A request whose "
            "cookie already names a valid session creates nothing: it gets 200 and "
            "that session's user."
        ),
        responses={
            HTTPStatus.OK: {
                "model": UserView,
                "description": "The cookie already names a valid session: its user.",
            },
        },
        openapi_extra={"security": [{}]},
    )
    async def create_guest_session(
        known: Annotated[Principal | None, Depends(current_principal_if_any)],
    ) -> Response:
        """Create a guest and its session, unless the request already has one."""
        if known is not None:
            return wire_response(user_view(known))
        guest = await create_guest.execute()
        response = wire_response(
            user_view(guest.principal), status_code=HTTPStatus.CREATED
        )
        session_cookie.write(response, guest.session)
        return response

    @router.get(
        "/me",
        operation_id="read_me",
        response_model=UserView,
        response_description="The user behind the session.",
        summary="Read the current user",
        description="Returns the user behind the session cookie.",
        responses={HTTPStatus.UNAUTHORIZED: documented_refusal(NO_SESSION)},
    )
    async def read_me(
        principal: Annotated[Principal, Depends(current_principal)],
    ) -> Response:
        """Return the user behind the request's session."""
        return wire_response(user_view(principal))

    return router
