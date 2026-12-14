"""Tests for production security hardening: CORS, APP_DEBUG, JWT strength, and WeChat login gate."""

from __future__ import annotations

import pytest

from app.core.config import Settings


def test_development_defaults_pass_and_cors_is_safe() -> None:
    cfg = Settings(_env_file=None, APP_ENV="development", APP_DEBUG=True)
    cfg.validate_production_security()
    origins, allow_credentials = cfg.cors_config
    assert origins == ["*"]
    assert allow_credentials is False


@pytest.mark.parametrize(
    ("overrides", "expected_msg"),
    [
        ({"JWT_SECRET_KEY": "short_key"}, "JWT_SECRET_KEY"),
        ({"JWT_SECRET_KEY": "dev-" + "x" * 36}, "JWT_SECRET_KEY"),
        ({"JWT_SECRET_KEY": "change_me_" + "y" * 30}, "JWT_SECRET_KEY"),
        ({"APP_DEBUG": True}, "APP_DEBUG"),
        ({"ALLOW_DEV_WX_LOGIN": True}, "ALLOW_DEV_WX_LOGIN"),
        ({"WECHAT_APP_ID": "", "WECHAT_APP_SECRET": ""}, "WECHAT_APP_ID"),
        ({"CORS_ALLOWED_ORIGINS": "https://servicewechat.com,*"}, "CORS_ALLOWED_ORIGINS"),
    ],
)
def test_production_like_rejects_insecure_config(overrides: dict, expected_msg: str) -> None:
    base_prod = {
        "_env_file": None,
        "APP_ENV": "production",
        "APP_DEBUG": False,
        "ALLOW_DEV_WX_LOGIN": False,
        "WECHAT_APP_ID": "wx_real_appid_123",
        "WECHAT_APP_SECRET": "wx_real_secret_456",
        "JWT_SECRET_KEY": "K9#mP2$vL8qR4!xW7zN3&bF6cT1*jY5hD0",
        "CORS_ALLOWED_ORIGINS": "https://servicewechat.com,https://api.shizhifang.cn",
    }
    base_prod.update(overrides)
    cfg = Settings(**base_prod)
    with pytest.raises(RuntimeError, match=expected_msg):
        cfg.validate_production_security()


def test_valid_staging_and_production_config_passes() -> None:
    cfg = Settings(
        _env_file=None,
        APP_ENV="staging",
        APP_DEBUG=False,
        ALLOW_DEV_WX_LOGIN=False,
        WECHAT_APP_ID="wx429ce734fc180893",
        WECHAT_APP_SECRET="real_secret_placeholder_for_test",
        JWT_SECRET_KEY="K9#mP2$vL8qR4!xW7zN3&bF6cT1*jY5hD0",
        CORS_ALLOWED_ORIGINS="https://servicewechat.com/, https://trial-api.shizhifang.cn/",
    )
    cfg.validate_production_security()
    origins, allow_credentials = cfg.cors_config
    assert origins == ["https://servicewechat.com", "https://trial-api.shizhifang.cn"]
    assert allow_credentials is True
