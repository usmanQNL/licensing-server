import json

import pytest

import tiers


def test_shipped_tiers_are_valid():
    data = tiers.load()
    assert set(data["tiers"]) == {"free", "business", "premium", "enterprise"}
    assert set(data["tiers"]["free"]) == {"ldap-listener", "client-apps"}


def test_legacy_names_map_to_new_tiers():
    for old, new in {"tier-1": "business", "tier-2": "premium", "basic": "business", "full": "premium", "ultra": "enterprise"}.items():
        assert tiers.resolve_tier(old) == tiers.resolve_tier(new)


def test_remote_directory_is_in_business_and_up():
    data = tiers.load()
    assert "remote-directory" not in data["tiers"]["free"]
    assert "remote-directory" in data["tiers"]["business"]
    assert "kerberos" in data["tiers"]["enterprise"] and "kerberos" not in data["tiers"]["premium"]


def test_quellgather_support_is_in_business_and_up():
    data = tiers.load()
    assert "quellgather-support" not in data["tiers"]["free"]
    for name in ("business", "premium", "enterprise"):
        assert "quellgather-support" in data["tiers"][name]


def test_app_email_is_in_business_and_up():
    data = tiers.load()
    assert "app-email" not in data["tiers"]["free"]
    for name in ("business", "premium", "enterprise"):
        assert "app-email" in data["tiers"][name]


def test_unknown_tier_refused():
    with pytest.raises(ValueError):
        tiers.resolve_tier("gold")


def test_feature_outside_catalog_refused(tmp_path):
    data = tiers.load()
    data["tiers"]["business"].append("not-a-feature")
    path = tmp_path / "t.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        tiers.load(str(path))


def test_issue_license_tier_features():
    import issue_license

    names = issue_license.tier_features("premium", "")
    assert "sso" in names and "advanced-sync" in names and "client-apps" in names
    assert names == sorted(set(names))


def test_tiers_are_cumulative_and_cover_catalog():
    data = tiers.load()
    assert set(data["tiers"]["enterprise"]) == set(data["catalog"])
    assert set(data["tiers"]["premium"]) < set(data["tiers"]["enterprise"])


def test_non_cumulative_tier_refused(tmp_path):
    data = tiers.load()
    data["tiers"]["premium"] = [f for f in data["tiers"]["premium"] if f != "alerts"]
    path = tmp_path / "t.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        tiers.load(str(path))


def test_standby_is_in_business_and_up():
    data = tiers.load()
    assert "standby" not in data["tiers"]["free"]
    for name in ("business", "premium", "enterprise"):
        assert "standby" in data["tiers"][name]


def test_app_teams_is_in_premium_and_up_only():
    data = tiers.load()
    assert "app-teams" in data["catalog"]
    assert "app-teams" not in data["tiers"]["free"]
    assert "app-teams" not in data["tiers"]["business"]
    for name in ("premium", "enterprise"):
        assert "app-teams" in data["tiers"][name]
