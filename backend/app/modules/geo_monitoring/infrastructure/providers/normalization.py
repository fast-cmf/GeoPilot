"""Source URL normalization and stable evidence keys."""

from __future__ import annotations

import hashlib
import ipaddress
import re
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from app.modules.geo_monitoring.infrastructure.providers.contracts import SearchResult


def normalize_public_url(value: str) -> str:
    try:
        parts = urlsplit(value.strip())
        if parts.scheme.lower() not in {"http", "https"}:
            raise ValueError("Unsupported URL scheme")
        if not parts.hostname or parts.username is not None or parts.password is not None:
            raise ValueError("URL must have a public host and no credentials")
        host = parts.hostname.rstrip(".")
        address = None
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            host = host.encode("idna").decode("ascii").lower()
            if all(label.isdigit() for label in host.split(".")):
                raise ValueError("Invalid numeric hostname")
            if (
                not host
                or len(host) > 253
                or not all(
                    label
                    and len(label) <= 63
                    and label[0].isalnum()
                    and label[-1].isalnum()
                    and all(character.isalnum() or character == "-" for character in label)
                    for label in host.split(".")
                )
            ):
                raise ValueError("Invalid hostname")
        port = parts.port
        if port == 0:
            raise ValueError("Invalid URL port")
        if address is not None and address.version == 6:
            host = f"[{host}]"
        if port is not None and not (
            (parts.scheme.lower() == "http" and port == 80)
            or (parts.scheme.lower() == "https" and port == 443)
        ):
            netloc = f"{host}:{port}"
        else:
            netloc = host
        return urlunsplit(
            (parts.scheme.lower(), netloc, parts.path or "/", parts.query, "")
        )
    except (UnicodeError, ValueError) as exc:
        raise ValueError("Invalid public HTTP URL") from exc


def normalize_domain(value: str) -> str:
    host = value.strip().rstrip(".")
    if not host or any(character in host for character in "/:@?#"):
        raise ValueError("Allowed domain must be a hostname without a URL or port")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError("Allowed domain must not be an IP address")
    try:
        normalized = host.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise ValueError("Invalid allowed domain") from exc
    if (
        not normalized
        or len(normalized) > 253
        or re.fullmatch(
            r"(?:0x[0-9a-f]+|[0-9]+)(?:\.(?:0x[0-9a-f]+|[0-9]+))*",
            normalized,
        )
        or not all(
            label
            and len(label) <= 63
            and label[0].isalnum()
            and label[-1].isalnum()
            and all(character.isalnum() or character == "-" for character in label)
            for label in normalized.split(".")
        )
    ):
        raise ValueError("Invalid allowed domain")
    return normalized


def validate_provider_fetch_url(value: str) -> str:
    normalized = normalize_public_url(value)
    if len(normalized) > 8192:
        raise ValueError("Fetch URL length exceeds the provider limit")
    host = urlsplit(normalized).hostname
    if (
        host is None
        or host in {"localhost", "localhost.localdomain"}
        or host.endswith((".local", ".localhost", ".internal", ".test"))
        or re.fullmatch(
            r"(?:0x[0-9a-f]+|[0-9]+)(?:\.(?:0x[0-9a-f]+|[0-9]+))*",
            host,
        )
    ):
        raise ValueError("Fetch target must be a public hostname")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return normalized
    if not address.is_global:
        raise ValueError("Fetch target must be a public address")
    return normalized


def build_source_key(provider_code: str, url: str) -> str:
    normalized = normalize_public_url(url)
    digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    return f"{provider_code}:{digest}"


def build_search_result(
    *,
    provider_code: str,
    url: str,
    title: str | None = None,
    snippet: str | None = None,
    source_id: str | int | None = None,
    published_at: str | None = None,
    rank_score: float | None = None,
    raw_metadata: dict[str, Any] | None = None,
) -> SearchResult:
    normalized = normalize_public_url(url)
    return SearchResult(
        source_key=build_source_key(provider_code, normalized),
        url=normalized,
        title=title,
        snippet=snippet,
        source_id=str(source_id) if source_id is not None else None,
        published_at=published_at,
        rank_score=rank_score,
        raw_metadata=raw_metadata or {},
    )
