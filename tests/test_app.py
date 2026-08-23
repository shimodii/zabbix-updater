import unittest
from unittest.mock import patch

from app import app, md_cell, parse_hosts


class ParseTests(unittest.TestCase):
    def test_parses_ipv4_comments_duplicates_and_ipv6(self):
        hosts, errors = parse_hosts(
            "# servers\n10.0.0.1:web-01\n10.0.0.1:web-01\n2001:db8::1:ipv6-01"
        )
        self.assertEqual([host["name"] for host in hosts], ["web-01", "ipv6-01"])
        self.assertEqual(errors, [])

    def test_reports_bad_lines(self):
        hosts, errors = parse_hosts("missing-delimiter\nnot-an-ip:node\n10.0.0.1:bad name")
        self.assertEqual(hosts, [])
        self.assertEqual(len(errors), 3)

    def test_markdown_cells_are_safe(self):
        self.assertEqual(md_cell("a|b\nc"), "a\\|b c")


class RouteTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_parse_route(self):
        response = self.client.post("/api/parse", data={"text": "192.0.2.1:server-1"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["hosts"][0]["name"], "server-1")

    @patch("app.client.groups", return_value=[{"groupid": "2", "name": "Linux servers"}])
    def test_groups_are_fetched_from_zabbix(self, _groups):
        response = self.client.get("/api/groups")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["groups"][0]["name"], "Linux servers")

    @patch("app.client.existing_hosts", return_value=({"server-1"}, set()))
    def test_existing_host_is_skipped(self, _existing):
        response = self.client.post(
            "/api/hosts", json={"ip": "192.0.2.1", "name": "server-1", "groupid": "2"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["status"], "skipped")

    @patch("app.client.create_host", return_value="10101")
    @patch("app.client.existing_hosts", return_value=(set(), set()))
    def test_multiple_groups_are_passed_to_zabbix(self, _existing, create_host):
        response = self.client.post(
            "/api/hosts",
            json={"ip": "192.0.2.2", "name": "server-2", "groupids": ["2", "7"]},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(create_host.call_args.args[0]["groupids"], ["2", "7"])


if __name__ == "__main__":
    unittest.main()
