"""Supabase REST helpers (queue ke liye)."""
import requests

from config import SUPABASE_URL, SUPABASE_KEY

HEADERS = {
    "apikey": SUPABASE_KEY,
    "Authorization": f"Bearer {SUPABASE_KEY}",
    "Content-Type": "application/json",
}


def claim_job():
    """Ek pending job atomically claim karo (ya stale processing job wapas lo)."""
    r = requests.post(
        f"{SUPABASE_URL}/rest/v1/rpc/claim_job",
        headers=HEADERS,
        json={},
        timeout=60,
    )
    r.raise_for_status()
    data = r.json()
    return data[0] if data else None


def update_job(job_id, payload):
    r = requests.patch(
        f"{SUPABASE_URL}/rest/v1/jobs?id=eq.{job_id}",
        headers={**HEADERS, "Prefer": "return=representation"},
        json=payload,
        timeout=60,
    )
    r.raise_for_status()
    rows = r.json()
    return rows[0] if rows else None


def update_job_if_processing(job_id, payload):
    """Sirf update karo jab job abhi 'processing' mein hai.

    User ne cancel kiya → status 'cancelled' → 0 rows → None (caller ruk jaye).
    """
    r = requests.patch(
        f"{SUPABASE_URL}/rest/v1/jobs?id=eq.{job_id}&status=eq.processing",
        headers={**HEADERS, "Prefer": "return=representation"},
        json=payload,
        timeout=60,
    )
    r.raise_for_status()
    rows = r.json()
    return rows[0] if rows else None
