"""The connections to printers against small servers that answer as the documentation of each program says."""
from __future__ import annotations

import io
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from PIL import Image

from vulcan.printing.links import Away, connect


def jpeg() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (40, 20), "#884422").save(out, "JPEG")
    return out.getvalue()


@pytest.fixture
def server():
    """``server.routes[(method, path)]`` answers ``(status, body)``; what arrives is kept in ``server.seen``."""
    seen, routes = [], {}

    class Handler(BaseHTTPRequestHandler):
        def answer(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            path = self.path.split("?")[0]
            seen.append({"method": self.command, "path": path, "query": self.path.partition("?")[2], "headers": dict(self.headers), "body": body})
            found = routes.get((self.command, path))
            status, data = found(seen[-1]) if callable(found) else found or (404, {"error": "no such route"})
            raw = data if isinstance(data, bytes) else b"" if data is None else json.dumps(data).encode()
            self.send_response(status)
            if status == 401:
                self.send_header("WWW-Authenticate", 'Digest realm="Printer API", nonce="abc", qop="auth"')
            self.send_header("Content-Type", "image/jpeg" if isinstance(data, bytes) else "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        do_GET = do_POST = do_PUT = do_DELETE = answer

        def log_message(self, *args):
            pass

    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    http.routes, http.seen, http.url = routes, seen, f"http://127.0.0.1:{http.server_address[1]}"
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield http
    http.shutdown()
    http.server_close()


@pytest.fixture
def gcode(tmp_path):
    path = tmp_path / "bed.gcode"
    path.write_bytes(b"G28\n")
    return path


def test_moonraker(server, gcode):
    link = connect({"id": "1", "name": "K", "link": {"kind": "moonraker", "url": server.url, "key": "secret"}})
    stats = {"state": "printing", "print_duration": 600.0, "total_duration": 660.0, "filament_used": 1500.0, "filename": "a b.gcode", "message": ""}
    server.routes.update({
        ("GET", "/printer/objects/query"): lambda r: (200, {"result": {"eventtime": 1, "status": {"webhooks": {"state": "ready", "state_message": "Printer is ready"}, "print_stats": stats, "virtual_sdcard": {"progress": 0.25, "is_active": True},
                                                                                                     "extruder": {"temperature": 214.8, "target": 215.0}, "heater_bed": {"temperature": 60.1, "target": 60.0}, "display_status": {}}}}),
        ("GET", "/server/files/metadata"): (200, {"result": {"filename": "a b.gcode", "estimated_time": 2400}}),
        ("POST", "/server/files/upload"): (201, {"item": {"path": "a b.gcode", "root": "gcodes"}, "action": "create_file"}),
        **{("POST", f"/printer/print/{verb}"): (200, {"result": "ok"}) for verb in ("start", "pause", "resume", "cancel")},
        ("GET", "/server/webcams/list"): (200, {"result": {"webcams": [{"name": "c", "enabled": True, "snapshot_url": "/webcam/?action=snapshot", "rotation": 90, "flip_horizontal": False, "flip_vertical": False}]}}),
        ("GET", "/webcam/"): (200, jpeg()),
    })
    state = link.status()
    assert (state.state, state.progress, state.elapsed, state.nozzle, state.bed_target, state.filament_mm, state.file) == ("printing", 0.25, 660.0, 214.8, 60.0, 1500.0, "a b.gcode")
    assert state.remaining == pytest.approx(1800, abs=5)
    assert link.send(gcode, "a b.gcode") == "a b.gcode"
    sent = server.seen[-1]
    assert b'name="root"\r\n\r\ngcodes' in sent["body"] and b'name="print"\r\n\r\nfalse' in sent["body"] and b"G28" in sent["body"] and sent["headers"]["X-Api-Key"] == "secret"
    link.start("a b.gcode")
    assert server.seen[-1]["query"] == "filename=a%20b.gcode"
    link.pause(), link.resume(), link.cancel()
    assert [s["path"].rsplit("/", 1)[1] for s in server.seen[-3:]] == ["pause", "resume", "cancel"]
    assert Image.open(io.BytesIO(link.picture())).size == (20, 40)
    stats.update(state="complete")
    assert link.status().state == "finished" and link.status().progress == 1.0
    server.routes[("GET", "/printer/objects/query")] = (200, {"result": {"status": {"webhooks": {"state": "shutdown", "state_message": "MCU 'mcu' shutdown"}, "print_stats": stats}}})
    assert link.status().state == "error" and "MCU" in link.status().message
    server.routes[("POST", "/printer/print/start")] = (400, {"error": {"code": 400, "message": "SD busy"}})
    with pytest.raises(Away, match="SD busy"):
        link.start("a b.gcode")
    link.close()


def test_octoprint(server, gcode):
    link = connect({"id": "2", "name": "O", "link": {"kind": "octoprint", "url": server.url, "key": "k"}})
    flags = {"operational": True, "printing": True, "paused": False, "pausing": False, "cancelling": False, "error": False, "ready": False, "closedOrError": False}
    job = {"job": {"file": {"name": "bed.gcode", "path": "bed.gcode", "origin": "local"}, "estimatedPrintTime": 4000, "filament": {"tool0": {"length": 2000.0, "volume": 5}}}, "progress": {"completion": 40.0, "printTime": 1200, "printTimeLeft": 1700}, "state": "Printing"}
    server.routes.update({
        ("GET", "/api/job"): lambda r: (200, job), ("GET", "/api/printer"): lambda r: (200, {"temperature": {"tool0": {"actual": 210.0, "target": 210.0}, "bed": {"actual": 60.0, "target": 60.0}}, "state": {"text": "Printing", "flags": flags}}),
        ("POST", "/api/files/local"): (201, {"files": {"local": {"name": "bed.gcode", "path": "bed.gcode", "origin": "local"}}, "done": True}),
        ("POST", "/api/files/local/bed.gcode"): (204, None), ("POST", "/api/job"): (204, None),
        ("GET", "/api/settings"): (200, {"webcam": {"snapshotUrl": server.url + "/snap"}}), ("GET", "/snap"): (200, jpeg()),
    })
    state = link.status()
    assert (state.state, state.progress, state.elapsed, state.remaining, state.filament_mm) == ("printing", 0.4, 1200, 1700, 800.0)
    assert link.send(gcode, "bed.gcode") == "bed.gcode" and server.seen[-1]["headers"]["X-Api-Key"] == "k"
    link.start("bed.gcode")
    assert json.loads(server.seen[-1]["body"]) == {"command": "select", "print": True}
    link.pause()
    assert json.loads(server.seen[-1]["body"]) == {"command": "pause", "action": "pause"}
    link.resume()
    assert json.loads(server.seen[-1]["body"])["action"] == "resume"
    link.cancel()
    assert json.loads(server.seen[-1]["body"]) == {"command": "cancel"}
    assert link.picture() == jpeg()
    flags.update(printing=False, ready=True)
    job["progress"]["completion"], job["state"] = 100.0, "Operational"
    assert link.status().state == "finished"
    server.routes[("GET", "/api/printer")] = (409, {"error": "Printer is not operational"})
    job["state"] = "Offline"
    assert link.status().state == "away"
    link.close()


def test_prusalink(server, gcode):
    link = connect({"id": "3", "name": "P", "link": {"kind": "prusalink", "url": server.url, "password": "pw"}})
    status = {"printer": {"state": "PRINTING", "temp_nozzle": 214.0, "target_nozzle": 215.0, "temp_bed": 60.0, "target_bed": 60.0}, "job": {"id": 129, "progress": 55.0, "time_remaining": 900, "time_printing": 1100}}

    def locked(answer):
        return lambda r: answer if re.search(r'Digest .*username="maker"', r["headers"].get("Authorization", "")) else (401, None)

    server.routes.update({
        ("GET", "/api/v1/status"): lambda r: locked((200, status))(r), ("GET", "/api/v1/job"): locked((200, {"id": 129, "state": "PRINTING", "progress": 55, "file": {"name": "BED~1.GCO", "display_name": "bed.gcode", "path": "/usb"}})),
        ("PUT", "/api/v1/files/usb/bed.gcode"): locked((201, None)), ("POST", "/api/v1/files/usb/bed.gcode"): locked((204, None)),
        ("PUT", "/api/v1/job/129/pause"): locked((204, None)), ("PUT", "/api/v1/job/129/resume"): locked((204, None)), ("DELETE", "/api/v1/job/129"): locked((204, None)),
        ("GET", "/api/v1/cameras/snap"): locked((200, jpeg())),
    })
    state = link.status()
    assert (state.state, state.progress, state.remaining, state.file) == ("printing", 0.55, 900, "bed.gcode")
    assert link.send(gcode, "bed.gcode") == "bed.gcode"
    sent = server.seen[-1]
    assert sent["body"] == b"G28\n" and sent["headers"]["Print-After-Upload"] == "?0" and sent["headers"]["Overwrite"] == "?1"
    link.start("bed.gcode"), link.pause(), link.resume(), link.cancel()
    assert [(s["method"], s["path"]) for s in server.seen if "Authorization" in s["headers"]][-1] == ("DELETE", "/api/v1/job/129")
    assert link.picture() == jpeg()
    status["printer"]["state"] = "FINISHED"
    assert link.status().state == "finished"
    link.close()


def test_wrong_key_and_nobody_there(server):
    server.routes[("GET", "/api/job")] = (403, {"error": "forbidden"})
    link = connect({"id": "4", "name": "O", "link": {"kind": "octoprint", "url": server.url}})
    assert link.status().state == "away" and "key" in link.status().message
    gone = connect({"id": "5", "name": "K", "link": {"kind": "moonraker", "url": "127.0.0.1:9"}})
    assert gone.status().state == "away"
    with pytest.raises(Away):
        gone.start("x")
    with pytest.raises(ValueError):
        connect({"name": "K", "link": {"kind": "moonraker"}})
