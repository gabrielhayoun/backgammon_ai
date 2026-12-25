"""Who may do what: the seat and role checks the use cases make against a principal.

Every use case makes its checks here, whatever the transport that brought the request,
so a browser, a built-in bot and later an MCP client meet the same rules (FR-205):

- playing needs the player role;
- starting a match needs a person with the player role: bots are seated by others,
  except that a bot may start a match against a built-in bot (BG-50);
- the Bot API's own use cases serve bots with the player role, and nobody else;
- acting in a match needs a seat in it, and a principal acts for the sides it holds;
- reading a match needs a seat in it: no role reads another's match (ADR-010), except
  that anyone reads, and watches, an exhibition between two built-in bots (BG-67,
  ADR-017).

The operator manages bots from the server's command line, so no role manages them here.
"""

from backgammon_engine import MatchState, Side
from backgammon_server.application.actions import TurnAction, acting_side
from backgammon_server.application.errors import NotAParticipantError, RoleRequiredError
from backgammon_server.application.identity import Principal, Role
from backgammon_server.application.matches import MatchRecord

__all__ = [
    "require_bot_player",
    "require_human_player",
    "require_participant",
    "require_player",
    "require_reader",
    "require_viewer",
    "side_for",
]


def require_player(principal: Principal) -> None:
    """Check that ``principal`` may play.

    :param principal: Who acts.
    :raises RoleRequiredError: If it lacks the player role.
    """
    if not principal.has_role(Role.PLAYER):
        msg = f"{_name(principal)} needs the player role to play"
        raise RoleRequiredError(msg)


def require_human_player(principal: Principal) -> None:
    """Check that ``principal`` may start a match: a person who may play.

    :param principal: Who acts.
    :raises RoleRequiredError: If it lacks the player role, or is a bot.
    """
    require_player(principal)
    if not principal.is_human:
        msg = (
            f"{_name(principal)} is a bot: bots take the seats that people start "
            "matches against, and never start one"
        )
        raise RoleRequiredError(msg)


def require_bot_player(principal: Principal) -> None:
    """Check that ``principal`` may use the Bot API: a bot that may play.

    :param principal: Who acts.
    :raises RoleRequiredError: If it lacks the player role, or is a person: people play
        through the match's socket.
    """
    require_player(principal)
    if principal.is_human:
        msg = (
            f"{_name(principal)} is a person: the Bot API serves bots, and people "
            "play through the match's socket"
        )
        raise RoleRequiredError(msg)


def require_participant(principal: Principal, match: MatchRecord) -> frozenset[Side]:
    """Return the sides ``principal`` holds in ``match``, which must be one at least.

    :param principal: Who acts.
    :param match: The match it acts in.
    :return: One side, or both in a hot-seat match.
    :raises NotAParticipantError: If it holds no seat.
    """
    sides = match.seats.sides_of(principal.user_id)
    if not sides:
        msg = f"{_name(principal)} holds no seat in match {match.match_id}"
        raise NotAParticipantError(msg)
    return sides


def require_reader(principal: Principal, match: MatchRecord) -> None:
    """Check that ``principal`` may read ``match``.

    It may when it holds a seat in it, or when the match is an exhibition, which anyone
    reads.

    :param principal: Who reads.
    :param match: The match it reads.
    :raises NotAParticipantError: If it holds no seat in a match that is not an
        exhibition.
    """
    if match.is_exhibition or match.seats.sides_of(principal.user_id):
        return
    msg = (
        f"{_name(principal)} may not read match {match.match_id}: it holds no seat "
        "in it, and spectators arrive in M4"
    )
    raise NotAParticipantError(msg)


def require_viewer(principal: Principal, match: MatchRecord) -> None:
    """Check that ``principal`` may follow ``match``'s events and replay them.

    A holder of a seat does, and anyone does for an exhibition between two built-in
    bots (BG-67): it holds no person's data, and the match's public.

    :param principal: Who follows the match.
    :param match: The match.
    :raises NotAParticipantError: If it holds no seat in a match that is not an
        exhibition.
    """
    if not match.is_exhibition:
        require_participant(principal, match)


def side_for(sides: frozenset[Side], state: MatchState, action: TurnAction) -> Side:
    """Return the side a participant acts for when it sends ``action``.

    A participant with one seat acts for that side: the engine then refuses it if that
    side may not act. A participant with both seats, in hot-seat, acts for the side the
    action needs (:func:`~backgammon_server.application.actions.acting_side`), or White
    when none does, so that the engine refuses the action by its phase.

    :param sides: The sides the participant holds.
    :param state: The match.
    :param action: What the participant asks.
    :raises ValueError: If ``sides`` is empty: a programming error, since
        :func:`require_participant` comes first.
    """
    if not sides:
        msg = "a participant holds no side: check require_participant first"
        raise ValueError(msg)
    if len(sides) == 1:
        (side,) = sides
        return side
    needed = acting_side(state, action)
    return Side.WHITE if needed is None else needed


def _name(principal: Principal) -> str:
    """Name ``principal`` in a message: its display name, then its id."""
    return f"{principal.display_name} ({principal.user_id})"
