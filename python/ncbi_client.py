#!/usr/bin/env python3
"""
ncbi_client.py -- one retry/pacing helper for every NCBI (E-utilities, Datasets) and ENA-portal client in PlasBench.

Before this module each client had its own loop: some slept a fixed 2+3n seconds on any exception (even a 404), some ignored
Retry-After, one cached its own failures. The rules here:

  * a permanent HTTP status (400, 401, 403, 404, 410 ...) is raised at once, with no retry;
  * 429 / 5xx / connection-level errors are retried with exponential backoff and jitter, honouring Retry-After (seconds or an HTTP date,
    capped at MAX_RETRY_AFTER) when the server sends it;
  * requests are spaced by a Pacer (3 per second without an API key, 10 with one);
  * an E-utilities API key goes in the query string (E-utilities ignores the api-key header); the Datasets API takes it as an `api-key` header;
  * the contact e-mail is the caller's own (NCBI_EMAIL); there is no made-up default, and a missing one is warned about once.

Standard library only.
"""

import http.client
import json
import random
import sys
import time
import urllib.parse
from urllib.error import HTTPError, URLError
import urllib.request
from urllib.request import Request

RETRYABLE_STATUS = (429, 500, 502, 503, 504)
# A dropped keep-alive surfaces as http.client.RemoteDisconnected, which is not a URLError.
TRANSIENT = (URLError, TimeoutError, ConnectionError, http.client.HTTPException, json.JSONDecodeError, UnicodeDecodeError)
MAX_RETRY_AFTER = 120.0
EUTILS = "eutils.ncbi.nlm.nih.gov"


class PermanentError(ValueError):
    """The server refused for good (HTTP 400/401/403/404/410 ...): retrying cannot help, and the answer must not be cached as "no data"."""


class TransientError(ValueError):
    """The request still failed after its retries (429/5xx/connection trouble): the answer is unknown, try again later."""


def request_interval(api_key=None):
    """Seconds between NCBI requests: 3/s without an API key, 10/s with one."""
    return 0.11 if api_key else 0.34


def retry_after_seconds(headers):
    """Retry-After (delta-seconds or HTTP date, a naive date read as UTC) in seconds, 0 when absent or unreadable."""
    value = headers.get("Retry-After") if headers else None
    if not value:
        return 0.0
    try:
        from ena_download import parse_retry_after
    except ImportError:
        value = value.strip()
        return float(value) if value.isdigit() else 0.0
    return parse_retry_after(value)


def backoff_seconds(attempt, retry_after=0.0):
    """Wait before retry number attempt+1: the server's Retry-After when given (capped), else 2**attempt s plus jitter (capped at 30)."""
    if retry_after > 0:
        return min(MAX_RETRY_AFTER, retry_after)
    return min(30.0, 2 ** attempt + random.random())


def fetch(request, timeout=30, retries=4, label="NCBI request", parse=None, sleep=None):
    """Read a URL with bounded retry across HTTP and connection-level failures; permanent HTTP errors are not retried."""
    sleep = sleep or time.sleep
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:   # looked up at call time so tests can patch it
                payload = response.read()
            return parse(payload) if parse else payload
        except (HTTPError, *TRANSIENT) as exc:
            permanent = isinstance(exc, HTTPError) and exc.code not in RETRYABLE_STATUS
            if attempt == retries - 1 or permanent:
                raise (PermanentError if permanent else TransientError)(f"{label} failed after {attempt + 1} attempt(s): {exc}") from exc
            sleep(backoff_seconds(attempt, retry_after_seconds(exc.headers) if isinstance(exc, HTTPError) else 0.0))


class Pacer:
    """Keeps at least `interval` seconds between the starts of successive requests (thread-unsafe on purpose: one per client)."""

    def __init__(self, interval, clock=time.time, sleep=time.sleep):
        self.interval, self.clock, self.sleep, self.last = interval, clock, sleep, 0.0

    def wait(self):
        gap = self.interval - (self.clock() - self.last)
        if gap > 0:
            self.sleep(gap)
        self.last = self.clock()


_warned = set()


def contact_email(value=None, environ=None):
    """The e-mail NCBI asks every client to send: the argument, else NCBI_EMAIL, else "" (omitted) with one warning. Never a made-up address."""
    import os
    email = (value or (environ if environ is not None else os.environ).get("NCBI_EMAIL") or "").strip()
    if email.lower().endswith(("@example.org", "@example.com")):
        email = ""
    if not email and "email" not in _warned:
        _warned.add("email")
        sys.stderr.write("[ncbi] NCBI_EMAIL is not set: requests are sent without a contact address (NCBI asks for one; set NCBI_EMAIL=you@yourdomain)" + chr(10))
    return email


def eutils_params(params, email=None, api_key=None, tool="plasbench"):
    """E-utilities parameters with tool, contact e-mail (when there is one) and the API key (E-utilities wants it as a query parameter)."""
    out = dict(params)
    out.setdefault("tool", tool)
    if email:
        out["email"] = email
    if api_key:
        out["api_key"] = api_key
    return out


class Client:
    """Paced JSON/text GETs for E-utilities and Datasets. The API key becomes a query parameter for eutils and an `api-key` header for everything else."""

    def __init__(self, email=None, api_key=None, pause=None, user_agent="PlasBench NCBI client", retries=4, timeout=60):
        self.email, self.key = email or "", api_key or ""
        self.pacer = Pacer(pause if pause is not None else request_interval(self.key))
        self.user_agent, self.retries, self.timeout = user_agent, retries, timeout

    def get(self, url, params=None, headers=None, as_json=True, label=None, post=False):
        """GET (or, with post=True for an E-utilities URL, a form POST so the API key never appears in a URL) and return parsed JSON or text."""
        params = dict(params or {})
        hdrs = {"User-Agent": self.user_agent}
        host = urllib.parse.urlsplit(url).netloc
        if host == EUTILS:
            params = eutils_params(params, self.email, self.key)
        elif self.key:
            hdrs["api-key"] = self.key
        hdrs.update(headers or {})
        data = None
        if params and post and host == EUTILS:
            data = urllib.parse.urlencode(params).encode("ascii")
        elif params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        self.pacer.wait()
        text = fetch(Request(url, data=data, headers=hdrs), self.timeout, self.retries, label or f"NCBI request {url.split('?')[0][-60:]}", parse=lambda b: b.decode("utf-8"))
        return json.loads(text) if as_json else text
