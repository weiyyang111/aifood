"""Tests for strong production/staging env generation and security validation."""

from __future__ import annotations

from pathlib import Path

from app.core.config import Settings
from app.scripts.init_prod_env import init_prod_env


def test_init_prod_env_generates_valid_staging_secrets(tmp_path: Path) -> None:
    res = init_prod_env(
        project_root=tmp_path,
        app_env="staging",
        wechat_app_id="wx429ce734fc180893",
        cors_allowed_origins="https://servicewechat.com,https://trial-api.shizhifang.cn",
    )

    infra_env = Path(res["infra_env_path"])
    backend_env = Path(res["backend_env_path"])
    assert infra_env.exists() and backend_env.exists()
    assert res["infra_status"] == "written"
    assert res["backend_status"] == "written"

    infra_kv = {}
    for ln in infra_env.read_text(encoding="utf-8").splitlines():
        if ln.strip() and not ln.startswith("#") and "=" in ln:
            k, v = ln.split("=", 1)
            infra_kv[k.strip()] = v.strip()

    backend_text = backend_env.read_text(encoding="utf-8")
    assert f"aifood:{infra_kv['POSTGRES_PASSWORD']}@postgres:5432/aifood" in backend_text

    # Populate WECHAT_APP_SECRET and verify Settings.validate_production_security() passes cleanly
    ready_env = backend_env.with_name(".env.staging.ready")
    ready_env.write_text(
        backend_text.replace("WECHAT_APP_SECRET=", "WECHAT_APP_SECRET=test_wx_secret_xyz"),
        encoding="utf-8",
    )
    cfg = Settings(_env_file=str(ready_env))
    cfg.validate_production_security()
    origins, creds = cfg.cors_config
    assert origins == ["https://servicewechat.com", "https://trial-api.shizhifang.cn"]
    assert creds is True

    # Running again without force keeps existing files intact
    res2 = init_prod_env(project_root=tmp_path, app_env="staging")
    assert res2["infra_status"] == "kept_existing"
    assert res2["backend_status"] == "kept_existing"
