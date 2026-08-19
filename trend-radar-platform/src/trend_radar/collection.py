from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import json
import re
import socket
import time
import urllib.robotparser
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from .models import DocumentRecord
from .provenance import ProvLedger


class CollectionDenied(PermissionError):
    pass


@dataclass
class ResearchPolicy:
    purpose: str = "research-only"
    banner: str = "SCRAPING / DATA COLLECTION FOR RESEARCH PURPOSES ONLY"
    html_scraping_enabled: bool = False
    obey_robots_txt: bool = True
    require_terms_note: bool = True
    allow_private_networks: bool = False
    requests_per_minute_per_domain: int = 10
    max_response_bytes: int = 5_000_000
    allowed_schemes: tuple[str, ...] = ("https",)
    blocked_content_types: tuple[str, ...] = ("application/octet-stream", "application/x-executable")
    html_allowed_domains: tuple[str, ...] = ()

    @classmethod
    def from_config(cls, data: dict[str, Any]) -> "ResearchPolicy":
        known = {key: value for key, value in data.items() if key in cls.__dataclass_fields__}
        for key in ("allowed_schemes", "blocked_content_types", "html_allowed_domains"):
            if key in known:
                known[key] = tuple(known[key])
        return cls(**known)


class DomainRateLimiter:
    def __init__(self, rpm: int):
        self.interval = 60.0 / max(rpm, 1)
        self.last: dict[str, float] = {}
        self.lock = asyncio.Lock()

    async def wait(self, domain: str) -> None:
        async with self.lock:
            now = time.monotonic()
            delay = self.interval - (now - self.last.get(domain, 0.0))
            if delay > 0:
                await asyncio.sleep(delay)
            self.last[domain] = time.monotonic()


class ResearchCollector:
    def __init__(self, policy: ResearchPolicy, contact_email: str, ledger: ProvLedger):
        self.policy = policy
        self.contact_email = contact_email
        self.ledger = ledger
        self.limiter = DomainRateLimiter(policy.requests_per_minute_per_domain)
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}

    def _assert_public_host(self, hostname: str) -> None:
        if self.policy.allow_private_networks:
            return
        try:
            infos = socket.getaddrinfo(hostname, None)
        except socket.gaierror as exc:
            raise CollectionDenied(f"Cannot resolve host: {hostname}") from exc
        for info in infos:
            address = ipaddress.ip_address(info[4][0])
            if address.is_private or address.is_loopback or address.is_link_local or address.is_reserved:
                raise CollectionDenied("Private, loopback, link-local and reserved targets are blocked")

    async def _allowed_by_robots(self, url: str, client: httpx.AsyncClient, user_agent: str) -> bool:
        parsed = urlparse(url)
        base = f"{parsed.scheme}://{parsed.netloc}"
        if base not in self._robots:
            parser = urllib.robotparser.RobotFileParser()
            robots_url = f"{base}/robots.txt"
            try:
                response = await client.get(robots_url, timeout=10)
                parser.set_url(robots_url)
                parser.parse(response.text.splitlines() if response.status_code < 400 else [])
            except Exception:
                # Fail closed for raw HTML collection.
                parser.parse(["User-agent: *", "Disallow: /"])
            self._robots[base] = parser
        return self._robots[base].can_fetch(user_agent, url)

    async def collect(self, plugin_id: str, config: dict[str, Any]) -> list[DocumentRecord]:
        source_type = str(config.get("source_type", "rss")).lower()
        url = str(config.get("url", "")).strip()
        terms_note = str(config.get("terms_note", "")).strip()
        if not url:
            raise ValueError("source url is required")
        if self.policy.require_terms_note and not terms_note:
            raise CollectionDenied("A terms/licence note is required before collection")
        parsed = urlparse(url)
        if parsed.scheme not in self.policy.allowed_schemes:
            raise CollectionDenied(f"Scheme {parsed.scheme!r} is not allowed")
        if not parsed.hostname:
            raise CollectionDenied("URL has no hostname")
        if source_type == "html":
            if not self.policy.html_scraping_enabled:
                raise CollectionDenied("HTML collection is disabled by the active research-policy layer")
            allowed = {
                domain.lower().lstrip(".")
                for domain in [*self.policy.html_allowed_domains, *(config.get("allowed_domains", []) or [])]
            }
            host = parsed.hostname.lower()
            if not any(host == domain or host.endswith("." + domain) for domain in allowed):
                raise CollectionDenied("HTML collection requires the target domain in an explicit allowlist")
        self._assert_public_host(parsed.hostname)

        user_agent = f"MittelhessenTrendRadar/0.3 research-only contact={self.contact_email}"
        headers = {
            "User-Agent": user_agent,
            "Accept": "application/json, application/rss+xml, application/atom+xml, text/html;q=0.8",
        }
        await self.limiter.wait(parsed.hostname)
        async with httpx.AsyncClient(headers=headers, follow_redirects=True, timeout=30) as client:
            if source_type == "html" and self.policy.obey_robots_txt:
                if not await self._allowed_by_robots(url, client, user_agent):
                    raise CollectionDenied("robots.txt does not permit this research collector")
            response = await client.get(url)
            response.raise_for_status()
            body = response.content
            if len(body) > self.policy.max_response_bytes:
                raise CollectionDenied("Response exceeds configured research collection size limit")
            content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
            blocked = set(self.policy.blocked_content_types) | set(config.get("blocked_content_types", []))
            if content_type in blocked:
                raise CollectionDenied(f"Blocked content type: {content_type}")

        activity = self.ledger.activity(
            "CollectionActivity",
            {
                "plugin": plugin_id,
                "sourceType": source_type,
                "researchPurpose": self.policy.purpose,
                "termsNote": terms_note,
                "httpStatus": response.status_code,
                "contentType": content_type,
            },
        )
        source_agent = self.ledger.agent(
            f"urn:mtr:agent:plugin:{plugin_id}", "software", {"plugin": plugin_id}
        )
        self.ledger.associated(activity, source_agent)
        primary = self.ledger.entity("PrimarySource", url, {"url": url}, uri=url)
        documents = self._parse(source_type, body, url, config, content_type)
        for document in documents:
            document.source_plugin = plugin_id
            document.licence_note = terms_note
            document.sha256 = hashlib.sha256(document.text.encode()).hexdigest()
            entity = self.ledger.entity(
                "RawSnapshot",
                document.text,
                {
                    "documentId": document.id,
                    "title": document.title,
                    "url": document.source_url,
                    "sha256": document.sha256,
                    "researchOnly": True,
                },
            )
            self.ledger.generated(entity, activity)
            self.ledger.primary_source(entity, primary)
            self.ledger.attributed(entity, source_agent)
            document.prov_uri = str(entity)
        self.ledger.save()
        return documents

    def _parse(
        self,
        source_type: str,
        body: bytes,
        url: str,
        config: dict[str, Any],
        content_type: str,
    ) -> list[DocumentRecord]:
        max_items = int(config.get("max_items", 50))
        region = config.get("region", "Mittelhessen")
        if source_type == "rss":
            return self._parse_feed(body, url, region, config, max_items)
        if source_type == "api":
            data = json.loads(body)
            path = str(config.get("items_path", "")).strip()
            items: Any = data
            if path:
                for part in path.split("."):
                    items = items[int(part)] if isinstance(items, list) else items.get(part, [])
            if not isinstance(items, list):
                items = [items]
            title_field = config.get("title_field", "title")
            text_field = config.get("text_field", "description")
            url_field = config.get("url_field", "url")
            return [
                DocumentRecord(
                    source_plugin="",
                    source_url=str(item.get(url_field, url)) if isinstance(item, dict) else url,
                    title=str(item.get(title_field, f"API item {index + 1}"))
                    if isinstance(item, dict)
                    else f"API item {index + 1}",
                    text=str(item.get(text_field, item)) if isinstance(item, dict) else str(item),
                    content_type="application/json",
                    region=region,
                    metadata={"api": url, "raw": item, "tags": config.get("tags", [])},
                )
                for index, item in enumerate(items[:max_items])
            ]
        if source_type == "html":
            soup = BeautifulSoup(body, "html.parser")
            for tag in soup(["script", "style", "nav", "footer", "noscript", "form"]):
                tag.decompose()
            title = soup.title.get_text(" ", strip=True) if soup.title else url
            text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))
            return [
                DocumentRecord(
                    source_plugin="",
                    source_url=url,
                    title=title,
                    text=text,
                    content_type=content_type or "text/html",
                    region=region,
                    metadata={"tags": config.get("tags", [])},
                )
            ]
        raise ValueError("source_type must be api, rss or html")

    @staticmethod
    def _parse_feed(
        body: bytes,
        feed_url: str,
        region: str,
        config: dict[str, Any],
        max_items: int,
    ) -> list[DocumentRecord]:
        root = ET.fromstring(body)
        items = root.findall(".//item")
        is_atom = not items
        if is_atom:
            items = root.findall("{*}entry")
        records: list[DocumentRecord] = []
        for entry in items[:max_items]:
            def text_of(*names: str) -> str:
                for name in names:
                    node = entry.find(name) or entry.find(f"{{*}}{name}")
                    if node is not None and node.text:
                        return node.text.strip()
                return ""

            title = text_of("title") or "Untitled"
            if is_atom:
                link_node = entry.find("{*}link")
                link = link_node.attrib.get("href", feed_url) if link_node is not None else feed_url
            else:
                link = text_of("link") or feed_url
            html = text_of("description", "summary", "content", "content:encoded")
            plain = BeautifulSoup(html, "html.parser").get_text(" ", strip=True)
            published_raw = text_of("pubDate", "published", "updated")
            published = None
            if published_raw:
                try:
                    published = parsedate_to_datetime(published_raw)
                    if published.tzinfo is None:
                        published = published.replace(tzinfo=timezone.utc)
                except Exception:
                    try:
                        published = datetime.fromisoformat(published_raw.replace("Z", "+00:00"))
                    except Exception:
                        pass
            records.append(
                DocumentRecord(
                    source_plugin="",
                    source_url=link,
                    title=title,
                    text=plain,
                    published_at=published,
                    content_type="application/rss+xml" if not is_atom else "application/atom+xml",
                    region=region,
                    metadata={"feed": feed_url, "tags": config.get("tags", [])},
                )
            )
        return records
