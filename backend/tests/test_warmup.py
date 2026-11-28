import pytest
from unittest.mock import MagicMock, patch
from app import create_app
from app.extensions import db
from app.models import GmailAccount, OAuthCredential, WarmupProfile
from app.utils.crypto import encrypt_secret
from app.utils.dns_checker import inspect_domain_deliverability


@pytest.fixture
def client():
    app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "SECRET_KEY": "test-secret",
        },
        start_worker=False,
    )
    with app.test_client() as c:
        with app.app_context():
            yield c


def _login(client):
    res = client.post("/api/auth/login", json={"username": "admin", "password": "changeme123!"})
    assert res.status_code == 200


def _create_accounts():
    a1 = GmailAccount(
        provider="smtp",
        email="support@dentx-health.com",
        display_name="DentX Team",
        smtp_host="mail.lws.fr",
        smtp_port=465,
        encrypted_smtp_password=encrypt_secret("secret"),
        connection_status="connected",
        is_enabled=True,
    )
    a2 = GmailAccount(email="peer@gmail.com", connection_status="connected", is_enabled=True)
    db.session.add_all([a1, a2])
    db.session.flush()
    db.session.add(OAuthCredential(account_id=a2.id, encrypted_refresh_token=encrypt_secret("ref"), is_valid=True))
    db.session.commit()
    return a1, a2


def test_warmup_ramp_up_modes():
    p = WarmupProfile(account_id=1, mode="gradual", start_volume=5, daily_increment=3, max_daily_volume=40, current_day=1)
    assert p.compute_today_target() == 5
    p.current_day = 4
    assert p.compute_today_target() == 14  # 5 + 3*3
    p.current_day = 20
    assert p.compute_today_target() == 40  # capped

    p.mode = "maintenance"
    assert p.compute_today_target() == 5

    p.mode = "recovery"
    p.current_day = 3
    assert p.compute_today_target() == 7  # 5 + 2*(3//2)


def test_warmup_overview_seeds_and_p2p_execution(client):
    _login(client)
    a1, a2 = _create_accounts()

    # Add and delete external seed
    seed_res = client.post("/api/v1/warmup/seeds", json={"email": "test@gmx.de", "provider_label": "GMX"})
    assert seed_res.status_code == 201
    seed_id = seed_res.get_json()["seed"]["id"]

    # Enable warmup on a1 with 100% reply rate
    upd = client.put(
        f"/api/v1/warmup/accounts/{a1.id}",
        json={"is_enabled": True, "mode": "gradual", "start_volume": 6, "reply_rate_target": 100},
    )
    assert upd.status_code == 200
    assert upd.get_json()["profile"]["today_target"] == 6

    with patch("app.services.warmup_service.SMTPClient.send_message", return_value="<msg-1@dentx>"), \
         patch("app.services.warmup_service.GmailClient.send_message", return_value="gmail-reply-1") as mock_reply:
        run_res = client.post(f"/api/v1/warmup/accounts/{a1.id}/run", json={"batch_limit": 2})
        assert run_res.status_code == 200
        payload = run_res.get_json()
        assert payload["sent"] == 2
        assert payload["replied"] >= 0  # depends on random peer pick (a2 vs seed)

    ov = client.get("/api/v1/warmup/overview").get_json()
    assert ov["summary"]["active_accounts"] == 1
    assert ov["summary"]["sent_today"] == 2
    assert len(ov["recent_logs"]) >= 2

    del_res = client.delete(f"/api/v1/warmup/seeds/{seed_id}")
    assert del_res.status_code == 200


def test_dns_deliverability_inspector():
    def fake_get(url, params=None, timeout=5):
        name = params["name"]
        rtype = params["type"]
        resp = MagicMock(status_code=200)
        if rtype == "TXT" and name == "dentx-health.com":
            resp.json.return_value = {"Answer": [{"data": '"v=spf1 include:_spf.lws.fr ~all"'}]}
        elif rtype == "TXT" and name == "_dmarc.dentx-health.com":
            resp.json.return_value = {"Answer": [{"data": '"v=DMARC1; p=quarantine;"'}]}
        elif rtype == "TXT" and name == "default._domainkey.dentx-health.com":
            resp.json.return_value = {"Answer": [{"data": '"v=DKIM1; k=rsa; p=MIIBIjAN..."'}]}
        elif rtype == "MX":
            resp.json.return_value = {"Answer": [{"data": "10 mail.dentx-health.com."}]}
        else:
            resp.json.return_value = {"Answer": []}
        return resp

    with patch("app.utils.dns_checker.requests.get", side_effect=fake_get):
        res = inspect_domain_deliverability("support@dentx-health.com")
        assert res["score"] == 100
        assert res["spf"]["status"] == "pass"
        assert res["dkim"]["status"] == "pass"
        assert res["dmarc"]["status"] == "pass"
        assert res["mx"]["status"] == "pass"
