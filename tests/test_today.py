"""Companions know today's date, in chats and in check-ins."""
import re
from datetime import datetime
from pathlib import Path

import pytest
import yaml

from core import kids, prompts
from core.prompts import TodaySection
from test_companion_api import engine, tmp_store, world  # noqa: F401
from test_kids import kid_pal
from test_pals import make


def test_the_date_is_written_out_without_the_time():
    text = TodaySection().build(datetime(2026, 12, 24, 23, 59))
    assert "Thursday, 24 December 2026" in text and not re.search(r"\d:\d\d|23", text)


@pytest.mark.parametrize("who", ["pal", "kids"])
def test_every_person_is_told_the_date(world, engine, monkeypatch, who):
    class ChristmasEve(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 24, 9, 0, tzinfo=tz)
    monkeypatch.setattr(prompts, "datetime", ChristmasEve)
    if who == "kids":
        sid = kid_pal(world)[1]
    else:
        from core import companions
        sid = companions.open_companion(make(world, "Sky")["id"])["session_id"]
    context = engine.build_context(sid)
    assert kids.is_on(context.avatar) is (who == "kids")
    assert "today is Thursday, 24 December 2026" in context.system_prompt


def test_a_check_in_knows_the_date_too(world):
    from core.presence import PresenceService
    service = PresenceService(world.store, clock=lambda: datetime(2026, 12, 24, 12, 0).astimezone())
    personality = yaml.safe_load(Path("personality.yaml").read_text(encoding="utf-8"))
    system = service._prompt({"personality": personality, "avatar": None}, "checkin")[0]["content"]
    assert "Thursday, 24 December 2026" in system
