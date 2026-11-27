from fastapi.testclient import TestClient


def test_link_health_leaves_all_engines_off(tmp_path, monkeypatch):
    from vulcan.hoard_link import family
    from vulcan.studio.app import create_app
    from vulcan.studio.catalog import tool_catalog

    def forbidden(*args, **kwargs):
        raise AssertionError("Probe activated an engine or recorded an event")

    monkeypatch.setattr(family, "record_call", forbidden)
    app = create_app(tmp_path, port=59127, factory=forbidden)
    with TestClient(app, base_url="http://127.0.0.1:59127") as client:
        before = sorted(tmp_path.rglob("*"))
        tools = client.get("/api/agent/tools").json()["tools"]
        assert tools == tool_catalog()
        probe = next(tool for tool in tools if tool["name"] == "vulcan_link_health")
        assert probe["annotations"]["readOnlyHint"] is True
        assert not probe["inputSchema"].get("required")
        body = {"name": probe["name"], "arguments": {}}
        headers = {"Authorization": "Bearer " + app.state.token}
        assert client.post("/api/agent/call", json=body).status_code == 401
        result = client.post("/api/agent/call", json=body, headers=headers)
        assert result.status_code == 200
        assert result.json() == {"ok": True, "app": "vulcan", "status": "ready"}
        assert client.post("/api/agent/call", json={**body, "arguments": {"extra": 1}},
                           headers=headers).status_code == 400
        for path in ("/api/agent/call/", "/api/agent/CALL", "/api/agent/CALL/"):
            assert client.post(path, json=body, headers=headers).status_code == 404
        assert all(module.app is None for module in app.state.modules.values())
        assert sorted(tmp_path.rglob("*")) == before
