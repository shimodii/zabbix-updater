from __future__ import annotations

import ipaddress
import re
from datetime import datetime

from flask import Flask, Response, jsonify, render_template, request

import config
from zabbix_api import ZabbixClient, ZabbixError


app = Flask(__name__)
client = ZabbixClient(
    config.ZABBIX_URL,
    config.ZABBIX_USERNAME,
    config.ZABBIX_PASSWORD,
    getattr(config, "VERIFY_TLS", True),
)


def api_error(exc: Exception, status: int = 502):
    return jsonify({"ok": False, "error": str(exc)}), status


def parse_hosts(text: str) -> tuple[list[dict[str, str]], list[str]]:
    hosts: list[dict[str, str]] = []
    errors: list[str] = []
    seen: set[tuple[str, str]] = set()
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            errors.append(f"Line {number}: expected IP:server-name")
            continue
        # Split from the right so IPv6 addresses remain valid input.
        ip, name = (part.strip() for part in line.rsplit(":", 1))
        try:
            ipaddress.ip_address(ip)
        except ValueError:
            errors.append(f"Line {number}: invalid IP address ‘{ip}’")
            continue
        if not name or len(name) > 128 or not re.fullmatch(r"[^\s,]+", name):
            errors.append(f"Line {number}: server name must be non-empty and contain no spaces or commas")
            continue
        key = (ip, name.casefold())
        if key in seen:
            continue
        seen.add(key)
        hosts.append({"ip": ip, "name": name, "visible_name": name, "description": ""})
    return hosts, errors


@app.get("/")
def index():
    return render_template("index.html", zabbix_url=config.ZABBIX_URL)


@app.post("/api/parse")
def parse():
    upload = request.files.get("file")
    text = upload.read().decode("utf-8-sig") if upload else request.form.get("text", "")
    hosts, errors = parse_hosts(text)
    return jsonify({"ok": True, "hosts": hosts, "errors": errors})


@app.get("/api/catalog")
def catalog():
    try:
        return jsonify({"ok": True, **client.catalog()})
    except ZabbixError as exc:
        return api_error(exc)


@app.get("/api/groups")
def groups():
    try:
        return jsonify({"ok": True, "groups": client.groups()})
    except ZabbixError as exc:
        return api_error(exc)


@app.post("/api/hosts")
def create_host():
    item = request.get_json(silent=True) or {}
    groupids = item.get("groupids") or ([item["groupid"]] if item.get("groupid") else [])
    required = [key for key in ("ip", "name") if not str(item.get(key, "")).strip()]
    if not isinstance(groupids, list) or not any(str(groupid).strip() for groupid in groupids):
        required.append("groupids")
    if required:
        return api_error(ValueError("Missing required field(s): " + ", ".join(required)), 400)
    item["groupids"] = [str(groupid).strip() for groupid in groupids if str(groupid).strip()]
    try:
        ipaddress.ip_address(item["ip"])
        names, ips = client.existing_hosts()
        if item["name"].casefold() in names or item["ip"] in ips:
            return jsonify({"ok": True, "status": "skipped", "message": "Host name or IP already exists in Zabbix."})
        hostid = client.create_host(item, getattr(config, "ZABBIX_AGENT_PORT", "10050"))
        return jsonify({"ok": True, "status": "created", "hostid": hostid})
    except (ZabbixError, ValueError) as exc:
        return api_error(exc, 400 if isinstance(exc, ValueError) else 502)


def md_cell(value: object) -> str:
    return str(value or "—").replace("|", "\\|").replace("\n", " ")


@app.get("/report.md")
def report():
    try:
        hosts = client.inventory_report()
    except ZabbixError as exc:
        return Response(f"Could not generate report: {exc}\n", status=502, mimetype="text/plain")
    lines = [
        "# Zabbix host inventory",
        "",
        f"Generated: {datetime.now().astimezone().isoformat(timespec='seconds')}",
        "",
        "| Host | Visible name | IP address(es) | Status | Proxy | Groups | Description |",
        "|---|---|---|---|---|---|---|",
    ]
    for host in hosts:
        values = [
            host.get("host"),
            host.get("name"),
            ", ".join(i.get("ip", "") for i in host.get("interfaces", [])),
            "Enabled" if str(host.get("status")) == "0" else "Disabled",
            host.get("proxy_name"),
            ", ".join(g.get("name", "") for g in host.get("groups", [])),
            host.get("description"),
        ]
        lines.append("| " + " | ".join(md_cell(value) for value in values) + " |")
    content = "\n".join(lines) + "\n"
    return Response(
        content,
        mimetype="text/markdown",
        headers={"Content-Disposition": "attachment; filename=zabbix-host-inventory.md"},
    )


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
