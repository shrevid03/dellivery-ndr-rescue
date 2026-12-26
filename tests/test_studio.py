"""The console's pages and the recorded examples it shows when there are no live chats."""
import json
import re
from pathlib import Path

from app import texts
from tests.test_api import start, web  # noqa: F401

STATIC = Path(__file__).resolve().parents[1] / "app/static"
EXAMPLES = json.loads((STATIC / "examples.json").read_text(encoding="utf-8"))


def test_every_file_the_pages_ask_for_is_there(web):  # noqa: F811
    for page in ("/", "/chat/any"):
        html = web.http.get(page).text
        for path in re.findall(r'(?:src|href)="(/static/[^"]+)"', html):
            assert web.http.get(path).status_code == 200, path
    script = (STATIC / "console.js").read_text(encoding="utf-8")
    assert web.http.get(re.search(r"fetch\('(/static/examples[^']+)'", script)[1]).status_code == 200


def test_every_element_a_script_looks_up_exists():
    html, scripts = (STATIC / "console.html").read_text(encoding="utf-8"), "".join((STATIC / f).read_text(encoding="utf-8") for f in ("console.js", "studio.js", "practice.js", "shows.js"))
    made = set(re.findall(r"id: '([\w-]+)'", scripts)) | set(re.findall(r'id="([\w-]+)"', scripts))
    wanted = set(re.findall(r"\$\('([\w-]+)'\)", scripts)) - made
    assert not {x for x in wanted if f'id="{x}"' not in html and not re.match(r"(v|l|c|n|tr|p)-", x)}


def test_examples_have_the_shape_of_the_live_api(web):  # noqa: F811
    real = web.http.get(f"/api/console/conversations/{start(web).json()['conversation_id']}").json()
    for chat in EXAMPLES["chats"].values():
        assert set(real) <= set(chat) and set(real["conversation"]) - {"token", "tenant_id"} <= set(chat["conversation"])
        assert set(real["shipment"]) - {"tenant_id"} <= set(chat["shipment"])
    assert set(web.http.get("/api/console/metrics").json()) == set(EXAMPLES["metrics"])


def test_examples_give_nothing_away_and_never_promise_early():
    text = json.dumps(EXAMPLES)
    assert '"token"' not in text and "phone_hash" not in text and "api_key" not in text and not re.search(r"\b[6-9]\d{9}\b", text)
    saving = EXAMPLES["chats"]["saving"]
    assert saving["conversation"]["status"] == "saving" and "booked" not in saving["messages"][-1]["text"]
    stop = EXAMPLES["chats"]["stop"]
    assert [m["sender"] for m in stop["messages"]][-2:] == ["customer", "agent"]


def test_confetti_only_for_a_delivery_that_was_saved():
    chat = (STATIC / "chat.html").read_text(encoding="utf-8")
    good = re.compile(re.search(r"const GOOD=/(.+)/;", chat)[1])
    for key, says in texts.T.items():
        for text in says.values() if isinstance(says, dict) else []:
            assert bool(good.search(text)) == (key in ("d_reattempt", "d_address", "d_prepaid")), (key, text)
