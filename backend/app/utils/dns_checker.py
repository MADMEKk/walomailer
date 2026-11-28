import requests

DNS_DOH_URL = "https://dns.google/resolve"
COMMON_DKIM_SELECTORS = ("default", "google", "selector1", "selector2", "lws", "mail", "dkim", "k1")


def _query_dns_records(name: str, record_type: str) -> list[str]:
    """Query DNS records via DNS-over-HTTPS; returns empty list on network/lookup errors."""
    try:
        resp = requests.get(
            DNS_DOH_URL,
            params={"name": name, "type": record_type},
            timeout=5,
        )
        if resp.status_code != 200:
            return []
        data = resp.json()
        answers = data.get("Answer") or []
        return [str(a.get("data", "")).strip('"') for a in answers if a.get("data")]
    except requests.RequestException:
        return []


def _check_spf(domain: str) -> dict:
    txt_records = _query_dns_records(domain, "TXT")
    spf_records = [r for r in txt_records if "v=spf1" in r.lower()]
    if spf_records:
        return {"status": "pass", "record": spf_records[0], "advice": "SPF record is configured."}
    return {
        "status": "fail",
        "record": None,
        "advice": f"Add TXT record on {domain}: v=spf1 include:_spf.lws.fr ~all (or your SMTP host's SPF).",
    }


def _check_dmarc(domain: str) -> dict:
    txt_records = _query_dns_records(f"_dmarc.{domain}", "TXT")
    dmarc_records = [r for r in txt_records if "v=dmarc1" in r.lower()]
    if dmarc_records:
        rec = dmarc_records[0]
        policy = "none" if "p=none" in rec.lower() else "enforced"
        return {"status": "pass", "record": rec, "policy": policy, "advice": "DMARC record is active."}
    return {
        "status": "fail",
        "record": None,
        "advice": f"Add TXT record on _dmarc.{domain}: v=DMARC1; p=none; rua=mailto:postmaster@{domain}",
    }


def _check_dkim(domain: str, custom_selector: str | None = None) -> dict:
    selectors = ([custom_selector] if custom_selector else []) + list(COMMON_DKIM_SELECTORS)
    for sel in selectors:
        records = _query_dns_records(f"{sel}._domainkey.{domain}", "TXT")
        dkim_recs = [r for r in records if "v=dkim1" in r.lower() or "p=" in r.lower()]
        if dkim_recs:
            return {
                "status": "pass",
                "selector": sel,
                "record": dkim_recs[0][:120] + ("..." if len(dkim_recs[0]) > 120 else ""),
                "advice": f"DKIM verified on selector '{sel}'.",
            }
    return {
        "status": "warn",
        "selector": None,
        "record": None,
        "advice": "No standard DKIM selector found automatically. Enable DKIM in your domain DNS panel (LWS / Google Workspace).",
    }


def _check_mx(domain: str) -> dict:
    mx_records = _query_dns_records(domain, "MX")
    if mx_records:
        return {"status": "pass", "records": mx_records[:3], "advice": "MX records found."}
    return {"status": "fail", "records": [], "advice": "No MX records found for this domain."}


def inspect_domain_deliverability(email_or_domain: str, dkim_selector: str | None = None) -> dict:
    """Run SPF, DKIM, DMARC, and MX checks and compute a 0-100 DNS readiness score."""
    domain = email_or_domain.split("@")[-1].strip().lower()
    if not domain or "." not in domain:
        return {"domain": domain, "score": 0, "error": "Invalid domain"}

    spf = _check_spf(domain)
    dkim = _check_dkim(domain, custom_selector=dkim_selector)
    dmarc = _check_dmarc(domain)
    mx = _check_mx(domain)

    score = 0
    if mx["status"] == "pass":
        score += 20
    if spf["status"] == "pass":
        score += 30
    if dkim["status"] == "pass":
        score += 30
    elif dkim["status"] == "warn":
        score += 10  # custom selector might exist without being in our probe list
    if dmarc["status"] == "pass":
        score += 20

    return {
        "domain": domain,
        "score": score,
        "spf": spf,
        "dkim": dkim,
        "dmarc": dmarc,
        "mx": mx,
    }
