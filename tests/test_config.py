from linguagacha.config import PluginConfig


def test_plugin_config_reads_and_normalizes_service_section():
    cfg = PluginConfig.from_dict(
        {
            "service": {
                "base_url": "http://x:1/",
                "token": " t ",
                "default_language": "ja",
                "poll_interval_seconds": 2,
                "poll_timeout_seconds": 20,
            }
        }
    )
    assert cfg.base_url == "http://x:1"
    assert cfg.token == "t"
    assert cfg.default_language == "JA"
    assert cfg.poll_interval_seconds == 2.0
    assert cfg.poll_timeout_seconds == 20.0


def test_plugin_config_defaults_for_empty_mapping():
    cfg = PluginConfig.from_dict({})
    assert cfg.base_url == "http://100.87.49.15:9405"
    assert cfg.token == ""
    assert cfg.default_language == "ZH"
    assert cfg.poll_interval_seconds == 5.0
    assert cfg.poll_timeout_seconds == 1860.0


def test_plugin_config_falls_back_for_invalid_values():
    cfg = PluginConfig.from_dict(
        {
            "service": {
                "default_language": "未知语言",
                "poll_interval_seconds": 0,
                "poll_timeout_seconds": 0,
            }
        }
    )
    assert cfg.default_language == "ZH"
    assert cfg.poll_interval_seconds == 5.0
    assert cfg.poll_timeout_seconds == 1860.0


def test_plugin_config_clamps_interval_and_timeout():
    cfg = PluginConfig.from_dict(
        {
            "service": {
                "poll_interval_seconds": 0.2,
                "poll_timeout_seconds": 0.5,
            }
        }
    )
    assert cfg.poll_interval_seconds == 1.0
    assert cfg.poll_timeout_seconds == 1860.0
