import ssl
from typing import Any

import aiohttp

from consul import Timeout, base

__all__ = ["Consul"]


class HTTPClient(base.HTTPClient):
    """Asyncio adapter for python consul using aiohttp library"""

    def __init__(self, *args, loop=None, connections_limit=None, connections_timeout=None, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.loop = loop
        connector_kwargs: dict[str, Any] = {}
        if connections_limit:
            connector_kwargs["limit"] = connections_limit
        if self.verify:
            ssl_context = ssl.create_default_context()
            if self.cert:
                if isinstance(self.cert, tuple):
                    ssl_context.load_cert_chain(*self.cert)
                else:
                    ssl_context.load_cert_chain(self.cert)
            if isinstance(self.verify, str):
                ssl_context.load_verify_locations(self.verify)
            connector_kwargs["ssl_context"] = ssl_context
        connector = aiohttp.TCPConnector(loop=self.loop, verify_ssl=bool(self.verify), **connector_kwargs)
        session_kwargs: dict[str, Any] = {}
        if connections_timeout:
            timeout = aiohttp.ClientTimeout(total=connections_timeout)
            session_kwargs["timeout"] = timeout
        self._session = aiohttp.ClientSession(connector=connector, **session_kwargs)

    async def _request(
        self,
        callback,
        method,
        uri,
        headers: dict[str, str] | None,
        data=None,
        connections_timeout=None,
        raw: bool = False,
    ):
        session_kwargs: dict[str, Any] = {}
        if connections_timeout:
            timeout = aiohttp.ClientTimeout(total=connections_timeout)
            session_kwargs["timeout"] = timeout
        resp = await self._session.request(method, uri, headers=headers, data=data, **session_kwargs)
        # raw=True keeps the response as bytes (e.g. the gzip archive returned by
        # GET /v1/snapshot) instead of decoding it as UTF-8 text, which would corrupt it.
        body = await resp.read() if raw else await resp.text(encoding="utf-8")
        if resp.status == 599:
            raise Timeout
        r = base.Response(resp.status, resp.headers, body)
        return callback(r)

    def get(
        self,
        callback,
        path,
        params=None,
        headers: dict[str, str] | None = None,
        raw: bool = False,
        connections_timeout=None,
    ):
        uri = self.uri(path, params)
        return self._request(callback, "GET", uri, headers=headers, connections_timeout=connections_timeout, raw=raw)

    def put(
        self,
        callback,
        path,
        params=None,
        data: str | bytes = "",
        headers: dict[str, str] | None = None,
        connections_timeout=None,
    ):
        uri = self.uri(path, params)
        return self._request(callback, "PUT", uri, headers=headers, data=data, connections_timeout=connections_timeout)

    def delete(
        self,
        callback,
        path,
        params=None,
        data: str | bytes = "",
        headers: dict[str, str] | None = None,
        connections_timeout=None,
    ):
        uri = self.uri(path, params)
        return self._request(
            callback, "DELETE", uri, headers=headers, data=data, connections_timeout=connections_timeout
        )

    def post(
        self,
        callback,
        path,
        params=None,
        data: str = "",
        headers: dict[str, str] | None = None,
        connections_timeout=None,
    ):
        uri = self.uri(path, params)
        return self._request(callback, "POST", uri, headers=headers, data=data, connections_timeout=connections_timeout)

    def close(self):
        return self._session.close()


class Consul(base.Consul):
    def __init__(self, *args, loop=None, connections_limit=None, connections_timeout=None, **kwargs) -> None:
        self.loop = loop
        self.connections_limit = connections_limit
        self.connections_timeout = connections_timeout
        super().__init__(*args, **kwargs)

    def http_connect(self, host: str, port: int, scheme, verify: bool | str = True, cert=None):
        return HTTPClient(
            host,
            port,
            scheme,
            loop=self.loop,
            connections_limit=self.connections_limit,
            connections_timeout=self.connections_timeout,
            verify=verify,
            cert=cert,
        )

    def close(self):
        """Close all opened http connections"""
        return self.http.close()
