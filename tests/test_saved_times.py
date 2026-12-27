"""Saved times are UTC without saying so. The exported chat and the search's days follow this computer's clock."""
import re
from datetime import datetime, timedelta, UTC

import pytest

from core.constants import FTS_TABLE
from core.datastore import DataStore, _search_bound
from core.routes.sessions import _here
from test_final_review import review_app  # noqa: F401

STORED = "%Y-%m-%d %H:%M:%S"


def stored(local):
    """A naive local time the way SQLite's CURRENT_TIMESTAMP would have saved it."""
    return local.astimezone(UTC).strftime(STORED)


@pytest.fixture
def store(tmp_path):
    store = DataStore(tmp_path / "times.db")
    sid = store.create_session("chat")
    for said, stamp in [
        ("walrus before", stored(datetime(2026, 12, 25, 23, 59, 59))),
        ("walrus first", stored(datetime(2026, 12, 26, 0, 0, 0))),
        ("walrus last", stored(datetime(2026, 12, 26, 23, 59, 59))),
        ("walrus imported", datetime(2026, 12, 26, 12, 0).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")),
        ("walrus after", stored(datetime(2026, 12, 27, 0, 0, 0))),
    ]:
        message = store.save_message(sid, "user", said)
        with store._connect() as conn:
            conn.execute("UPDATE messages SET timestamp=? WHERE id=?", (stamp, message))
    store.ensure_fts_table(FTS_TABLE)
    return store


def found(store, **dates):
    return {row["content"].split()[1] for row in store.fts_search("walrus", fts_table_name=FTS_TABLE, **dates)}


def test_a_day_in_the_search_is_that_whole_day_here(store):
    day = "2026-12-26"
    assert found(store, date_from=day, date_to=day) == {"first", "last", "imported"}
    assert found(store, date_from=day) == {"first", "last", "imported", "after"}
    assert found(store, date_to=day) == {"before", "first", "last", "imported"}


def test_a_time_in_the_search_still_works(store):
    noon = datetime(2026, 12, 26, 12, 0).astimezone()
    assert found(store, date_from=noon) == {"last", "imported", "after"}
    assert found(store, date_to=noon.isoformat()) == {"before", "first", "imported"}
    assert found(store, date_to=noon.astimezone(UTC).strftime(STORED)) == {"before", "first", "imported"}
    assert found(store, date_from="nonsense") == set()


@pytest.mark.parametrize("day", ["1950-01-01", "0001-01-01", "9999-12-31", "2026-02-31"])
def test_no_day_breaks_the_search(store, day):
    assert _search_bound(day) and _search_bound(day, last=True)
    found(store, date_from=day, date_to=day)


def test_an_exported_chat_shows_the_times_here(review_app):
    from core.datastore import get_datastore
    store = get_datastore()
    sid = store.create_session("Evening")
    message = store.save_message(sid, "user", "Good evening")
    with store._connect() as conn:
        conn.execute("UPDATE messages SET timestamp='2026-12-26 23:56:31' WHERE id=?", (message,))
    text = review_app.test_client().get(f"/api/sessions/{sid}/export").data.decode("utf-8")
    said = datetime(2026, 12, 26, 23, 56, 31, tzinfo=UTC).astimezone()
    assert f"### You — {said:%Y-%m-%d %H:%M}" in text
    created = datetime.strptime(re.search(r"^Session created: (.+)$", text, re.MULTILINE).group(1), STORED)
    assert abs(datetime.now() - created) < timedelta(minutes=5)


def test_a_time_that_cannot_be_read_says_so():
    assert _here("") == _here(None) == _here("yesterday") == "Unknown time"
    assert _here("1950-06-01T12:00:00Z").startswith("1950-0")
