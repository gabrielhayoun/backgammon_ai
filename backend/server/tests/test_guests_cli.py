"""The operator's clean-up command: ``backgammon-guests`` (spec BG-52, U010, I007).

The first tests run the command over an in-memory store, with captured output: what it
prints, on which stream, and with which status. The last ones run ``main`` against
PostgreSQL, from the environment, the way the operator does.
"""

import asyncio
from datetime import timedelta
from importlib.metadata import entry_points

import pytest
from server_builders import FIVE_POINTS, NOW, RANDOM, run_async
from server_fakes import CountingIds, FakeCatalogue, ManualClock

from backgammon_server.application import (
    AgainstBot,
    ApplicationError,
    CleanUpGuests,
    CleanUpReport,
    CreateGuest,
    NewMatch,
    SessionPolicy,
    StartMatch,
)
from backgammon_server.guests_cli import build_parser, execute, main
from backgammon_server.infrastructure.events import LocalEventBus
from backgammon_server.infrastructure.memory import InMemoryDatabase
from backgammon_server.infrastructure.postgres import PostgresDatabase
from backgammon_server.infrastructure.settings import Settings
from backgammon_server.infrastructure.tokens import Sha256SessionHasher
from backgammon_server.main import Operator, build_operator

DAY = timedelta(days=1)
HIDDEN = "s3cret-pw"
"""A password that no message may show."""


class Rig:
    """An operator over memory, with a manual clock and counted ids."""

    def __init__(self) -> None:
        self.clock = ManualClock(NOW)
        self.database = InMemoryDatabase()
        self.operator: Operator = build_operator(
            database=self.database,
            clock=self.clock,
            ids=CountingIds(),
            settings=Settings(guest_retention_days=30),
        )
        self.create_guest = CreateGuest(
            unit_of_work=self.database.unit_of_work,
            clock=self.clock,
            ids=CountingIds(),
            hasher=Sha256SessionHasher(),
            policy=SessionPolicy(lifetime=30 * DAY, renewal=DAY),
        )

    def run(self) -> int:
        return asyncio.run(execute(self.operator))


def test_clean_up_removes_the_old_idle_guests_and_says_how_many_and_since_when(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rig = Rig()
    asyncio.run(rig.create_guest.execute())
    asyncio.run(rig.create_guest.execute())
    rig.clock.advance(61 * DAY)

    status = rig.run()

    printed = capsys.readouterr()
    assert status == 0
    assert printed.err == ""
    assert printed.out == (
        "Removed 2 guests and 2 sessions: guests that never started a match and "
        "whose last session expired before 2027-01-24 12:00 UTC.\n"
        "Guests with a match are kept, with their matches and their history.\n"
    )


def test_clean_up_with_nothing_to_remove_says_so_with_zeros(
    capsys: pytest.CaptureFixture[str],
) -> None:
    status = Rig().run()

    assert status == 0
    assert capsys.readouterr().out.startswith("Removed 0 guests and 0 sessions:")


def test_clean_up_keeps_a_guest_that_is_still_in_use(
    capsys: pytest.CaptureFixture[str],
) -> None:
    rig = Rig()
    asyncio.run(rig.create_guest.execute())
    rig.clock.advance(59 * DAY)

    assert rig.run() == 0

    assert capsys.readouterr().out.startswith("Removed 0 guests")


@run_async
async def test_a_refusal_of_the_use_case_is_printed_on_standard_error_with_status_1(
    capsys: pytest.CaptureFixture[str],
) -> None:
    class Refusing(CleanUpGuests):
        async def execute(self) -> CleanUpReport:
            msg = "not today"
            raise ApplicationError(msg)

    rig = Rig()
    refusing = Refusing(
        unit_of_work=rig.database.unit_of_work, clock=rig.clock, retention=30 * DAY
    )
    operator = Operator(
        register_bot=rig.operator.register_bot,
        issue_bot_token=rig.operator.issue_bot_token,
        list_bots=rig.operator.list_bots,
        revoke_bot_token=rig.operator.revoke_bot_token,
        set_up_bot_match=rig.operator.set_up_bot_match,
        clean_up_guests=refusing,
        set_llm_switch=rig.operator.set_llm_switch,
        read_llm_status=rig.operator.read_llm_status,
        clean_up_llm_usage=rig.operator.clean_up_llm_usage,
        database=rig.database,
    )

    status = await execute(operator)

    printed = capsys.readouterr()
    assert (status, printed.out) == (1, "")
    assert printed.err == "backgammon-guests: not today\n"


# --------------------------------------------------------------------- arguments


def test_a_command_is_needed(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as raised:
        main([], environ={})

    assert raised.value.code == 2
    assert "usage: backgammon-guests" in capsys.readouterr().err


@pytest.mark.parametrize("argv", [["frobnicate"], ["clean-up", "now"]])
def test_arguments_that_make_no_command_are_a_usage_error(
    argv: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as raised:
        main(argv, environ={})

    assert raised.value.code == 2
    assert "usage: backgammon-guests" in capsys.readouterr().err


def test_help_names_the_command_and_the_retention_setting(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as raised:
        main(["--help"], environ={})

    help_text = capsys.readouterr().out
    assert raised.value.code == 0
    assert "clean-up" in help_text
    assert "BG_GUEST_RETENTION_DAYS" in help_text
    assert build_parser().prog == "backgammon-guests"


def test_the_command_is_installed_as_backgammon_guests() -> None:
    (script,) = entry_points(group="console_scripts", name="backgammon-guests")

    assert script.value == "backgammon_server.guests_cli:main"


# --------------------------------------------------------------------- the database


def test_without_a_database_url_the_command_is_refused_and_says_why(
    capsys: pytest.CaptureFixture[str],
) -> None:
    status = main(["clean-up"], environ={})

    printed = capsys.readouterr()
    assert status == 1
    assert printed.out == ""
    assert printed.err.startswith("backgammon-guests: BG_DATABASE_URL is not set")
    assert "in memory" in printed.err
    assert "docker compose run --rm app backgammon-guests clean-up" in printed.err


def test_a_url_that_names_another_database_is_refused_without_being_echoed(
    capsys: pytest.CaptureFixture[str],
) -> None:
    status = main(
        ["clean-up"],
        environ={"BG_DATABASE_URL": f"mysql://u:{HIDDEN}@db.example/games"},
    )

    printed = capsys.readouterr()
    assert status == 1
    assert "BG_DATABASE_URL" in printed.err
    assert HIDDEN not in printed.err


def test_a_setting_that_is_not_valid_is_refused(
    capsys: pytest.CaptureFixture[str],
) -> None:
    status = main(["clean-up"], environ={"BG_GUEST_RETENTION_DAYS": "soon"})

    printed = capsys.readouterr()
    assert status == 1
    assert printed.err.startswith("backgammon-guests: the server cannot run with")
    assert "BG_GUEST_RETENTION_DAYS" in printed.err


def test_a_database_that_cannot_be_reached_is_refused_without_its_password(
    capsys: pytest.CaptureFixture[str],
) -> None:
    url = f"postgresql://backgammon:{HIDDEN}@127.0.0.1:1/games"

    status = main(["clean-up"], environ={"BG_DATABASE_URL": url})

    printed = capsys.readouterr()
    assert status == 1
    assert printed.err.startswith("backgammon-guests: the database failed")
    assert HIDDEN not in printed.err + printed.out


def test_a_database_that_is_not_migrated_names_the_migration(
    empty_database_url: str, capsys: pytest.CaptureFixture[str]
) -> None:
    status = main(["clean-up"], environ={"BG_DATABASE_URL": empty_database_url})

    printed = capsys.readouterr()
    assert status == 1
    assert "backgammon-db upgrade head" in printed.err


async def make_guests(url: str, *, played: bool) -> None:
    """Create guests over their own connection, as a server would, a long time ago."""
    clock = ManualClock(NOW - 400 * DAY)
    database = PostgresDatabase(url)
    try:
        ids = CountingIds()
        async with database.unit_of_work() as uow:
            await uow.users.add(RANDOM)
            await uow.commit()
        create = CreateGuest(
            unit_of_work=database.unit_of_work,
            clock=clock,
            ids=ids,
            hasher=Sha256SessionHasher(),
        )
        first = await create.execute()
        await create.execute()
        if played:
            start = StartMatch(
                unit_of_work=database.unit_of_work,
                publisher=LocalEventBus(),
                clock=clock,
                ids=ids,
                catalogue=FakeCatalogue(RANDOM.id),
            )
            await start.execute(
                first.principal,
                NewMatch(settings=FIVE_POINTS, opponent=AgainstBot(bot_id=RANDOM.id)),
            )
    finally:
        await database.dispose()


def test_the_operator_cleans_up_a_database_and_keeps_the_guest_who_played(
    database_url: str, capsys: pytest.CaptureFixture[str]
) -> None:
    asyncio.run(make_guests(database_url, played=True))

    status = main(["clean-up"], environ={"BG_DATABASE_URL": database_url})

    assert status == 0
    assert capsys.readouterr().out.startswith("Removed 1 guests and 1 sessions:")
    assert main(["clean-up"], environ={"BG_DATABASE_URL": database_url}) == 0
    assert capsys.readouterr().out.startswith("Removed 0 guests and 0 sessions:")


def test_the_retention_the_environment_names_decides_who_goes(
    database_url: str, capsys: pytest.CaptureFixture[str]
) -> None:
    asyncio.run(make_guests(database_url, played=False))
    environ = {"BG_DATABASE_URL": database_url, "BG_GUEST_RETENTION_DAYS": "3650"}

    assert main(["clean-up"], environ=environ) == 0
    assert capsys.readouterr().out.startswith("Removed 0 guests and 0 sessions:")

    environ["BG_GUEST_RETENTION_DAYS"] = "1"

    assert main(["clean-up"], environ=environ) == 0
    assert capsys.readouterr().out.startswith("Removed 2 guests and 2 sessions:")
