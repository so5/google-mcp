"""Google API clients for a service account. Read tools use read-only scopes; write tools use write scopes."""
from .config import Profile, fetch_credential_info

SCOPES = {
    "drive": ("https://www.googleapis.com/auth/drive.readonly", "https://www.googleapis.com/auth/drive"),
    "docs": ("https://www.googleapis.com/auth/documents.readonly", "https://www.googleapis.com/auth/documents"),
    "sheets": ("https://www.googleapis.com/auth/spreadsheets.readonly",
               "https://www.googleapis.com/auth/spreadsheets"),
    "slides": ("https://www.googleapis.com/auth/presentations.readonly",
               "https://www.googleapis.com/auth/presentations"),
}
API = {"drive": ("drive", "v3"), "docs": ("docs", "v1"), "sheets": ("sheets", "v4"), "slides": ("slides", "v1")}


class Services:
    """Builds (and caches) API clients. The key is fetched once, on first use."""

    def __init__(self, profile: Profile, cdir: str):
        self._profile, self._cdir = profile, cdir
        self._info = None
        self._cache = {}

    def get(self, service: str, write: bool = False):
        key = (service, write)
        if key not in self._cache:
            from google.oauth2 import service_account
            from googleapiclient.discovery import build

            if self._info is None:
                self._info = fetch_credential_info(self._profile, self._cdir)
            creds = service_account.Credentials.from_service_account_info(
                self._info, scopes=[SCOPES[service][1 if write else 0]])
            name, version = API[service]
            self._cache[key] = build(name, version, credentials=creds, cache_discovery=False)
        return self._cache[key]
