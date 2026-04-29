"""Regression guard for Feishu bot-origin group session rebuilds (#17525)."""

from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from gateway.config import GatewayConfig, Platform, SessionResetPolicy
from gateway.session import SessionSource, SessionStore


@pytest.fixture
def runner():
    from gateway.run import GatewayRunner

    instance = object.__new__(GatewayRunner)
    instance.pairing_store = SimpleNamespace(is_approved=lambda *_args, **_kwargs: False)
    return instance


def _feishu_bot_source() -> SessionSource:
    return SessionSource(
        platform=Platform.FEISHU,
        chat_id="oc_group",
        chat_name="Ops Group",
        chat_type="group",
        user_id="u_peer_bot",
        user_name="Peer Bot",
        is_bot=True,
    )


def test_feishu_bot_authorized_when_allow_bots_mentions(runner, monkeypatch):
    monkeypatch.setenv("FEISHU_ALLOW_BOTS", "mentions")
    monkeypatch.setenv("FEISHU_ALLOWED_USERS", "u_human")

    assert runner._is_user_authorized(_feishu_bot_source()) is True


def test_feishu_bot_rejected_when_allow_bots_unset(runner, monkeypatch):
    monkeypatch.delenv("FEISHU_ALLOW_BOTS", raising=False)
    monkeypatch.setenv("FEISHU_ALLOWED_USERS", "u_human")

    assert runner._is_user_authorized(_feishu_bot_source()) is False


def test_feishu_human_still_checked_against_allowlist(runner, monkeypatch):
    monkeypatch.setenv("FEISHU_ALLOW_BOTS", "mentions")
    monkeypatch.setenv("FEISHU_ALLOWED_USERS", "u_human")

    source = SessionSource(
        platform=Platform.FEISHU,
        chat_id="oc_group",
        chat_type="group",
        user_id="u_intruder",
        user_name="Intruder",
        is_bot=False,
    )

    assert runner._is_user_authorized(source) is False


def test_authorized_feishu_bot_source_can_idle_reset_group_session(tmp_path):
    config = GatewayConfig(default_reset_policy=SessionResetPolicy(mode="idle", idle_minutes=1))
    config.group_sessions_per_user = False
    store = SessionStore(sessions_dir=tmp_path, config=config)
    source = _feishu_bot_source()

    entry = store.get_or_create_session(source)
    entry.updated_at = datetime.now() - timedelta(minutes=5)
    store._save()

    rebuilt = store.get_or_create_session(source)

    assert rebuilt.was_auto_reset is True
    assert rebuilt.auto_reset_reason == "idle"
    assert rebuilt.session_id != entry.session_id
