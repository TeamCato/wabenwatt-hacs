"""Minimal client for the Wabenwatt report endpoint."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import aiohttp

from .const import (
    CLIENT_HEADER,
    CLIENT_MARKER,
    CONTEXT_URL,
    DEVICE_TYPE_BY_API_VALUE,
    DEVICE_TYPE_SITE,
    REPORT_URL,
    REQUEST_TIMEOUT_SECONDS,
    SOURCE_TYPE_BATTERY,
    SOURCE_TYPE_METER,
    WHOAMI_URL,
)

# whoami's id field per device type; a plant is the default (older APIs).
_ID_FIELD_BY_TYPE: dict[str, str] = {
    SOURCE_TYPE_BATTERY: "batteryId",
    SOURCE_TYPE_METER: "meterId",
    DEVICE_TYPE_SITE: "siteId",
}


class WabenwattError(Exception):
    """Base class for report failures."""


class CannotConnectError(WabenwattError):
    """Network failure, timeout or an unexpected server response."""


class InvalidTokenError(WabenwattError):
    """401: the plant token is unknown or revoked."""


class RateLimitedError(WabenwattError):
    """429: too many requests for this plant."""


class ReportRejectedError(WabenwattError):
    """A 4xx answer carrying an API error code (REPORT_REJECTED, ...)."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(f"{status} {code}: {message}")
        self.status = status
        self.code = code
        self.message = message


@dataclass(frozen=True)
class DeviceInfo:
    """What the token implies about its device; the API sends nothing else.

    Since batteries became their own device, whoami answers with a
    `deviceType` and either a plantId or a batteryId. An older API answers
    without the field — treated as a plant, which is what it was.

    `device_type` is already translated into the integration's own vocabulary
    (SOURCE_TYPE_*, or DEVICE_TYPE_SITE), never the raw API value — see
    DEVICE_TYPE_BY_API_VALUE. `site_id` is None on an API from before sites.
    """

    device_type: str
    device_id: str
    name: str
    site_id: str | None = None


@dataclass(frozen=True)
class CellFigures:
    """The device's Wabe (res 6) or region (res 5) as the owner sees it."""

    h3: str
    name: str | None
    plants: int
    # None where the website shows the owner only a range.
    power_w: float | None
    # Only for the Wabe; None for regions and below the energy threshold.
    energy_today_wh: float | None = None


@dataclass(frozen=True)
class Totals:
    """Live sums of a country or of the whole platform."""

    power_w: float
    active_plants: int
    energy_today_wh: float
    code: str | None = None


@dataclass(frozen=True)
class Neighbourhood:
    """Today's neighbourhood ranking; rank is None below min_participants."""

    rank: int | None
    participants: int
    min_participants: int


@dataclass(frozen=True)
class SiteContext:
    """GET /report/context. None means "nothing published", never zero."""

    hex: CellFigures | None
    region: CellFigures | None
    country: Totals | None
    platform: Totals
    neighbourhood: Neighbourhood | None


def _opt_number(value: Any) -> float | None:
    return None if value is None else float(value)


def _cell(body: Any) -> CellFigures | None:
    if body is None:
        return None
    return CellFigures(
        h3=str(body["h3"]),
        name=None if body.get("name") is None else str(body["name"]),
        plants=int(body["plants"]),
        power_w=_opt_number(body.get("powerW")),
        energy_today_wh=_opt_number(body.get("energyTodayWh")),
    )


def _totals(body: Any) -> Totals | None:
    if body is None:
        return None
    return Totals(
        power_w=float(body["powerW"]),
        active_plants=int(body["activePlants"]),
        energy_today_wh=float(body["energyTodayWh"]),
        code=None if body.get("code") is None else str(body["code"]),
    )


def parse_context(body: Any) -> SiteContext:
    """Read the context body; raises CannotConnectError on any other shape."""
    if not isinstance(body, dict):
        raise CannotConnectError("malformed context response")
    try:
        platform = _totals(body["platform"])
        if platform is None:
            raise CannotConnectError("malformed context response")
        hood = body.get("neighbourhood")
        return SiteContext(
            hex=_cell(body.get("hex")),
            region=_cell(body.get("region")),
            country=_totals(body.get("country")),
            platform=platform,
            neighbourhood=None
            if hood is None
            else Neighbourhood(
                rank=None if hood.get("rank") is None else int(hood["rank"]),
                participants=int(hood["participants"]),
                min_participants=int(hood["minParticipants"]),
            ),
        )
    except (KeyError, TypeError, ValueError, AttributeError) as err:
        raise CannotConnectError("malformed context response") from err


class WabenwattClient:
    """Talks to the API on behalf of one device token."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        token: str,
        url: str = REPORT_URL,
        whoami_url: str = WHOAMI_URL,
        context_url: str = CONTEXT_URL,
    ) -> None:
        self._session = session
        self._token = token
        self._url = url
        self._whoami_url = whoami_url
        self._context_url = context_url

    @property
    def _headers(self) -> dict[str, str]:
        # The marker rides in its own header rather than the User-Agent: HA's
        # shared session owns that one, and overwriting it would cost us the
        # core version it reports.
        return {
            "Authorization": f"Bearer {self._token}",
            CLIENT_HEADER: CLIENT_MARKER,
        }

    async def report(self, *, pv_power_w: int) -> None:
        """Send one PV report; raises a WabenwattError subclass on failure."""
        await self._post({"powerW": pv_power_w})

    async def report_battery(
        self, *, battery_power_w: int, soc_percent: int | None = None
    ) -> None:
        """Send one battery report (negative power = charging)."""
        payload: dict[str, int | None] = {"batteryPowerW": battery_power_w}
        if soc_percent is not None:
            payload["socPercent"] = soc_percent
        await self._post(payload)

    async def report_meter(self, *, grid_power_w: int) -> None:
        """Send one grid meter report (positive = import, negative = export)."""
        await self._post({"gridPowerW": grid_power_w})

    async def _post(self, payload: dict[str, Any]) -> None:
        try:
            async with self._session.post(
                self._url,
                json=payload,
                headers=self._headers,
                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS),
            ) as response:
                if response.status == 204:
                    return
                if response.status == 401:
                    raise InvalidTokenError
                if response.status == 429:
                    raise RateLimitedError
                code, message = await _read_error(response)
                if 400 <= response.status < 500:
                    raise ReportRejectedError(response.status, code, message)
                raise CannotConnectError(f"unexpected status {response.status} {code}")
        except (aiohttp.ClientError, TimeoutError) as err:
            raise CannotConnectError(str(err) or type(err).__name__) from err

    async def context(self) -> SiteContext:
        """Wabe, region, country and platform figures for the device's site.

        An API from before the endpoint answers 404, which surfaces as
        CannotConnectError like any other outage.
        """
        body = await _get_json(self._session, self._context_url, self._headers)
        return parse_context(body)

    async def whoami(self) -> DeviceInfo:
        """Return the device this token reports for.

        Lives on the general API host, not the ingest host; an API without the
        endpoint answers 404, which surfaces as CannotConnectError so callers
        can treat the lookup as optional.
        """
        try:
            async with self._session.get(
                self._whoami_url,
                headers=self._headers,
                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS),
            ) as response:
                if response.status == 401:
                    raise InvalidTokenError
                if response.status == 429:
                    raise RateLimitedError
                if response.status != 200:
                    raise CannotConnectError(f"unexpected status {response.status}")
                body: Any = await response.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise CannotConnectError(str(err) or type(err).__name__) from err
        # Checked, not assumed: the old code reached straight into the mapping
        # and let TypeError stand in for "not an object". Reading deviceType
        # with .get() first would raise AttributeError instead, which is not
        # caught below — so the shape is verified up front.
        if not isinstance(body, dict):
            raise CannotConnectError("malformed whoami response")
        try:
            # deviceType is absent on an API from before batteries existed;
            # such a token can only be a plant.
            api_value = str(body.get("deviceType") or "plant")
            device_type = DEVICE_TYPE_BY_API_VALUE.get(api_value)
            if device_type is None:
                # A device type this version does not know about. Reporting it
                # as "some other type" is the honest answer; guessing would put
                # the wrong sensors on it.
                raise CannotConnectError(f"unknown device type {api_value!r}")
            id_field = _ID_FIELD_BY_TYPE.get(device_type, "plantId")
            site_id = body.get("siteId")
            return DeviceInfo(
                device_type=device_type,
                device_id=str(body[id_field]),
                name=str(body["name"]),
                site_id=None if site_id is None else str(site_id),
            )
        except (KeyError, TypeError) as err:
            raise CannotConnectError("malformed whoami response") from err


async def _get_json(
    session: aiohttp.ClientSession, url: str, headers: dict[str, str]
) -> Any:
    try:
        async with session.get(
            url,
            headers=headers,
            timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS),
        ) as response:
            if response.status == 401:
                raise InvalidTokenError
            if response.status == 429:
                raise RateLimitedError
            if response.status != 200:
                raise CannotConnectError(f"unexpected status {response.status}")
            return await response.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        raise CannotConnectError(str(err) or type(err).__name__) from err


async def _read_error(response: aiohttp.ClientResponse) -> tuple[str, str]:
    """Extract code/message from the API's error envelope, tolerating any body."""
    try:
        body: Any = await response.json(content_type=None)
    except (aiohttp.ClientError, ValueError):
        return "UNKNOWN", ""
    error = body.get("error") if isinstance(body, dict) else None
    if not isinstance(error, dict):
        return "UNKNOWN", ""
    return str(error.get("code") or "UNKNOWN"), str(error.get("message") or "")
