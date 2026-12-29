"""WEB group tools: web_search, web_fetch."""

from __future__ import annotations

import ipaddress
import logging
import socket
from html.parser import HTMLParser
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx

from mas_core.protocols.enums import AgentRole
from mas_tools_sdk.base import BaseTool
from mas_tools_sdk.groups import ToolGroup

logger = logging.getLogger(__name__)

_BLOCKED_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1", "169.254.169.254"}
_BLOCKED_SUFFIXES = (".local", ".internal", ".corp", ".lan", ".home", ".intranet")

# Fixed search backends; the query only ever travels as a URL-encoded
# ``q`` parameter, never as a host/path, so no new SSRF surface is added:
# every URL is a compile-time constant passed through the same
# ``_validate_public_url`` egress guard web_fetch uses before dialling.
_DDG_LITE_URL = "https://lite.duckduckgo.com/lite/"
_DDG_HTML_URL = "https://html.duckduckgo.com/html/"
_DDG_IA_URL = "https://api.duckduckgo.com/"
_SEARCH_USER_AGENT = "Mozilla/5.0 (compatible; AIAT/1.0)"
# web_fetch truncates text to 10k/50k chars after download; a search
# results page is far smaller than this, so cap the bytes fed to the
# parser at the same order of magnitude instead of parsing unbounded HTML.
_SEARCH_MAX_BYTES = 64 * 1024
_SEARCH_MAX_RESULTS_CAP = 10


def _is_non_public_ip(value: str) -> bool:
    ip = ipaddress.ip_address(value)
    return not ip.is_global


def _validate_public_url(url: str) -> None:
    if not url:
        raise ValueError("url is required")

    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("url must use http or https")

    hostname = parsed.hostname or ""
    lowered = hostname.lower()
    if lowered in _BLOCKED_HOSTS:
        raise ValueError(f"URL blocked: {hostname} is not allowed")
    if any(lowered.endswith(suffix) for suffix in _BLOCKED_SUFFIXES):
        raise ValueError(f"URL blocked: {hostname} matches a blocked internal domain suffix")

    try:
        if _is_non_public_ip(hostname):
            raise ValueError(f"URL blocked: {hostname} is a private/internal address")
    except ValueError as exc:
        if "URL blocked" in str(exc):
            raise

    try:
        for info in socket.getaddrinfo(hostname, None, socket.AF_UNSPEC, socket.SOCK_STREAM):
            if _is_non_public_ip(info[4][0]):
                raise ValueError(
                    f"URL blocked: {hostname} resolves to a private address ({info[4][0]})"
                )
    except socket.gaierror:
        # Fail closed when the hostname cannot be resolved now.  Allowing the
        # request to proceed would let a later DNS answer select a private
        # address after this boundary check (the browser tool uses the same
        # invariant).
        raise ValueError(f"URL blocked: {hostname} could not be resolved") from None


def _decode_ddg_url(href: str) -> str:
    """Resolve a DDG result href to the real target URL.

    html/lite results link through ``//duckduckgo.com/l/?uddg=<urlenc>``;
    ``parse_qs`` already percent-decodes the ``uddg`` value. Other
    protocol-relative hrefs gain an ``https:`` scheme; anything else is
    returned unchanged.
    """
    if not href:
        return ""
    uddg = parse_qs(urlparse(href).query).get("uddg", [None])[0]
    if uddg:
        return uddg
    if href.startswith("//"):
        return f"https:{href}"
    return href


def _collapse_ws(text: str) -> str:
    return " ".join(text.split())


class _DdgResultsParser(HTMLParser):
    """Extract title/url/snippet triples from DDG lite or html markup.

    lite: ``<a class='result-link' href=...>`` followed by
    ``<td class='result-snippet'>``. html: ``<a class="result__a">``
    followed by ``<a class="result__snippet">`` (sometimes nested in a
    snippet cell). Both are handled by class, not document structure.
    """

    def __init__(self, limit: int) -> None:
        super().__init__(convert_charrefs=True)
        self.results: list[dict[str, str]] = []
        self._limit = limit
        self._current: dict[str, str] | None = None
        self._capture: str | None = None
        self._capture_tag = ""
        self._buf: list[str] = []

    def _flush_current(self) -> None:
        if (
            self._current is not None
            and len(self.results) < self._limit
            and (self._current["title"] or self._current["url"])
        ):
            self.results.append(self._current)
        self._current = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = dict(attrs)
        classes = set((attr.get("class") or "").split())
        if tag == "a" and classes & {"result-link", "result__a"}:
            self._flush_current()
            self._current = {
                "title": "",
                "url": _decode_ddg_url(attr.get("href") or ""),
                "snippet": "",
            }
            self._capture, self._capture_tag, self._buf = "title", tag, []
        elif classes & {"result-snippet", "result__snippet"} and self._capture != "snippet":
            if self._current is None:
                self._current = {"title": "", "url": "", "snippet": ""}
            self._capture, self._capture_tag, self._buf = "snippet", tag, []

    def handle_data(self, data: str) -> None:
        if self._capture:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self._capture and tag == self._capture_tag and self._current is not None:
            self._current[self._capture] = _collapse_ws("".join(self._buf))
            finished_snippet = self._capture == "snippet"
            self._capture, self._buf = None, []
            if finished_snippet:
                self._flush_current()

    def close(self) -> None:  # noqa: D102 - stdlib override
        super().close()
        if self._capture and self._current is not None:
            self._current[self._capture] = _collapse_ws("".join(self._buf))
            self._capture = None
        self._flush_current()


def _parse_ddg_results(html_text: str, limit: int) -> list[dict[str, str]]:
    parser = _DdgResultsParser(limit)
    parser.feed(html_text[:_SEARCH_MAX_BYTES])
    parser.close()
    return parser.results


def _parse_ia_results(data: dict[str, Any], limit: int) -> list[dict[str, str]]:
    """Flatten IA ``RelatedTopics`` (incl. named topic groups) to results."""
    results: list[dict[str, str]] = []
    abstract = data.get("AbstractText") or ""
    if abstract and data.get("AbstractURL"):
        text = str(abstract)
        results.append(
            {
                "title": text.split(" - ")[0] if " - " in text else text,
                "url": str(data["AbstractURL"]),
                "snippet": text,
            }
        )

    def _walk(items: Any) -> None:
        for item in items or []:
            if not isinstance(item, dict):
                continue
            if "Topics" in item:
                _walk(item.get("Topics"))
                continue
            if len(results) >= limit:
                return
            text = item.get("Text", "") or ""
            results.append(
                {
                    "title": text.split(" - ")[0] if " - " in text else text,
                    "url": item.get("FirstURL", "") or "",
                    "snippet": text,
                }
            )

    _walk(data.get("RelatedTopics"))
    return results[:limit]


def _clamp_max_results(value: Any) -> int:
    try:
        count = int(value)
    except (TypeError, ValueError):
        count = 5
    return max(0, min(count, _SEARCH_MAX_RESULTS_CAP))


class WebSearchTool(BaseTool):
    name = "web_search"
    side_effect = False
    group = ToolGroup.KPI_UTILITY
    description = "Search the web via a search API and return top results."
    allowed_roles = [
        AgentRole.ORCHESTRATOR,
        AgentRole.EXECUTIVE,
        AgentRole.C_SUITE,
        AgentRole.ADMIN,
        AgentRole.WORKER,
    ]
    cache_ttl_seconds = 60
    idempotent = True
    max_concurrency = 3

    async def execute(self, **kwargs: Any) -> Any:
        query = kwargs.get("query", "")
        max_results = _clamp_max_results(kwargs.get("max_results", 5))

        if not query:
            raise ValueError("query is required")

        results: list[dict[str, str]] = []
        # One request per backend per tool call, in fallback order:
        # lite (real results for natural-language queries) -> html ->
        # Instant Answer (definitional entries only; HTTP 200 with an
        # empty RelatedTopics list for most natural-language queries).
        any_success = False
        last_error: Exception | None = None
        try:
            async with httpx.AsyncClient(
                timeout=15.0,
                headers={"User-Agent": _SEARCH_USER_AGENT},
            ) as client:
                for backend_url in (_DDG_LITE_URL, _DDG_HTML_URL):
                    try:
                        _validate_public_url(backend_url)
                        resp = await client.get(backend_url, params={"q": query})
                        resp.raise_for_status()
                        if getattr(resp, "is_redirect", False):
                            raise httpx.HTTPError(f"Unexpected redirect from {backend_url}")
                    except (httpx.HTTPError, ValueError) as e:
                        last_error = e
                        logger.warning(
                            "web_search_backend_failed",
                            extra={"query": query, "backend": backend_url, "error": str(e)},
                        )
                        continue
                    any_success = True
                    html_text = getattr(resp, "text", "") or ""
                    results = _parse_ddg_results(html_text, max_results)
                    if results:
                        break

                if not results:
                    try:
                        _validate_public_url(_DDG_IA_URL)
                        resp = await client.get(
                            _DDG_IA_URL,
                            params={
                                "q": query,
                                "format": "json",
                                "no_html": 1,
                                "skip_disambig": 1,
                            },
                        )
                        resp.raise_for_status()
                        if getattr(resp, "is_redirect", False):
                            raise httpx.HTTPError(f"Unexpected redirect from {_DDG_IA_URL}")
                        any_success = True
                        results = _parse_ia_results(resp.json(), max_results)
                    except (httpx.HTTPError, ValueError) as e:
                        last_error = e
                        logger.warning(
                            "web_search_backend_failed",
                            extra={"query": query, "backend": _DDG_IA_URL, "error": str(e)},
                        )
        except httpx.HTTPError as e:
            logger.error("web_search_error", extra={"query": query, "error": str(e)}, exc_info=True)
            raise RuntimeError(f"Web search failed: {e}") from e

        if not results and not any_success:
            # Every backend failed (network/HTTP): an explicit error the
            # registry surfaces as success=false, never a silent empty.
            logger.error(
                "web_search_error",
                extra={"query": query, "error": str(last_error)},
            )
            raise RuntimeError(f"Web search failed: {last_error}") from last_error

        payload: dict[str, Any] = {
            "query": query,
            "results": results,
            "count": len(results),
        }
        if not results:
            # Backends answered but held nothing for this query. That is
            # not a search error, but a silent empty success just makes
            # the calling model burn its loop on reworded retries.
            # Surface the emptiness explicitly so it can adapt
            # (shorter terms, or web_fetch of a known URL).
            payload["no_results"] = True
            payload["warning"] = (
                "No results: web search returned an empty result set for "
                "this query. Try shorter or reworded query terms, or "
                "fetch a known URL with web_fetch."
            )
        return payload


class WebFetchTool(BaseTool):
    name = "web_fetch"
    side_effect = False
    group = ToolGroup.KPI_UTILITY
    description = "Fetch the contents of a URL and return text/HTML."
    allowed_roles = [
        AgentRole.ORCHESTRATOR,
        AgentRole.EXECUTIVE,
        AgentRole.C_SUITE,
        AgentRole.ADMIN,
        AgentRole.WORKER,
    ]
    cache_ttl_seconds = 60
    idempotent = True
    max_concurrency = 3

    async def execute(self, **kwargs: Any) -> Any:
        url = kwargs.get("url", "")
        extract_text = kwargs.get("extract_text", True)

        if not url:
            raise ValueError("url is required")
        _validate_public_url(url)

        try:
            async with httpx.AsyncClient(
                timeout=30.0,
                follow_redirects=False,
                headers={"User-Agent": "Mozilla/5.0 (compatible; AIAT/1.0)"},
            ) as client:
                current_url = url
                for _redirect in range(6):
                    _validate_public_url(current_url)
                    resp = await client.get(current_url)
                    if not resp.is_redirect:
                        break
                    location = resp.headers.get("location")
                    if not location:
                        raise RuntimeError("Redirect response did not include a location")
                    current_url = str(resp.url.join(location))
                else:
                    raise RuntimeError("Too many redirects")
                resp.raise_for_status()

                content_type = resp.headers.get("content-type", "")
                content = resp.text

                result = {
                    "url": str(resp.url),
                    "status_code": resp.status_code,
                    "content_type": content_type,
                }

                if "text/html" in content_type and extract_text:
                    import re

                    clean = re.sub(
                        r"<script[^>]*>.*?</script>", "", content, flags=re.DOTALL | re.IGNORECASE
                    )
                    clean = re.sub(
                        r"<style[^>]*>.*?</style>", "", clean, flags=re.DOTALL | re.IGNORECASE
                    )
                    clean = re.sub(r"<[^>]+>", " ", clean)
                    clean = re.sub(r"\s+", " ", clean).strip()
                    result["content"] = clean[:10000]
                    result["truncated"] = len(clean) > 10000
                else:
                    result["content"] = content[:50000]
                    result["truncated"] = len(content) > 50000

                return result
        except httpx.HTTPError as e:
            logger.error("web_fetch_error", extra={"url": url, "error": str(e)}, exc_info=True)
            raise RuntimeError(f"Web fetch failed: {e}") from e
