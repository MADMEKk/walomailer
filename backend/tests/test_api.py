import json
import pytest
from app import create_app
from app.extensions import db
from app.models import GmailAccount, OAuthCredential, SendingJob
from app.utils.crypto import encrypt_secret
from app.utils.security import sanitize_csv_cell, sign_webhook_payload
from app.services.queue_service import recover_stuck_jobs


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


def login_admin(client):
    resp = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "changeme123!"},
    )
    assert resp.status_code == 200


def test_login_and_me(client):
    assert client.get("/api/auth/me").status_code == 401
    login_admin(client)
    res = client.get("/api/auth/me")
    assert res.status_code == 200
    assert res.get_json()["user"]["username"] == "admin"


def test_api_key_lifecycle_and_auth(client):
    login_admin(client)
    res = client.post("/api/v1/api-keys", json={"name": "n8n-test", "permissions": ["read", "write"]})
    assert res.status_code == 201
    data = res.get_json()
    raw_key = data["raw_key"]
    key_id = data["api_key"]["id"]

    client.post("/api/auth/logout")
    assert client.get("/api/v1/accounts").status_code == 401

    res2 = client.get("/api/v1/accounts", headers={"Authorization": f"Bearer {raw_key}"})
    assert res2.status_code == 200

    login_admin(client)
    assert client.post(f"/api/v1/api-keys/{key_id}/revoke").status_code == 200
    client.post("/api/auth/logout")
    assert client.get("/api/v1/accounts", headers={"Authorization": f"Bearer {raw_key}"}).status_code == 401


def test_contacts_csv_import_and_duplicates(client):
    login_admin(client)
    csv_data = "email,first_name,last_name,company\nalice@example.com,Alice,Smith,Acme\nalice@example.com,Alice,Smith,Acme\nbob@example.com,Bob,Jones,Beta\n"
    res = client.post("/api/v1/contacts/import", json={"csv": csv_data})
    assert res.status_code == 200
    body = res.get_json()
    assert body["created"] == 2
    assert body["duplicates"] == 1


def test_csv_formula_injection_sanitization():
    assert sanitize_csv_cell("=CMD()") == "'=CMD()"
    assert sanitize_csv_cell("+1234") == "'+1234"
    assert sanitize_csv_cell("normal") == "normal"


def test_templates_and_campaign_lifecycle(client):
    login_admin(client)
    acc = GmailAccount(email="sender@gmail.com", connection_status="connected", is_enabled=True)
    db.session.add(acc)
    db.session.flush()
    db.session.add(OAuthCredential(account_id=acc.id, encrypted_refresh_token=encrypt_secret("ref"), is_valid=True))
    db.session.commit()

    c_res = client.post("/api/v1/contacts", json={"email": "lead@example.com", "first_name": "Lead"})
    contact_id = c_res.get_json()["contact"]["id"]

    t_res = client.post(
        "/api/v1/templates",
        json={"name": "Test Tpl", "subject": "Hi {{first_name}}", "body_text": "Hello {{first_name}}"},
    )
    assert t_res.status_code == 201
    tpl_id = t_res.get_json()["template"]["id"]

    camp_res = client.post(
        "/api/v1/campaigns",
        json={"name": "Launch", "template_id": tpl_id, "contact_ids": [contact_id]},
    )
    assert camp_res.status_code == 201
    camp_id = camp_res.get_json()["campaign"]["id"]

    start_res = client.post(f"/api/v1/campaigns/{camp_id}/start")
    assert start_res.status_code == 200
    assert start_res.get_json()["campaign"]["status"] == "running"

    assert client.post(f"/api/v1/campaigns/{camp_id}/pause").get_json()["campaign"]["status"] == "paused"
    assert client.post(f"/api/v1/campaigns/{camp_id}/resume").get_json()["campaign"]["status"] == "running"
    assert client.post(f"/api/v1/campaigns/{camp_id}/cancel").get_json()["campaign"]["status"] == "cancelled"


def test_message_idempotency_and_queue_recovery(client):
    login_admin(client)
    acc = GmailAccount(email="sender2@gmail.com", connection_status="connected", is_enabled=True)
    db.session.add(acc)
    db.session.commit()

    payload = {
        "to_email": "user@example.com",
        "subject": "Idempotent",
        "body_text": "Body",
        "account_id": acc.id,
        "idempotency_key": "idem-123",
    }
    r1 = client.post("/api/v1/messages", json=payload)
    r2 = client.post("/api/v1/messages", json=payload)
    assert r1.status_code == 201
    assert r1.get_json()["message"]["id"] == r2.get_json()["message"]["id"]

    job = SendingJob.query.first()
    job.status = "processing"
    db.session.commit()
    recovered = recover_stuck_jobs()
    assert recovered == 1
    assert db.session.get(SendingJob, job.id).status == "pending"


def test_webhook_hmac_signature():
    sig = sign_webhook_payload("secret", b'{"event":"test"}')
    assert len(sig) == 64


def test_mandatory_automatic_recipient_distribution(client, monkeypatch):
    """
    Mandatory Acceptance Test:
    1. Connect two different Gmail accounts.
    2. Import/preview 10 unique recipients.
    3. Compose one email & select automatic distribution.
    4. Review assignments (5 per account).
    5. Confirm sending & execute jobs (mocked GmailClient.send_message).
    6. Verify each recipient gets 1 individual message, split across both accounts.
    7. Verify restart recovery does NOT resend completed jobs.
    """
    login_admin(client)
    for email in ("acc1@gmail.com", "acc2@gmail.com"):
        acc = GmailAccount(email=email, connection_status="connected", is_enabled=True, daily_target=10)
        db.session.add(acc)
        db.session.flush()
        db.session.add(OAuthCredential(account_id=acc.id, encrypted_refresh_token=encrypt_secret("r"), is_valid=True))
    db.session.commit()

    emails = [f"user{i}@example.com" for i in range(1, 11)]
    csv_text = "email\n" + "\n".join(emails) + "\n"
    prev = client.post("/api/v1/contacts/preview", json={"csv": csv_text}).get_json()
    assert len(prev["valid"]) == 10
    assert len(prev["duplicates"]) == 0

    dry = client.post(
        "/api/v1/campaigns/distribute",
        json={"emails": emails, "subject": "Hello", "body_text": "One body", "assignment_mode": "auto", "dry_run": True},
    )
    assert dry.status_code == 200
    assert dry.get_json()["assignments"] == {"acc1@gmail.com": 5, "acc2@gmail.com": 5}

    res = client.post(
        "/api/v1/campaigns/distribute",
        json={"emails": emails, "subject": "Hello", "body_text": "One body", "assignment_mode": "auto"},
    )
    assert res.status_code == 201

    jobs = SendingJob.query.all()
    assert len(jobs) == 10
    assert len({j.message.to_email for j in jobs}) == 10

    sent_from = []
    def fake_send(self, **kwargs):
        sent_from.append(self.account.email)
        return f"gmail-msg-{len(sent_from)}"

    from app.integrations.gmail.client import GmailClient
    from app.services.email_service import execute_sending_job
    monkeypatch.setattr(GmailClient, "send_message", fake_send)

    for j in jobs:
        assert execute_sending_job(j) is True

    assert sent_from.count("acc1@gmail.com") == 5
    assert sent_from.count("acc2@gmail.com") == 5

    # Restart recovery: completed jobs must not be reset to pending
    assert recover_stuck_jobs() == 0
    assert SendingJob.query.filter_by(status="pending").count() == 0


def test_add_smtp_domain_account(client):
    login_admin(client)
    res = client.post(
        "/api/v1/accounts/smtp",
        json={
            "email": "contact@mydomain.fr",
            "smtp_host": "mail.mydomain.fr",
            "smtp_port": 465,
            "smtp_password": "secret-password",
        },
    )
    assert res.status_code == 201
    acc = res.get_json()["account"]
    assert acc["provider"] == "smtp"
    assert acc["email"] == "contact@mydomain.fr"
    assert acc["connection_status"] == "connected"


def test_csv_advanced_import_features(client):
    login_admin(client)
    sample_csv = (
        "id,tags/email,tags/contact:email,tags/addr:street,tags/addr:housenumber,tags/name,tags/extra_junk\n"
        "1,primary@example.com,,Main St,10,Dr. Primary,some_junk\n"
        "2,,fallback@example.com,Second Ave,42,Dr. Fallback,other_junk\n"
        "3,,,,,,only_junk_no_email\n"
    )

    # 1. Parse headers
    p_res = client.post("/api/v1/contacts/parse-headers", json={"csv": sample_csv})
    assert p_res.status_code == 200
    assert "tags/email" in p_res.get_json()["headers"]

    # 2. Import with multi-column mapping, skip_missing_email=True, ignore_unmapped=True, smart_clean=False
    res = client.post(
        "/api/v1/contacts/import",
        json={
            "csv": sample_csv,
            "column_mapping": {
                "email": ["tags/email", "tags/contact:email"],
                "first_name": ["tags/name"],
                "company": ["tags/addr:street", "tags/addr:housenumber"],
            },
            "skip_missing_email": True,
            "ignore_unmapped": True,
            "smart_clean": False,
        },
    )
    assert res.status_code == 200
    data = res.get_json()
    assert data["created"] == 2
    assert data["skipped_no_email"] == 1
    assert len(data["errors"]) == 0
    assert "primary@example.com" in data["emails"]
    assert "fallback@example.com" in data["emails"]

    # Verify company field concatenated multiple columns
    from app.models import Contact
    c1 = Contact.query.filter_by(email="primary@example.com").first()
    assert c1.company == "Main St 10"
    # Verify ignore_unmapped kept custom_fields empty
    assert c1.custom_fields == {}

    # 3. Test skip_missing_email=False reports as error
    res2 = client.post(
        "/api/v1/contacts/import",
        json={
            "csv": "tags/email,tags/name\n,Dr. Missing\n",
            "column_mapping": {"email": ["tags/email"]},
            "skip_missing_email": False,
        },
    )
    assert res2.status_code == 200
    data2 = res2.get_json()
    assert data2["created"] == 0
    assert len(data2["errors"]) == 1
    assert "missing email" in data2["errors"][0]


def test_smart_lead_cleaner_and_salutations(client):
    login_admin(client)
    osm_sample = (
        "email,tags/name,tags/operator\n"
        "pollinger@zahnarzt.de,Dr. Robert Pollinger,Dr. Robert Pollinger\n"
        "lam@zahnarzt.de,Zahnarztpraxis am Kolbichtenhang Dr. Thorsten Passauer,\n"
        "diller@t-online.de,Dentallabor Diller,\n"
        "schneider@schneiderzahn.de,Praxis für Zahnheilkunde - Dr. Detlef Schneider,\n"
    )

    res = client.post(
        "/api/v1/contacts/import",
        json={
            "csv": osm_sample,
            "column_mapping": {
                "email": ["email"],
                "first_name": ["tags/name", "tags/operator"],
            },
            "column_modes": {
                "first_name": "combine",
            },
            "smart_clean": True,
        },
    )
    assert res.status_code == 200
    from app.models import Contact

    # 1. Deduplication: "Dr. Robert Pollinger Dr. Robert Pollinger" -> Robert, Pollinger
    c_pollinger = Contact.query.filter_by(email="pollinger@zahnarzt.de").first()
    assert c_pollinger.first_name == "Robert"
    assert c_pollinger.last_name == "Pollinger"
    assert c_pollinger.custom_fields.get("title") == "Dr."
    assert "Pollinger" in c_pollinger.custom_fields.get("salutation", "")

    # 2. Clinic vs Doctor: "Zahnarztpraxis am Kolbichtenhang Dr. Thorsten Passauer"
    c_lam = Contact.query.filter_by(email="lam@zahnarzt.de").first()
    assert c_lam.company == "Zahnarztpraxis am Kolbichtenhang"
    assert c_lam.first_name == "Thorsten"
    assert c_lam.last_name == "Passauer"

    # 3. Pure Clinic: "Dentallabor Diller"
    c_diller = Contact.query.filter_by(email="diller@t-online.de").first()
    assert c_diller.company == "Dentallabor Diller"
    assert "Dentallabor Diller" in c_diller.custom_fields.get("salutation", "")

    # 4. Delimiter: "Praxis für Zahnheilkunde - Dr. Detlef Schneider"
    c_schneider = Contact.query.filter_by(email="schneider@schneiderzahn.de").first()
    assert c_schneider.company == "Praxis für Zahnheilkunde"
    assert c_schneider.first_name == "Detlef"
    assert c_schneider.last_name == "Schneider"

    # 5. Advanced duplicate cases from real data
    from app.utils.lead_cleaner import clean_lead
    # "Reichert Dr. Rainer Reichert" -> Rainer, Reichert, Dr.
    r1 = clean_lead("Reichert Dr. Rainer Reichert", "", "")
    assert r1["first_name"] == "Rainer"
    assert r1["last_name"] == "Reichert"
    assert r1["custom_fields"]["title"] == "Dr."

    # "Thomas Maier Dr.Thomas Maier" -> Thomas, Maier
    r2 = clean_lead("Thomas Maier Dr.Thomas Maier", "", "Zahnarzt")
    assert r2["first_name"] == "Thomas"
    assert r2["last_name"] == "Maier"
    assert r2["company"] is None  # Generic profession stripped

    # "Zahnartzt Thomas Thyroff Thomas Thyroff" -> Thomas, Thyroff
    r3 = clean_lead("Zahnartzt Thomas Thyroff Thomas Thyroff", "", "")
    assert r3["first_name"] == "Thomas"
    assert r3["last_name"] == "Thyroff"

    # Redundant first_name and last_name mapping
    r4 = clean_lead("Robert Pollinger", "Dr. Robert Pollinger", "")
    assert r4["first_name"] == "Robert"
    assert r4["last_name"] == "Pollinger"



def test_delete_all_contacts(client):
    login_admin(client)
    from app.models import Contact
    # Ensure there are contacts
    client.post("/api/v1/contacts", json={"email": "del1@example.com"})
    client.post("/api/v1/contacts", json={"email": "del2@example.com"})
    assert Contact.query.count() >= 2

    res = client.post("/api/v1/contacts/delete-all")
    assert res.status_code == 200
    assert res.get_json()["status"] == "deleted"
    assert Contact.query.count() == 0


def test_filter_contacts_segments(client):
    login_admin(client)
    client.post("/api/v1/contacts/delete-all")
    client.post("/api/v1/contacts", json={"email": "dr.pollinger@example.de", "first_name": "Robert", "last_name": "Pollinger"})
    client.post("/api/v1/contacts", json={"email": "info@praxis-buchdorf.de", "company": "Zahnarztpraxis Buchdorf"})
    client.post("/api/v1/contacts", json={"email": "info@kfo-kauza.de", "company": "Kieferorthopädie Kauza"})

    r_named = client.post("/api/v1/contacts/filter", json={"preset": "named"})
    assert r_named.status_code == 200
    assert r_named.get_json()["emails"] == ["dr.pollinger@example.de"]

    r_generic = client.post("/api/v1/contacts/filter", json={"preset": "generic"})
    assert r_generic.status_code == 200
    assert set(r_generic.get_json()["emails"]) == {"info@praxis-buchdorf.de", "info@kfo-kauza.de"}

    r_spec = client.post("/api/v1/contacts/filter", json={"preset": "specialized"})
    assert r_spec.status_code == 200
    assert r_spec.get_json()["emails"] == ["info@kfo-kauza.de"]

    r_col = client.post("/api/v1/contacts/filter", json={"column": "company", "operator": "contains", "value": "Buchdorf"})
    assert r_col.status_code == 200
    assert r_col.get_json()["emails"] == ["info@praxis-buchdorf.de"]


def test_distribute_multi_template_delay_and_test_email(client):
    login_admin(client)
    acc = GmailAccount(email="sender-blast@gmail.com", connection_status="connected", is_enabled=True)
    db.session.add(acc)
    db.session.flush()
    db.session.add(OAuthCredential(account_id=acc.id, encrypted_refresh_token=encrypt_secret("ref"), is_valid=True))
    db.session.commit()

    # Test email endpoint
    t_res = client.post(
        "/api/v1/messages/test",
        json={"to_email": "me@test.com", "subject": "Hi {{first_name}}", "body_text": "Hello {{salutation}}"},
    )
    assert t_res.status_code == 201
    assert "Hi Robert" == t_res.get_json()["message"]["subject"]

    # Multi-template + delay_seconds distribute
    d_res = client.post(
        "/api/v1/campaigns/distribute",
        json={
            "emails": ["lead1@example.com", "lead2@example.com"],
            "templates": [
                {"subject": "Subj A", "body_text": "Body A"},
                {"subject": "Subj B", "body_text": "Body B"},
            ],
            "delay_seconds": 120,
        },
    )
    assert d_res.status_code == 201
    camp_id = d_res.get_json()["campaign"]["id"]
    jobs = SendingJob.query.filter_by(campaign_id=camp_id).order_by(SendingJob.scheduled_at.asc()).all()
    assert len(jobs) == 2
    diff = (jobs[1].scheduled_at - jobs[0].scheduled_at).total_seconds()
    assert abs(diff - 120) < 2







