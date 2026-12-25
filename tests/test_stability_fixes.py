"""Regression tests for navigation, BBC TCP framing, inventory locking, and lifecycle fixes."""
from __future__ import annotations

import importlib
import io
import json
import os
from pathlib import Path
import socket
import struct
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
AGENT_DIR = ROOT / "agent"
CUSTOM_DIR = AGENT_DIR / "custom"
for entry in (str(AGENT_DIR), str(CUSTOM_DIR)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

with (
    patch("maa.agent.agent_server.AgentServer.custom_action", return_value=lambda cls: cls),
    patch("maa.agent.agent_server.AgentServer.custom_recognition", return_value=lambda cls: cls),
):
    import bbc_connection_manager as bbc_mgr
    import bond_completion_action as bond_mod
    import general_navigation_action as nav_mod
    import mfaalog

from battle_editor.server import EditorHTTPServer


def _send_framed(sock: socket.socket, payload: dict) -> None:
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    sock.sendall(struct.pack(">I", len(raw)) + raw)


def _recv_framed(sock: socket.socket) -> bytes:
    header = b""
    while len(header) < 4:
        chunk = sock.recv(4 - len(header))
        if not chunk:
            return b""
        header += chunk
    length = struct.unpack(">I", header)[0]
    if length == 0:
        return b"\x00"
    body = b""
    while len(body) < length:
        chunk = sock.recv(length - len(body))
        if not chunk:
            return b""
        body += chunk
    return body


class NavigationStabilityTests(unittest.TestCase):
    def setUp(self):
        for fn in ("info", "warning", "error", "debug", "diagnostic"):
            self.enterContext(patch.object(nav_mod.mfaalog, fn))

    def test_resolve_quest_dir_supports_both_packaged_and_source_layouts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source_dir = root / "assets/resource/cn/image/map/Fuyuki"
            source_dir.mkdir(parents=True)
            resolved = nav_mod.resolve_quest_dir(str(root), "cn", "map/Fuyuki/X-A.png")
            self.assertEqual(Path(resolved), source_dir)

            packaged_dir = root / "resource/cn/image/map/Fuyuki"
            packaged_dir.mkdir(parents=True)
            resolved_pkg = nav_mod.resolve_quest_dir(str(root), "cn", "map/Fuyuki/X-A.png")
            self.assertEqual(Path(resolved_pkg), packaged_dir)

    def test_local_fallback_handles_4tuple_unpaired_tags_without_unpack_error(self):
        action = nav_mod.GeneralNavigationAction()
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        target_tpl = np.zeros((30, 80, 3), dtype=np.uint8)
        anchor_tpl = np.zeros((30, 80, 3), dtype=np.uint8)
        click_mock = Mock(return_value=SimpleNamespace(wait=Mock()))
        controller = SimpleNamespace(
            post_screencap=Mock(return_value=SimpleNamespace(wait=Mock(return_value=SimpleNamespace(get=Mock(return_value=frame))))),
            post_click=click_mock,
            post_swipe=Mock(return_value=SimpleNamespace(wait=Mock())),
        )
        context = SimpleNamespace(
            tasker=SimpleNamespace(controller=controller, stopping=False),
            get_node_data=lambda name: (
                {"attach": {"quests": "target"}}
                if name == "导航节点"
                else {"recognition": {"param": {"template": ["map/Fuyuki/target.png"]}}}
                if name == "关卡选择"
                else None
            ),
        )
        # First detect returns 1 anchor nametag (5-tuple) and 1 unpaired tag (4-tuple).
        fake_detector = SimpleNamespace(
            detect=Mock(return_value=([(300, 300, 80, 30, 0.9)], [(600, 340, 60, 24)])),
        )
        with (
            patch.object(nav_mod, "resolve_resource_package", return_value="cn"),
            patch.object(nav_mod, "add_small_quest_title"),
            patch.object(nav_mod, "load_quest_templates", return_value={"anchor": anchor_tpl, "target": target_tpl}),
            patch.object(nav_mod, "load_quest_coords", return_value={"anchor": (0.0, 0.0), "target": (100.0, 20.0)}),
            patch.object(nav_mod, "mt_exclusive_match", return_value=[(0, 0, 0.95)]),
            patch.object(nav_mod, "locate_quest_near", return_value=(580, 330, 80, 30, 0.92)),
            patch.object(action, "_detector", return_value=fake_detector),
            patch.object(action, "_detect_window_nametags", return_value=[]),
            patch.object(nav_mod.time, "sleep"),
        ):
            result = action.run(context, SimpleNamespace(node_name="导航节点", custom_action_param=""))
        self.assertTrue(result.success)
        click_mock.assert_called_once()

    def test_navigation_aborts_immediately_when_tasker_stopping(self):
        action = nav_mod.GeneralNavigationAction()
        controller = SimpleNamespace(
            post_screencap=Mock(),
            post_click=Mock(),
            post_swipe=Mock(),
        )
        context = SimpleNamespace(
            tasker=SimpleNamespace(controller=controller, stopping=True),
            get_node_data=lambda name: (
                {"attach": {"quests": "target"}}
                if name == "导航节点"
                else {"recognition": {"param": {"template": ["map/Fuyuki/target.png"]}}}
                if name == "关卡选择"
                else None
            ),
        )
        with (
            patch.object(nav_mod, "resolve_resource_package", return_value="cn"),
            patch.object(nav_mod, "add_small_quest_title"),
            patch.object(nav_mod, "load_quest_templates", return_value={"target": np.zeros((30, 80, 3), dtype=np.uint8)}),
            patch.object(nav_mod, "load_quest_coords", return_value={"target": (0.0, 0.0)}),
        ):
            result = action.run(context, SimpleNamespace(node_name="导航节点", custom_action_param=""))
        self.assertFalse(result.success)
        controller.post_screencap.assert_not_called()


class BbcConnectionManagerStabilityTests(unittest.TestCase):
    def setUp(self):
        for fn in ("info", "warning", "error", "debug", "diagnostic"):
            self.enterContext(patch.object(bbc_mgr.mfaalog, fn))

    def _make_manager(self):
        with (
            patch.object(bbc_mgr.BbcConnectionManager, "_cleanup_port"),
            patch.object(bbc_mgr.BbcConnectionManager, "_start_permanent_listener"),
        ):
            return bbc_mgr.BbcConnectionManager()

    def test_connect_tcp_reuses_live_socket_without_zero_length_probe(self):
        received = []
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.bind(("127.0.0.1", 0))
        port = server.getsockname()[1]
        server.listen(2)
        stop = threading.Event()

        def serve():
            server.settimeout(0.2)
            while not stop.is_set():
                try:
                    conn, _ = server.accept()
                except socket.timeout:
                    continue
                with conn:
                    conn.settimeout(1.0)
                    while not stop.is_set():
                        try:
                            raw = _recv_framed(conn)
                        except OSError:
                            break
                        if not raw:
                            break
                        if raw == b"\x00":
                            received.append("ZERO_LEN")
                            break
                        msg = json.loads(raw.decode("utf-8"))
                        received.append(msg["cmd"])
                        _send_framed(conn, {"success": True, "cmd": msg["cmd"]})

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        manager = self._make_manager()
        try:
            with patch.object(bbc_mgr, "BBC_TCP_PORT", port):
                self.assertTrue(manager.connect_tcp(timeout=2))
                self.assertTrue(manager.connect_tcp(timeout=2))
                reply = manager.send_command("ping", {}, timeout=2)
                self.assertEqual(reply, {"success": True, "cmd": "ping"})
            self.assertNotIn("ZERO_LEN", received)
            self.assertIn("get_status", received)
        finally:
            manager.disconnect_tcp()
            stop.set()
            server.close()
            thread.join(timeout=2)

    def test_send_command_timeout_reports_timeout_and_disconnects_desynced_socket(self):
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.bind(("127.0.0.1", 0))
        port = server.getsockname()[1]
        server.listen(1)
        accepted = []

        def accept_and_stall():
            conn, _ = server.accept()
            accepted.append(conn)
            _recv_framed(conn)
            time.sleep(0.5)

        thread = threading.Thread(target=accept_and_stall, daemon=True)
        thread.start()
        manager = self._make_manager()
        try:
            with patch.object(bbc_mgr, "BBC_TCP_PORT", port):
                self.assertTrue(manager.connect_tcp(timeout=2))
                reply = manager.send_command("slow_cmd", {}, timeout=0.1)
                self.assertFalse(reply["success"])
                self.assertIn("Timeout", reply["error"])
                self.assertFalse(manager.get_state()["connected"])
        finally:
            manager.disconnect_tcp()
            for conn in accepted:
                conn.close()
            server.close()
            thread.join(timeout=2)

    def test_non_windows_cleanup_and_launch_fail_safely(self):
        manager = self._make_manager()
        with (
            patch.object(bbc_mgr.sys, "platform", "darwin"),
            patch.object(bbc_mgr.subprocess, "run") as run_mock,
        ):
            manager._cleanup_port()
            run_mock.assert_not_called()
            self.assertIsNone(manager._launch_bbc())


class BondCompletionStabilityTests(unittest.TestCase):
    def setUp(self):
        for fn in ("info", "warning", "error", "debug", "diagnostic"):
            self.enterContext(patch.object(bond_mod.mfaalog, fn))

    def test_configure_local_inventories_acquires_inventory_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            inv_dir = Path(tmp)
            servants_path = inv_dir / "player_servants.json"
            equips_path = inv_dir / "player_equips.json"
            servants_path.write_text(json.dumps({
                "schema_version": 1, "kind": "servants", "scan_complete": True,
                "count": 1, "servants": [{"id": "100100"}],
            }), encoding="utf-8")
            equips_path.write_text(json.dumps({
                "schema_version": 1, "kind": "equips", "scan_complete": True,
                "count": 1, "equips": [{"id": "94000100"}],
            }), encoding="utf-8")

            action = bond_mod.CompleteBondFormation.__new__(bond_mod.CompleteBondFormation)
            action.use_local_servant_inventory = True
            action.use_local_equip_inventory = True
            action.local_servant_inventory_active = False
            action.local_equip_inventory_active = False
            action.servant_database = {"100100": {"id": "100100", "rarity": 5}}
            action.equip_database = {"94000100": {"id": "94000100"}}
            action.available_equips = set()
            action._focus_user = Mock()

            entered = []

            from contextlib import contextmanager

            @contextmanager
            def spy_lock(directory):
                entered.append(directory)
                yield

            with (
                patch.object(bond_mod, "_PLAYER_INVENTORY_DIR", str(inv_dir)),
                patch.object(bond_mod, "_PLAYER_SERVANTS_PATH", str(servants_path)),
                patch.object(bond_mod, "_PLAYER_EQUIPS_PATH", str(equips_path)),
                patch.object(bond_mod, "inventory_lock", side_effect=spy_lock),
            ):
                action._configure_local_inventories()

            self.assertEqual(entered, [str(inv_dir)])
            self.assertTrue(action.local_servant_inventory_active)
            self.assertTrue(action.local_equip_inventory_active)

    def test_scan_owned_servants_handles_none_screenshot_cleanly(self):
        action = bond_mod.CompleteBondFormation.__new__(bond_mod.CompleteBondFormation)
        action.context = SimpleNamespace(tasker=SimpleNamespace(stopping=False))
        action._focus_user = Mock()
        action._run_pipeline = Mock(return_value=True)
        action._stable_servant_hits = Mock(return_value=({}, None))
        result = action._scan_owned_servants(5, [])
        self.assertIsNone(result)


class MfaalogAndEditorLifecycleTests(unittest.TestCase):
    def test_mfaalog_reload_tolerates_none_and_stringio_streams(self):
        for stream in (None, io.StringIO()):
            with self.subTest(stream=type(stream).__name__):
                with patch.object(sys, "stdout", stream), patch.object(sys, "stderr", stream):
                    importlib.reload(mfaalog)
        importlib.reload(mfaalog)

    def test_editor_monitor_stops_server_on_unexpected_oserror(self):
        server = EditorHTTPServer.__new__(EditorHTTPServer)
        server._stopping = threading.Event()
        server.LIFECYCLE_POLL = 0.01
        server.owner_pid = 999999
        server.owner_created = 1.0
        server.owner_executable = "mxu"
        server.idle_timeout = 3600.0
        server.last_activity = time.monotonic()

        stopped = []

        def fake_stop():
            stopped.append(True)
            server._stopping.set()

        server.stop = fake_stop
        with patch("psutil.Process", side_effect=OSError("procfs error")):
            server.monitor()
        self.assertEqual(stopped, [True])

    def test_editor_server_bind_skips_blocking_getfqdn(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            web = root / "assets" / "web" / "battle-editor"
            web.mkdir(parents=True)
            (web / "index.html").write_text("<!doctype html><title>test</title>", encoding="utf-8")
            with patch("socket.getfqdn", side_effect=AssertionError("must not call getfqdn")):
                server = EditorHTTPServer(root, 0)
            try:
                self.assertEqual(server.server_name, "127.0.0.1")
                self.assertGreater(server.server_port, 0)
            finally:
                server.server_close()


if __name__ == "__main__":
    unittest.main()
