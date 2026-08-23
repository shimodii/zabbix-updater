# Zabbix Host Importer

A small local web interface for reviewing and adding `IP:server-name` lists to
Zabbix 5.0. Existing hosts are skipped when either their technical/visible name
or interface IP matches.

## Setup

Python 3.9+ is required.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and set the Zabbix URL, username, and password. The account needs
API access and permission to read hosts, proxies, groups, and templates, and to
create hosts in the selected group. `.env` is ignored by Git.

Start the local-only server:

```bash
.venv/bin/python app.py
```

Open <http://127.0.0.1:5000>. The application binds only to localhost. Use the
**Download report** button to export the current Zabbix host inventory as a
Markdown table.

## Input

```text
# comments and blank lines are allowed
10.20.1.15:web-production-01
10.20.1.16:web-production-02
```

Each row is created independently. A failed row remains editable and can be
retried without affecting the other rows.
