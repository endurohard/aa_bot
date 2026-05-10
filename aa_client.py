"""
HTTP-клиент к aa.mts.ru API.
Использует urllib через asyncio.to_thread — aiohttp не осиливает
медленное (~45 с) SSL-рукопожатие этого сервера.
"""
import asyncio
import json
import ssl
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from typing import Any

from config import Config


class AAClientError(Exception):
    pass


def _make_ssl_ctx() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


_SSL_CTX = _make_ssl_ctx()


class AAClient:
    def __init__(self, cfg: Config) -> None:
        self._api_key = cfg.api_key
        self._domain = cfg.domain
        self._trunk_id = cfg.trunk_id
        self._base_url = cfg.base_url

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self._api_key}", "Accept": "application/json"}

    def _sync_get(self, path: str, params: dict | None) -> Any:
        url = self._base_url + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers=self._headers())
        try:
            with urllib.request.urlopen(req, timeout=60, context=_SSL_CTX) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as exc:
            raise AAClientError(f"HTTP {exc.code}: {exc.read()[:200]}") from exc

    def _sync_get_bytes(self, path: str, params: dict | None) -> bytes:
        url = self._base_url + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers=self._headers())
        try:
            with urllib.request.urlopen(req, timeout=120, context=_SSL_CTX) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            raise AAClientError(f"HTTP {exc.code}: {exc.read()[:200]}") from exc

    async def _get(self, path: str, params: dict | None = None) -> Any:
        return await asyncio.to_thread(self._sync_get, path, params)

    async def _get_bytes(self, path: str, params: dict | None = None) -> bytes:
        return await asyncio.to_thread(self._sync_get_bytes, path, params)

    # ── Транки ──────────────────────────────────────────────────────────────

    async def get_trunks(self) -> list[dict]:
        return await self._get("/trunks/all", {"Domain": self._domain})

    async def get_trunk_params(self, trunk_id: str | None = None) -> dict:
        return await self._get("/trunks/params", {
            "Domain": self._domain,
            "TrunkId": trunk_id or self._trunk_id,
        })

    # ── Статистика ──────────────────────────────────────────────────────────

    async def get_statistics(self, days: int = 7, limit: int = 200, offset: int = 0) -> list[dict]:
        end = datetime.now()
        begin = end - timedelta(days=days)
        return await self._get("/trunks/statistics", {
            "Domain": self._domain,
            "TrunkId": self._trunk_id,
            "Begin": begin.strftime("%Y-%m-%dT00:00:00"),
            "End": end.strftime("%Y-%m-%dT23:59:59"),
            "Limit": limit,
            "Offset": offset,
        })

    # ── Запись разговора ────────────────────────────────────────────────────

    async def get_record(self, call_id: int, fmt: str = "mp3") -> bytes:
        return await self._get_bytes("/trunks/record", {
            "Domain": self._domain,
            "TrunkId": self._trunk_id,
            "CallId": call_id,
            "Type": fmt,
        })

    # ── STT ─────────────────────────────────────────────────────────────────

    async def get_stt(self, call_id: int) -> dict:
        return await self._get("/stt/result", {
            "Domain": self._domain,
            "TrunkId": self._trunk_id,
            "CallId": call_id,
        })

    # ── Агенты ──────────────────────────────────────────────────────────────

    async def get_agents(self) -> list[dict]:
        return await self._get("/agents/all", {"Domain": self._domain})

    async def get_agent_params(self, agent_id: str) -> dict:
        return await self._get("/agents/params", {
            "Domain": self._domain,
            "AgentId": agent_id,
        })

    # ── Очереди ─────────────────────────────────────────────────────────────

    async def get_queues(self) -> list[dict]:
        return await self._get("/queues/all", {"Domain": self._domain})

    # ── Многоканальные номера ────────────────────────────────────────────────

    async def get_uns(self) -> list[dict]:
        return await self._get("/uns/all", {"Domain": self._domain})

    # ── Звуковые файлы ──────────────────────────────────────────────────────

    async def get_wav_list(self, phone: str) -> list[dict]:
        return await self._get("/uns/wav/list", {
            "Domain": self._domain,
            "Phone": phone,
        })
