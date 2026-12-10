import threading

from vulcan import knowledge_shadow
from vulcan.agent_tools import call_tool
from fixtures import cube


def test_model_detail_and_mcp_share_a_nonblocking_address_probe(services, tmp_path, monkeypatch):
    model_file = tmp_path / "sculpted-panel.stl"
    cube((10, 20, 30)).export(model_file)
    monkeypatch.setattr("vulcan.family_tools.family.emit", lambda *args: None)
    item = call_tool(services, "model_import_file", {"path": str(model_file)})
    monkeypatch.setenv("VULCAN_KNOWLEDGE_BACKEND", "shadow")
    services.knowledge = knowledge_shadow.KnowledgeShadow()
    entered, finish = threading.Event(), threading.Event()
    calls = []

    def where(uri, *, timeout_s):
        calls.append((uri, timeout_s))
        entered.set()
        assert finish.wait(10)
        return {"ok": True, "result": {"ok": True, "uri": uri}}

    monkeypatch.setattr(knowledge_shadow.fam_know, "where", where)
    try:
        detail = call_tool(services, "model_info", {"id": item["id"]})
        assert detail["ref"] == item["ref"]
        assert entered.wait(10)
        assert call_tool(services, "model_info", {"id": item["id"]}) == detail
        assert len(calls) == 1
        assert services.knowledge.summary()["backend"] == "shadow"
    finally:
        finish.set()


def test_shadow_distinguishes_missing_and_offline(monkeypatch):
    uri = "hoard://vulcan/model/12"
    shadow = knowledge_shadow.KnowledgeShadow()
    monkeypatch.setattr(knowledge_shadow.fam_know, "where", lambda *a, **k: {"ok": False})
    shadow._compare(uri)
    monkeypatch.setattr(knowledge_shadow.fam_know, "where", lambda *a, **k: {"ok": True, "result": {"reason": "not_found"}})
    shadow._compare(uri)
    assert shadow.summary()["missing"] == shadow.summary()["unavailable"] == 1
