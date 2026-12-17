"""Small, Python 3.12-compatible client for the Daikin ONECTA cloud API.

Credentials stay in the user's Secret DAIKIN.txt file. OAuth tokens are stored
encrypted with Windows DPAPI in the current user's LocalAppData directory.
"""
from __future__ import annotations

import asyncio
import ctypes
import json
import os
import re
import shutil
import time
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any

import aiohttp

DEFAULT_API = "https://api.onecta.daikineurope.com"
DEFAULT_TOKEN = "https://idp.onecta.daikineurope.com/v1/oidc/token"
AUTHORIZE_URL = "https://idp.onecta.daikineurope.com/v1/oidc/authorize"
SCOPE = "openid onecta:basic.integration"


class DaikinError(RuntimeError):
    """Safe-to-display Daikin connection or API error."""


class AuthorizationRequired(DaikinError):
    pass


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]


def _dpapi(data: bytes, decrypt: bool = False) -> bytes:
    if os.name != "nt":
        raise DaikinError("Le stockage protégé des jetons nécessite Windows.")
    source = ctypes.create_string_buffer(data)
    incoming = _Blob(len(data), ctypes.cast(source, ctypes.POINTER(ctypes.c_ubyte)))
    outgoing = _Blob()
    crypt = ctypes.WinDLL("Crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("Kernel32", use_last_error=True)
    if decrypt:
        crypt.CryptUnprotectData.argtypes = [ctypes.POINTER(_Blob), ctypes.POINTER(ctypes.c_wchar_p), ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(_Blob)]
        crypt.CryptUnprotectData.restype = ctypes.c_bool
        ok = crypt.CryptUnprotectData(ctypes.byref(incoming), None, None, None, None, 1, ctypes.byref(outgoing))
    else:
        crypt.CryptProtectData.argtypes = [ctypes.POINTER(_Blob), ctypes.c_wchar_p, ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(_Blob)]
        crypt.CryptProtectData.restype = ctypes.c_bool
        ok = crypt.CryptProtectData(ctypes.byref(incoming), "Ziskbit Daikin tokens", None, None, None, 1, ctypes.byref(outgoing))
    if not ok:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(outgoing.pbData, outgoing.cbData)
    finally:
        kernel.LocalFree.argtypes = [ctypes.c_void_p]
        kernel.LocalFree.restype = ctypes.c_void_p
        kernel.LocalFree(outgoing.pbData)


class DaikinClient:
    """OAuth and REST adapter; methods never print token or credential data."""

    def __init__(self, project_root: Path | None = None, secret_file: Path | None = None):
        self.root = project_root or Path(__file__).resolve().parents[1]
        self.config_path = self.root / "config" / "daikin_onecta_config.json"
        self.secret_file = secret_file or Path.home() / "Documents" / "Secret DAIKIN.txt"
        _appdata = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        _ancien = _appdata / "FloppyNexus"
        if _ancien.is_dir() and not (_appdata / "Ziskbit").exists():
            try:
                shutil.copytree(_ancien, _appdata / "Ziskbit")
            except OSError:
                pass
        self.token_path = _appdata / "Ziskbit" / "Daikin" / "tokens.dpapi"
        self.config = self._read_config()

    def _read_config(self) -> dict[str, Any]:
        try:
            raw = self.config_path.read_text(encoding="utf-8-sig")
            data, _end = json.JSONDecoder().raw_decode(raw.lstrip())
            if not isinstance(data, dict):
                raise ValueError("La configuration doit être un objet JSON.")
            return data
        except FileNotFoundError:
            return {}
        except (json.JSONDecodeError, ValueError) as exc:
            raise DaikinError(f"Configuration Daikin illisible : {exc}") from exc

    def credentials(self) -> dict[str, str]:
        try:
            raw = self.secret_file.read_text(encoding="utf-8-sig")
        except OSError as exc:
            raise DaikinError("Fichier Secret DAIKIN.txt introuvable. Vérifie son emplacement dans les réglages.") from exc
        values: dict[str, str] = {}
        for line in raw.splitlines():
            match = re.match(r"^\s*(client\s*id|client\s*secret|reference\s*id|ref\s*id)\s*[:=]\s*(.*?)\s*$", line, re.I)
            if match:
                key = re.sub(r"\s+", "", match.group(1)).casefold()
                value = match.group(2).strip().strip("\"'")
                if key == "clientid": values["client_id"] = value
                elif key == "clientsecret": values["client_secret"] = value
                else: values["reference_id"] = value
        missing = [k for k in ("client_id", "client_secret", "reference_id") if not values.get(k)]
        if missing:
            raise DaikinError("Secret DAIKIN.txt doit contenir Client ID, Client Secret et Reference ID.")
        return values

    def authorization_url(self, redirect_uri: str, state: str) -> str:
        credentials = self.credentials()
        query = urllib.parse.urlencode({
            "response_type": "code", "client_id": credentials["client_id"],
            "redirect_uri": redirect_uri, "scope": self.config.get("scope", SCOPE), "state": state,
        })
        return f"{AUTHORIZE_URL}?{query}"

    def open_authorization(self, redirect_uri: str, state: str) -> None:
        webbrowser.open(self.authorization_url(redirect_uri, state))

    async def exchange_callback(self, callback_url: str, redirect_uri: str, expected_state: str) -> None:
        parsed = urllib.parse.urlparse(callback_url.strip())
        query = urllib.parse.parse_qs(parsed.query)
        # My Home Assistant may wrap the OAuth callback as
        # /redirect/_change/?redirect=oauth%2F%3Fcode%3D...%26state%3D...
        # parse_qs decodes that parameter once; parse its inner query too.
        if not (query.get("code") or [None])[0] and (query.get("redirect") or [None])[0]:
            nested = urllib.parse.urlparse(query["redirect"][0])
            query = urllib.parse.parse_qs(nested.query)
        code = (query.get("code") or [None])[0]
        state = (query.get("state") or [None])[0]
        if not code or state != expected_state:
            raise DaikinError("Le lien de retour ne contient pas le code attendu ou son état ne correspond pas.")
        credentials = self.credentials()
        data = await self._post_form(DEFAULT_TOKEN, {
            "grant_type": "authorization_code", "client_id": credentials["client_id"],
            "client_secret": credentials["client_secret"], "code": code, "redirect_uri": redirect_uri,
        })
        self._save_tokens(data)

    def _load_tokens(self) -> dict[str, Any]:
        if not self.token_path.exists():
            return {}
        try:
            return json.loads(_dpapi(self.token_path.read_bytes(), decrypt=True).decode("utf-8"))
        except Exception as exc:
            raise DaikinError("Le cache OAuth Daikin est illisible; reconnecte le compte Onecta.") from exc

    def _save_tokens(self, tokens: dict[str, Any]) -> None:
        old = self._load_tokens()
        merged = {**old, **tokens}
        if not merged.get("refresh_token"):
            raise DaikinError("Daikin n'a pas fourni de refresh token; autorisation incomplète.")
        merged["expires_at"] = time.time() + int(merged.get("expires_in", 3600))
        self.token_path.parent.mkdir(parents=True, exist_ok=True)
        self.token_path.write_bytes(_dpapi(json.dumps(merged).encode("utf-8")))

    async def _post_form(self, url: str, form: dict[str, str]) -> dict[str, Any]:
        timeout = aiohttp.ClientTimeout(total=30)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(url, data=form) as response:
                    if response.status >= 400:
                        raise DaikinError(f"Daikin OAuth a répondu HTTP {response.status}.")
                    payload = await response.json(content_type=None)
        except DaikinError:
            raise
        except Exception as exc:
            raise DaikinError(f"Connexion OAuth impossible ({type(exc).__name__}).") from exc
        if not isinstance(payload, dict):
            raise DaikinError("Réponse OAuth Daikin invalide.")
        return payload

    async def _access_token(self, force: bool = False) -> str:
        tokens = self._load_tokens()
        if not force and tokens.get("access_token") and tokens.get("expires_at", 0) > time.time() + 90:
            return str(tokens["access_token"])
        refresh = tokens.get("refresh_token")
        if not refresh:
            raise AuthorizationRequired("Le compte Onecta doit être autorisé une première fois.")
        credentials = self.credentials()
        data = await self._post_form(DEFAULT_TOKEN, {
            "grant_type": "refresh_token", "client_id": credentials["client_id"],
            "client_secret": credentials["client_secret"], "refresh_token": str(refresh),
        })
        self._save_tokens(data)
        result = self._load_tokens().get("access_token")
        if not result:
            raise DaikinError("Le renouvellement OAuth n'a renvoyé aucun jeton d'accès.")
        return str(result)

    async def request(self, method: str, path: str, body: Any = None, retry_auth: bool = True) -> Any:
        credentials = self.credentials()
        token = await self._access_token()
        url = DEFAULT_API + path
        timeout = aiohttp.ClientTimeout(total=30)
        headers = {"Authorization": f"Bearer {token}", "x-api-key": credentials["reference_id"], "Accept": "application/json"}
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.request(method, url, json=body, headers=headers) as response:
                    status = response.status
                    payload = await response.text()
                    if status == 401 and retry_auth:
                        await self._access_token(force=True)
                        return await self.request(method, path, body, retry_auth=False)
                    if status == 429:
                        raise DaikinError("Limite quotidienne Daikin atteinte (HTTP 429); attends avant de réessayer.")
                    if status >= 400:
                        raise DaikinError(f"API Daikin HTTP {status} ({method} {path}).")
                    if status == 204 or not payload:
                        return None
                    return json.loads(payload)
        except DaikinError:
            raise
        except Exception as exc:
            raise DaikinError(f"Requête Daikin impossible ({type(exc).__name__}).") from exc

    async def get_devices(self) -> list[dict[str, Any]]:
        data = await self.request("GET", "/v1/gateway-devices")
        if not isinstance(data, list):
            raise DaikinError("La réponse Daikin ne contient pas une liste d'appareils.")
        return [item for item in data if isinstance(item, dict)]

    async def patch_characteristic(self, device_id: str, point_id: str, characteristic: str, value: Any, path: str | None = None) -> None:
        body: dict[str, Any] = {"value": value}
        if path:
            body["path"] = path
        await self.request("PATCH", f"/v1/gateway-devices/{device_id}/management-points/{point_id}/characteristics/{characteristic}", body)

    async def put_management_point(self, device_id: str, point_id: str, resource: str, body: Any) -> Any:
        return await self.request("PUT", f"/v1/gateway-devices/{device_id}/management-points/{point_id}/{resource}", body)

