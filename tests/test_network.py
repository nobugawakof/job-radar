"""Opening the dashboard from other devices: every network on port 80, the
fallback port, the addresses printed at launch and the Windows Firewall rule."""

import json
import tempfile
import unittest
import urllib.request
from pathlib import Path
from threading import Thread
from unittest import mock

from jobradar.web import app as web
from jobradar.web import netinfo


class NetinfoTests(unittest.TestCase):
    def test_addresses(self):
        with mock.patch.object(netinfo, "_primary_ipv4", return_value="192.168.1.20"), \
                mock.patch.object(netinfo.socket, "getaddrinfo",
                                  return_value=[(2, 1, 6, "", ("127.0.1.1", 0)), (2, 1, 6, "", ("100.101.1.2", 0)),
                                                (2, 1, 6, "", ("169.254.3.4", 0)), (2, 1, 6, "", ("192.168.1.20", 0))]):
            self.assertEqual(netinfo.addresses(), [{"ip": "192.168.1.20", "kind": "network"},
                                                   {"ip": "100.101.1.2", "kind": "tailscale"}])


class DashboardNetworkTests(unittest.TestCase):
    def serve(self, config_text, host=None):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        cfg = Path(d.name) / "config.toml"
        cfg.write_text(config_text, "utf-8")
        server = web.make_server(cfg, host=host, port=0)
        Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def state(self, server):
        r = urllib.request.Request(f"http://127.0.0.1:{server.server_address[1]}/api/state",
                                   headers={"Cookie": f"{web.COOKIE}={server.token}"})
        with urllib.request.urlopen(r, timeout=10) as resp:
            return json.loads(resp.read())

    def test_open_to_other_computers_by_default(self):
        server = self.serve("")
        self.assertFalse(server.local_only)
        self.assertEqual(server.server_address[0], "0.0.0.0")
        self.assertEqual(web.DEFAULT_PORT, 80)
        self.assertNotIn("network", self.state(server))     # no addresses or QR codes on the page any more

    def test_busy_port_falls_back_to_8080(self):
        import socket

        busy = socket.socket()
        busy.bind(("0.0.0.0", 0))
        busy.listen(1)
        self.addCleanup(busy.close)
        taken = busy.getsockname()[1]
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        cfg = Path(d.name) / "config.toml"
        cfg.write_text("", "utf-8")
        server = web.make_server(cfg, port=taken)
        Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.assertIn(server.server_address[1], range(8080, 8090))
        net = server.ctrl.network
        self.assertNotEqual(net["port"], net["wanted_port"])      # the console says port 80 was taken

    def test_old_settings_are_ignored(self):
        server = self.serve("web_allow_network = false\nweb_port = 8765\n")   # from older versions
        self.assertFalse(server.local_only)

    def test_command_line_host_keeps_it_local(self):
        server = self.serve("", host="127.0.0.1")
        self.assertTrue(server.local_only)
        self.assertEqual((server.ctrl.network["forced"], server.ctrl.network["listening_all"]), (True, False))


class FirewallTests(unittest.TestCase):
    def run_fw(self, show_rc, show_out, add_rc):
        from jobradar.web import firewall

        calls = []

        def fake(*args):
            calls.append(args)
            rc, out = ((show_rc, show_out) if args[0] == "show" else (add_rc, "") if args[0] == "add" else (0, ""))
            return mock.Mock(returncode=rc, stdout=out)

        with mock.patch.object(firewall.sys, "platform", "win32"), mock.patch.object(firewall, "_netsh", fake):
            return firewall.ensure_open(80), calls

    def test_adds_the_rule(self):
        r, calls = self.run_fw(1, "No rules match", 0)
        self.assertEqual(r["status"], "open")
        self.assertIn("localport=80", calls[-1])

    def test_rule_already_there(self):
        r, calls = self.run_fw(0, "Rule Name: Job Radar dashboard\nLocalPort: 80\nAction: Allow", 0)
        self.assertEqual((r["status"], len(calls)), ("open", 1))

    def test_old_port_rule_is_replaced(self):
        r, calls = self.run_fw(0, "Rule Name: Job Radar dashboard\nLocalPort: 8765\nAction: Allow", 0)
        self.assertEqual([c[0] for c in calls], ["show", "delete", "add"])

    def test_without_admin_rights(self):
        r, _ = self.run_fw(1, "", 1)
        self.assertEqual(r["status"], "manual")
        self.assertIn("-LocalPort 80", r["command"])

    def test_not_windows(self):
        from jobradar.web import firewall

        with mock.patch.object(firewall.sys, "platform", "linux"):
            self.assertEqual(firewall.ensure_open(80)["status"], "skipped")


if __name__ == "__main__":
    unittest.main()
