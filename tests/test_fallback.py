"""Failure-handling tests: model fallback chain, Ollama-down retry, partial-stage
status, dead-letter retry. Uses a fake `ollama` module and a temp DB, so it
needs no model and never touches a real pipeline database.

    py -m pytest tests/test_fallback.py      (or)      py tests/test_fallback.py
"""
from __future__ import annotations

import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pydantic import BaseModel  # noqa: E402


class Answer(BaseModel):
    text: str


class FakeOllama(types.ModuleType):
    """behaviour[model] = 'ok' | 'bad' (invalid JSON) | 'down' (unreachable)."""

    def __init__(self, behaviour: dict[str, str]):
        super().__init__("ollama")
        self.behaviour = behaviour
        self.calls: list[str] = []
        self.loaded: list[tuple[str, object]] = []

    def chat(self, model, **kw):
        self.calls.append(model)
        b = self.behaviour.get(model, "ok")
        if b == "down":
            raise ConnectionError("Failed to connect to Ollama")
        content = '{"text": "hi"}' if b == "ok" else '{"text": '
        return {"message": {"content": content}}

    def generate(self, model, prompt, keep_alive):
        self.loaded.append((model, keep_alive))


def _setup(behaviour):
    fake = FakeOllama(behaviour)
    sys.modules["ollama"] = fake
    from voc import llm, models
    llm.LOCAL_MODEL = "primary"
    llm.FALLBACK_MODELS = ["backup"]
    llm._BACKEND_RETRY_WAITS = (0, 0)
    models.MANAGER._name = None
    models.ensure("primary")
    return fake, llm, models


def test_fallback_used_when_primary_fails():
    fake, llm, models = _setup({"primary": "bad", "backup": "ok"})
    c = llm.complete_ex("p", Answer)
    assert c.model == "backup" and c.result.text == "hi"
    assert fake.calls == ["primary", "primary", "backup"]   # 1 retry, then fallback
    assert models.MANAGER.resident == "primary"             # restored afterwards (I6)
    assert ("primary", 0) in fake.loaded                    # primary evicted before backup


def test_primary_answer_no_fallback():
    fake, llm, _ = _setup({"primary": "ok", "backup": "ok"})
    assert llm.complete_ex("p", Answer).model == "primary"
    assert fake.calls == ["primary"]


def test_all_models_fail_raises_with_every_error():
    _, llm, _ = _setup({"primary": "bad", "backup": "bad"})
    try:
        llm.complete("p", Answer)
    except llm.LLMError as exc:
        assert "primary:" in str(exc) and "backup:" in str(exc)
    else:
        raise AssertionError("expected LLMError")


def test_explicit_model_gets_no_fallback():
    fake, llm, _ = _setup({"primary": "bad", "backup": "ok"})
    try:
        llm.complete("p", Answer, model="primary")
    except llm.LLMError:
        assert "backup" not in fake.calls
    else:
        raise AssertionError("expected LLMError")


def test_backend_down_retries_then_no_fallback():
    fake, llm, _ = _setup({"primary": "down", "backup": "ok"})
    try:
        llm.complete("p", Answer)
    except llm.BackendDown:
        assert fake.calls == ["primary"] * 3                # 1 try + 2 waits
    else:
        raise AssertionError("expected BackendDown")


# --- orchestrator: partial status + retry --------------------------------------
def _fake_stage(name, deps, fail_ids, all_ids):
    from voc import db
    m = types.SimpleNamespace(STAGE=name, DEPS=deps, NEEDS_MODEL=None, runs=0)
    m.input_hash = lambda conn: "h-" + name

    def run(conn):
        m.runs += 1
        for i in fail_ids():
            db.dead_letter(conn, stage=name, item_id=i, payload="", error="boom")
        return {"items": len(all_ids), "failed": len(fail_ids())}
    m.run = run
    return m


def test_partial_stage_not_cached_and_retry_failed():
    _setup({})
    from voc import db, orchestrator
    tmp = Path(tempfile.mkdtemp()) / "t.db"
    conn = db.connect(tmp)
    db.init_db(conn)
    failing = {"ids": ["a", "b"]}                       # 2/10 = 20% > 5%
    st = _fake_stage("sx", [], lambda: failing["ids"], list("abcdefghij"))
    orchestrator.REGISTRY = [st]

    orchestrator.run_pipeline(conn)
    assert st.runs == 1
    assert conn.execute("SELECT status FROM run_log").fetchone()[0] == "partial"
    assert db.open_dead_letters(conn) == {"sx": 2}

    failing["ids"] = ["a"]                              # 1/10 = 10%: still partial
    orchestrator.run_pipeline(conn)
    assert st.runs == 2                                 # not cached: re-ran by itself
    assert db.open_dead_letters(conn) == {"sx": 1}      # old letters closed, 1 re-opened

    failing["ids"] = []
    orchestrator.run_pipeline(conn)
    assert st.runs == 3 and db.open_dead_letters(conn) == {}
    orchestrator.run_pipeline(conn)
    assert st.runs == 3                                 # now 'ok' and cached

    # Under the threshold: cached as ok, but --retry-failed forces a retry.
    failing["ids"] = []
    db.dead_letter(conn, stage="sx", item_id="z", payload="", error="late")
    orchestrator.run_pipeline(conn)
    assert st.runs == 3                                 # cache hit despite open letter
    orchestrator.run_pipeline(conn, retry_failed=True)
    assert st.runs == 4 and db.open_dead_letters(conn) == {}
    conn.close()


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("PASS", name)
