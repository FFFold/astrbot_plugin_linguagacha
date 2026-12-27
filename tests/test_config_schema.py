import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_conf_schema_has_service_defaults_and_secret_token():
    schema = json.loads((ROOT / "_conf_schema.json").read_text(encoding="utf-8"))
    items = schema["service"]["items"]
    assert items["base_url"]["default"] == "http://100.87.49.15:9405"
    assert items["token"]["secret"] is True
    assert items["default_language"]["default"] == "ZH"
    assert items["poll_interval_seconds"]["default"] == 5
    assert items["poll_timeout_seconds"]["default"] == 1860
    assert len(items["default_language"]["options"]) == 18
