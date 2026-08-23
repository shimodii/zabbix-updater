from __future__ import annotations

import json
import ssl
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class ZabbixError(RuntimeError):
    """A readable error returned by Zabbix or its transport."""


@dataclass
class ZabbixClient:
    base_url: str
    username: str
    password: str
    verify_tls: bool = True

    def __post_init__(self) -> None:
        self.api_url = self.base_url.rstrip("/")
        if not self.api_url.endswith("/api_jsonrpc.php"):
            self.api_url += "/api_jsonrpc.php"
        self._auth: str | None = None
        self._request_id = 0

    def _post(self, method: str, params: dict[str, Any], auth: str | None) -> Any:
        self._request_id += 1
        body = json.dumps(
            {
                "jsonrpc": "2.0",
                "method": method,
                "params": params,
                "auth": auth,
                "id": self._request_id,
            }
        ).encode()
        request = Request(
            self.api_url,
            data=body,
            headers={"Content-Type": "application/json-rpc"},
            method="POST",
        )
        context = None
        if self.api_url.startswith("https://") and not self.verify_tls:
            context = ssl._create_unverified_context()
        try:
            with urlopen(request, timeout=20, context=context) as response:
                payload = json.load(response)
        except HTTPError as exc:
            raise ZabbixError(f"Zabbix returned HTTP {exc.code}.") from exc
        except URLError as exc:
            raise ZabbixError(f"Cannot connect to Zabbix: {exc.reason}") from exc
        except (TimeoutError, json.JSONDecodeError) as exc:
            raise ZabbixError("Zabbix did not return a valid response in time.") from exc

        if "error" in payload:
            error = payload["error"]
            detail = error.get("data") or error.get("message") or "Unknown API error"
            raise ZabbixError(str(detail).rstrip("."))
        return payload.get("result")

    def login(self) -> str:
        # Zabbix 5.0 uses `user`; newer versions changed this field to `username`.
        self._auth = self._post(
            "user.login", {"user": self.username, "password": self.password}, None
        )
        return self._auth

    def call(self, method: str, params: dict[str, Any]) -> Any:
        if not self._auth:
            self.login()
        try:
            return self._post(method, params, self._auth)
        except ZabbixError as exc:
            # A long-open browser page may outlive the Zabbix session.
            if "not authorized" not in str(exc).lower():
                raise
            self.login()
            return self._post(method, params, self._auth)

    def catalog(self) -> dict[str, list[dict[str, str]]]:
        proxies = self.call("proxy.get", {"output": ["proxyid", "host"], "sortfield": "host"})
        templates = self.call("template.get", {"output": ["templateid", "host", "name"], "sortfield": "name"})
        return {"proxies": proxies, "templates": templates}

    def groups(self) -> list[dict[str, str]]:
        return self.call(
            "hostgroup.get",
            {"output": ["groupid", "name"], "sortfield": "name"},
        )

    def existing_hosts(self) -> tuple[set[str], set[str]]:
        hosts = self.call(
            "host.get",
            {
                "output": ["host", "name"],
                "selectInterfaces": ["ip"],
            },
        )
        names: set[str] = set()
        ips: set[str] = set()
        for host in hosts:
            names.update({host.get("host", "").casefold(), host.get("name", "").casefold()})
            ips.update(interface.get("ip", "") for interface in host.get("interfaces", []))
        return names, ips

    def create_host(self, item: dict[str, Any], agent_port: str) -> str:
        params: dict[str, Any] = {
            "host": item["name"],
            "name": item.get("visible_name") or item["name"],
            "description": item.get("description", ""),
            "interfaces": [
                {
                    "type": 1,
                    "main": 1,
                    "useip": 1,
                    "ip": item["ip"],
                    "dns": "",
                    "port": str(agent_port),
                }
            ],
            "groups": [{"groupid": groupid} for groupid in item["groupids"]],
        }
        if item.get("proxyid"):
            params["proxy_hostid"] = str(item["proxyid"])
        if item.get("templateid"):
            params["templates"] = [{"templateid": str(item["templateid"])}]
        result = self.call("host.create", params)
        return result["hostids"][0]

    def inventory_report(self) -> list[dict[str, Any]]:
        hosts = self.call(
            "host.get",
            {
                "output": ["hostid", "host", "name", "status", "description", "proxy_hostid"],
                "selectInterfaces": ["ip"],
                "selectGroups": ["name"],
                "sortfield": "name",
            },
        )
        proxies = self.call("proxy.get", {"output": ["proxyid", "host"]})
        proxy_names = {str(proxy["proxyid"]): proxy["host"] for proxy in proxies}
        for host in hosts:
            host["proxy_name"] = proxy_names.get(str(host.get("proxy_hostid", "")), "")
        return hosts
