"""Phase 1 unit tests: session lifecycle, tenant isolation, stream tokens, and sandbox providers."""
from uuid import uuid4

import pytest

from voice_engine.exceptions import CallSessionError, TenantIsolationError
from voice_engine.observability.metrics import CallLatencyMetrics
from voice_engine.providers.llm.streaming_adapter import NexusVoiceLLMAdapter, split_sentences_for_tts
from voice_engine.providers.stt.sandbox import SandboxSTTProvider
from voice_engine.providers.telephony.sandbox import SandboxTelephonyProvider
from voice_engine.providers.telephony.twilio_adapter import TwilioTelephonyProvider
from voice_engine.providers.tts.sandbox import SandboxTTSProvider
from voice_engine.sessions.models import CallDirection, CallStatus, TranscriptSegment
from voice_engine.sessions.redis_state import RedisSessionStore, session_redis_key
from voice_engine.sessions.session_manager import (
    CallSessionManager,
    mint_stream_token,
    verify_stream_token,
)


def test_session_lifecycle_and_invalid_transition():
    org_id = uuid4()
    agent_id = uuid4()
    version_id = uuid4()
    mgr = CallSessionManager(store=RedisSessionStore())

    session = mgr.create_session(
        organization_id=org_id,
        agent_id=agent_id,
        agent_version_id=version_id,
        direction=CallDirection.OUTBOUND,
        to_number="+14155550199",
    )
    assert session.status == CallStatus.INITIATED
    assert session.is_sandbox is True

    session = mgr.transition(org_id, session.call_session_id, CallStatus.RINGING)
    assert session.status == CallStatus.RINGING

    session = mgr.transition(org_id, session.call_session_id, CallStatus.IN_PROGRESS)
    assert session.answered_at is not None

    session = mgr.append_transcript(
        org_id,
        session.call_session_id,
        TranscriptSegment(speaker="PROSPECT", text="Tell me about pricing.", language="en"),
    )
    assert len(session.transcript) == 1

    session = mgr.transition(org_id, session.call_session_id, CallStatus.COMPLETED)
    assert session.ended_at is not None

    with pytest.raises(CallSessionError):
        mgr.transition(org_id, session.call_session_id, CallStatus.IN_PROGRESS)


def test_session_cross_tenant_isolation():
    org_a = uuid4()
    org_b = uuid4()
    mgr = CallSessionManager(store=RedisSessionStore())
    session_a = mgr.create_session(
        organization_id=org_a,
        agent_id=uuid4(),
        agent_version_id=uuid4(),
    )

    assert session_redis_key(org_a, session_a.call_session_id).startswith(f"voice:{org_a}:session:")
    with pytest.raises(CallSessionError):
        mgr.get_session(org_b, session_a.call_session_id)


def test_stream_token_signing_and_tamper_rejection():
    org_a = uuid4()
    org_b = uuid4()
    call_id = uuid4()

    token = mint_stream_token(org_a, call_id, ttl_seconds=60)
    assert verify_stream_token(token, org_a, call_id) is True
    assert verify_stream_token(token, org_b, call_id) is False
    assert verify_stream_token(token, org_a, uuid4()) is False

    expired = mint_stream_token(org_a, call_id, ttl_seconds=-10)
    assert verify_stream_token(expired, org_a, call_id) is False


@pytest.mark.asyncio
async def test_sandbox_providers_pipeline():
    telephony = SandboxTelephonyProvider()
    assert telephony.is_sandbox is True
    call_res = await telephony.initiate_outbound_call(
        from_number="+14155550100",
        to_number="+14155550199",
        webhook_url="https://example.invalid/webhook",
    )
    assert call_res.is_sandbox is True
    assert call_res.provider == "SANDBOX"

    stt = SandboxSTTProvider()
    async def _audio_gen():
        yield b"TEXT:What is the price?"
    events = [ev async for ev in stt.stream_transcribe(_audio_gen())]
    assert len(events) == 1
    assert events[0].text == "What is the price?"

    llm = NexusVoiceLLMAdapter(llm_provider=None)
    assert llm.is_sandbox is True
    chunks = [c async for c in llm.stream_response([{"role": "user", "content": "What is the price?"}])]
    assert len(chunks) == 1
    assert "approved pricing" in chunks[0].text.lower()

    tts = SandboxTTSProvider()
    audio_chunks = [a async for a in tts.stream_synthesize(chunks[0].text, voice_id="alloy")]
    assert len(audio_chunks) == 1
    assert audio_chunks[0].audio_bytes.startswith(b"AUDIO[alloy|en]:")


def test_twilio_signature_verification():
    provider = TwilioTelephonyProvider(account_sid="AC123", auth_token="secret_token")
    assert provider.verify_webhook_signature(
        url="https://example.com/voice",
        params={"CallSid": "CA123"},
        signature="invalid",
    ) is False


def test_sentence_splitter_english_and_hindi():
    parts = split_sentences_for_tts("Hello! How are you? मैं ठीक हूँ। धन्यवाद।")
    assert len(parts) == 4


def test_latency_metrics_summary():
    m = CallLatencyMetrics()
    m.record_turn(stt_ms=120, llm_ttft=210, tts_ttfb=140, total_ttfa=470)
    m.record_turn(stt_ms=100, llm_ttft=190, tts_ttfb=120, total_ttfa=410)
    m.barge_in_count = 1
    summary = m.summary()
    assert summary["avg_ttfa_ms"] == 440.0
    assert summary["barge_in_count"] == 1
    assert summary["turn_count"] == 2
