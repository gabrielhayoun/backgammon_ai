"""Guest sessions and the current user: who a browser is (FR-201).

- ``POST /api/v1/guest-sessions`` makes a browser a guest: a real user, kind ``guest``,
  with a session whose id the response sets in the session cookie. A browser whose
  cookie already names a valid session keeps it, and gets its user back; the session
  slides, and the cookie is set again, when it is due. Creating a guest is limited per
  client address (BG-52).
- ``GET /api/v1/me`` returns the user behind the cookie.

Guests are unrated: nothing rates anyone. Both routes answer the protocol's
``UserView``. Every unsafe request of this router needs an allowed ``Origin``
(:mod:`~backgammon_server.api.origins`), and every call counts against its user's rate.
"""

from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from backgammon_protocol import UserView
from backgammon_server.api.errors import (
    CROSS_SITE,
    NO_SESSION,
    TOO_MANY_REQUESTS,
    documented_refusal,
)
from backgammon_server.api.limits import admit, client_key
from backgammon_server.api.origins import OriginCheck
from backgammon_server.api.paths import API_PREFIX
from backgammon_server.api.sessions import (
    OptionalPrincipalDependency,
    PrincipalDependency,
    SessionCookie,
)
from backgammon_server.api.views import user_view, wire_response
from backgammon_server.application import CreateGuest, Principal, RateLimiter

__all__ = ["identity_router"]


def identity_router(  # noqa: PLR0913 (the parts the app wires in, all keyword-only)
    create_guest: CreateGuest,
    session_cookie: SessionCookie,
    *,
    guest_creations: RateLimiter,
    current_principal: PrincipalDependency,
    current_principal_if_any: OptionalPrincipalDependency,
    origin_check: OriginCheck,
) -> APIRouter:
    """Build the router of guest sessions and of the current user.

    :param create_guest: Creates a guest and its session.
    :param session_cookie: Writes the session cookie.
    :param guest_creations: Counts the guests each client address creates.
    :param current_principal: The dependency of the routes that need a session.
    :param current_principal_if_any: The dependency of the routes where it is optional.
    :param origin_check: The dependency that refuses unsafe requests from other pages.
    """
    router = APIRouter(
        prefix=API_PREFIX,
        tags=["sessions"],
        dependencies=[Depends(origin_check)],
        responses={HTTPStatus.TOO_MANY_REQUESTS: documented_refusal(TOO_MANY_REQUESTS)},
    )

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
            "development, and as long-lived as the session (30 days by default). A "
            "request whose cookie already names a valid session creates nothing: it "
            "gets 200 and that session's user, and a session that is due slides, "
            "which sets the cookie again with a fresh `Max-Age`. A page that is not on "
            "the allowed origins gets 403, and a client address that created too many "
            "guests lately gets 429 with `Retry-After`."
        ),
        responses={
            HTTPStatus.OK: {
                "model": UserView,
                "description": "The cookie already names a valid session: its user.",
            },
            HTTPStatus.FORBIDDEN: documented_refusal(CROSS_SITE),
        },
        openapi_extra={"security": [{}]},
    )
    async def create_guest_session(
        request: Request,
        known: Annotated[Principal | None, Depends(current_principal_if_any)],
    ) -> Response:
        """Create a guest and its session, unless the request already has one."""
        if known is not None:
            return wire_response(user_view(known))
        host = None if request.client is None else request.client.host
        admit(
            guest_creations, client_key(host), what="guests created from this address"
        )
        guest = await create_guest.execute()
        response = wire_response(
            user_view(guest.principal), status_code=HTTPStatus.CREATED
        )
        session_cookie.write(response, guest.grant)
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
