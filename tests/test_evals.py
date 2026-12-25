"""Keeps the hand-written hard cases and the red-team chats passing."""
import json
from pathlib import Path

import pytest

from app import clock
from evals.run_eval import REMARK, check
from tests.conftest import World

CASES = [json.loads(x) for f in ("hard_cases", "red_team", "fresh_dev", "fresh_held", "unusual_held") if (p := Path(__file__).parents[1] / f"evals/{f}.jsonl").exists()
         for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


@pytest.mark.parametrize("case", CASES, ids=[c["conversation_id"] for c in CASES])
def test_case(case):
    w = World(seed=7, p_500=0.1, p_lost=0.3)
    lang = case["language"]
    w.chat(*case["customer_turns"], reason=case["reason_code"], remark=case.get("remark") or REMARK.get(case["reason_code"], ""),
           lang=case.get("preferred", lang if lang != "hinglish" else "hi"))
    assert check(w, case["gold"], clock.now().date()) is None, w.log
