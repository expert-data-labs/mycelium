import json

from mycelium.api.messages import sse
from mycelium.api.schemas import StreamTokenEvent


def test_one_event_is_one_data_line() -> None:
    raw = sse(StreamTokenEvent(type="token", text="line one\nline two")).decode()
    assert raw.endswith("\n\n")
    lines = raw.removesuffix("\n\n").split("\n")
    assert len(lines) == 1 and lines[0].startswith("data: ")
    assert json.loads(lines[0].removeprefix("data: ")) == {
        "type": "token",
        "text": "line one\nline two",
    }
