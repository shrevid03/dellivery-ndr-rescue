"""The transaction inspector: what it proves, and what it must never show."""
import json

from tests.test_api import start, web  # noqa: F401


def chat(web, *turns, awb="AWB1"):  # noqa: F811
    cid = start(web, awb).json()["conversation_id"]
    for turn in turns:
        web.http.post(f"/api/eval/conversations/{cid}/messages", json={"text": turn})
    return cid, web.http.get(f"/api/console/conversations/{cid}").json()["writes"]


def test_a_write_shows_the_yes_the_request_and_the_outcome(web):  # noqa: F811
    cid, [w] = chat(web, "tomorrow evening", "yes")
    assert w["agreed"]["by"] == "customer" and w["agreed"]["words"] == "yes" and "22 Dec" in " ".join(w["agreed"]["plan"])
    assert json.loads(w["payload"])["slot"] == "evening" and w["key"].startswith("ndr-") and len(w["key"]) == 16
    assert [t["step"] for t in w["trail"]] == ["stored", "confirmed"] and w["status"] == "done"
    seen = web.http.get(f"/api/console/conversations/{cid}/tms").json()
    assert seen["matches"] == {str(w["id"]): True} and seen["record"]["next_attempt"]["slot"] == "evening"


def test_retries_and_the_final_answer_are_all_kept(web):  # noqa: F811
    web.tms.add("AWB1")
    cid = start(web).json()["conversation_id"]
    url = f"/api/eval/conversations/{cid}/messages"
    web.http.post(url, json={"text": "tomorrow evening"})
    web.tms.fail_next = 10_000
    web.http.post(url, json={"text": "yes"})
    get = lambda: web.http.get(f"/api/console/conversations/{cid}").json()["writes"][0]  # noqa: E731
    waiting = get()
    assert waiting["status"] == "pending" and [t["step"] for t in waiting["trail"]] == ["stored", "no_answer"] and "500" in waiting["trail"][1]["note"]
    web.tms.fail_next = 0
    web.http.app.state.agent.finish_saving(cid)
    done = get()
    assert [t["step"] for t in done["trail"]] == ["stored", "no_answer", "confirmed"] and done["key"] == waiting["key"] and done["tries"] == 2


def test_the_record_can_disagree_with_us(web):  # noqa: F811
    cid, [w] = chat(web, "tomorrow evening", "yes")
    web.tms.ships["AWB1"]["reattempts"].clear()
    assert web.http.get(f"/api/console/conversations/{cid}/tms").json()["matches"] == {str(w["id"]): False}


def test_address_name_and_phone_never_reach_the_inspector(web):  # noqa: F811
    web.tms.add("A2", "ADDRESS_ISSUE", "Pincode mismatch", phone="9812345678", name="Kavya Sharma")
    cid, writes = chat(web, "B-17, Lake View Road, near City Library, 560038", "yes", awb="A2")
    assert writes[0]["action"] == "address"
    text = json.dumps(writes) + web.http.get(f"/api/console/conversations/{cid}/tms").text
    for secret in ("Lake View", "City Library", "9812345678", "Kavya", "Civil Lines"):
        assert secret not in text
    assert "560038" in text and "[HIDDEN]" in text


def test_events_from_before_the_write_number_still_match(web):  # noqa: F811
    cid, _ = chat(web, "tomorrow evening", "yes")
    db = web.s.db
    for e in db.all("SELECT id, detail FROM events WHERE kind LIKE 'write_%'"):
        d = json.loads(e["detail"])
        d.pop("write")
        db.update("events", e["id"], detail=json.dumps(d))
    [w] = web.http.get(f"/api/console/conversations/{cid}").json()["writes"]
    assert [t["step"] for t in w["trail"]] == ["stored", "confirmed"]
