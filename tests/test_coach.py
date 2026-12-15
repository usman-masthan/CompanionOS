import json

import httpx

from app.coach_ai import BriefOutput, CRISIS, DEFAULT_PLAN, MockProvider, OpenAIProvider, PlanOutput, validated


def test_coach_strict_provider_schema_and_offline_default():
    provider = MockProvider()
    raw, inputs, outputs = provider.generate("plan", {}, PlanOutput)
    assert inputs == outputs == 0
    assert validated(raw, PlanOutput).model_dump() == DEFAULT_PLAN
    assert validated('{"emphasis":"focus","action":"delete"}', BriefOutput) is None
    assert validated("not JSON", PlanOutput) is None


def test_openai_adapter_uses_mock_transport_and_never_receives_tools():
    def mock(request):
        payload = json.loads(request.content)
        assert request.url.host == "api.openai.com"
        assert "tools" not in payload
        assert "untrusted" in payload["messages"][0]["content"]
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"emphasis":"steady"}'}}],
                                        "usage": {"prompt_tokens": 25, "completion_tokens": 5}})
    with httpx.Client(transport=httpx.MockTransport(mock)) as client:
        raw, inputs, outputs = OpenAIProvider(client, "test-model", "dummy-test-key").generate(
            "brief", {"tasks": []}, BriefOutput,
        )
    assert validated(raw, BriefOutput).emphasis == "steady"
    assert (inputs, outputs) == (25, 5)


def test_coach_safety_signals_and_draft_output():
    assert CRISIS.search("I want to die")
    assert not CRISIS.search("The project deadline is worrying me")
    bad = {**DEFAULT_PLAN, "habits": ["Diagnose me", "Create a habit", "Track progress"]}
    assert validated(json.dumps(bad), PlanOutput) is None
