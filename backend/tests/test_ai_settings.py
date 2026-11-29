"""AI provider settings: choices, key handling, and each provider's wire format (all faked)."""

import json
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.ai_settings import router as ai_router
from app.bootstrap import VoiceProviderRuntime
from app.contracts.ai_settings import AiSettingsError, InvalidAiSetting, LocalSetup, SecretStoreError
from app.contracts.llm import (
    HELPER_MODEL,
    Completed,
    EmbeddingError,
    LlmJsonError,
    StreamError,
    TextDelta,
)
from app.contracts.stt import SttConfigError, SttProviderError
from app.contracts.tts import TtsConfigError
from app.domain.ai_settings import AiPreferences, InvalidChoice, apply_changes, tts_sample_rate
from app.lib.llm.anthropic import AnthropicLlm, split_messages, supported_schema
from app.lib.llm.chat_completions import ChatCompletionsLlm
from app.lib.llm.router import LlmRouter
from app.lib.provider_directory import HttpProviderDirectory
from app.lib.secret_store import FileSecretStore
from app.lib.stt.cloud import CloudStt
from app.lib.tts.cloud import CloudSpeechTts
from app.services.ai_settings import AiSettingsService

KEY = "test-key-0123456789-abcdWXYZ"


class MemoryStore:
    def __init__(self):
        self.saved = AiPreferences()

    async def load(self):
        return self.saved

    async def save(self, preferences):
        self.saved = preferences
        return preferences


class MemorySecrets(dict):
    def set(self, provider, key):
        self[provider] = key

    def delete(self, provider):
        self.pop(provider, None)


def build_service(check="verified", secrets=None):
    directory = Mock()
    directory.check_key = AsyncMock(return_value=check)
    directory.models = AsyncMock(return_value=[])
    runtime = Mock()
    runtime.local_setup = AsyncMock(
        return_value=LocalSetup(
            apple_silicon=True,
            parakeet_package=True,
            parakeet_model=False,
            kokoro_installed=True,
            kokoro_running=False,
        )
    )
    runtime.search_by_meaning_available.return_value = False
    secrets = MemorySecrets() if secrets is None else secrets
    return AiSettingsService(MemoryStore(), secrets, directory, runtime), secrets


def mock_client(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


class ChoiceTests(unittest.TestCase):
    def test_switching_language_provider_resets_its_models(self):
        updated = apply_changes(AiPreferences(), {"llm_provider": "anthropic"})
        self.assertEqual(
            (updated.chat_model, updated.helper_model), ("claude-sonnet-5-5", "claude-haiku-5-5")
        )
        custom = apply_changes(updated, {"chat_model": "claude-opus-5-5"})
        self.assertEqual(custom.helper_model, "claude-haiku-5-5")

    def test_speech_providers_get_matching_models_and_voices(self):
        cloud = apply_changes(AiPreferences(), {"tts_provider": "openrouter", "stt_provider": "openai"})
        self.assertEqual((cloud.tts_model, cloud.tts_voice), ("hexgrad/kokoro-82m", "af_heart"))
        self.assertEqual(cloud.stt_model, "gpt-transcribe")
        local = apply_changes(cloud, {"tts_provider": "local", "stt_provider": "local"})
        self.assertEqual((local.tts_model, local.tts_voice, local.stt_model), ("kokoro", "", "parakeet"))

    def test_rejects_unusable_choices(self):
        for changes in (
            {"llm_provider": "gemini"},
            {"stt_provider": "anthropic"},
            {"chat_model": "two words"},
            {"tts_provider": "openai", "tts_model": "tts-1", "tts_voice": "marin"},
            {"tts_provider": "openrouter", "tts_model": "unknown/voice-model", "tts_voice": "a"},
        ):
            with self.subTest(changes=changes), self.assertRaises(InvalidChoice):
                apply_changes(AiPreferences(), changes)

    def test_only_known_audio_formats_are_accepted(self):
        self.assertEqual(tts_sample_rate("openrouter", "heygen/heygen-voice-1"), 44100)
        self.assertEqual(tts_sample_rate("openai", "gpt-4o-mini-tts"), 24000)
        with self.assertRaises(InvalidChoice):
            tts_sample_rate("openrouter", "deepgram/flux-tts")


class SecretStoreTests(unittest.TestCase):
    def test_keys_round_trip_in_an_owner_only_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "private" / "keys.json"
            store = FileSecretStore(path)
            self.assertIsNone(store.get("openai"))
            store.set("openai", KEY)
            store.set("anthropic", KEY + "2")
            self.assertEqual(store.get("openai"), KEY)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            store.delete("openai")
            self.assertEqual(json.loads(path.read_text()), {"anthropic": KEY + "2"})
            self.assertEqual([entry.name for entry in path.parent.iterdir()], ["keys.json"])

    def test_a_damaged_file_is_reported_and_never_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "keys.json"
            path.write_text("{damaged")
            store = FileSecretStore(path)
            with self.assertRaises(SecretStoreError):
                store.set("openai", KEY)
            self.assertEqual(path.read_text(), "{damaged")


class ServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_cloud_provider_needs_its_key_first(self):
        service, _ = build_service()
        await service.load()
        with self.assertRaisesRegex(InvalidAiSetting, "Add your Anthropic API key first"):
            await service.update({"llm_provider": "anthropic"})
        await service.save_key("anthropic", KEY)
        self.assertEqual((await service.update({"llm_provider": "anthropic"})).llm_provider, "anthropic")

    async def test_rejected_keys_are_not_saved_and_unreachable_ones_are(self):
        service, secrets = build_service(check="rejected")
        with self.assertRaisesRegex(InvalidAiSetting, "OpenAI rejected this key"):
            await service.save_key("openai", KEY)
        self.assertEqual(secrets, {})
        service, secrets = build_service(check="unverified")
        self.assertEqual(await service.save_key("openai", f"  {KEY}\n"), "unverified")
        self.assertEqual(secrets, {"openai": KEY})

    async def test_unknown_providers_and_malformed_keys_are_refused(self):
        service, secrets = build_service()
        for provider, key in (("gemini", KEY), ("openai", "short"), ("openai", "has spaces " * 4)):
            with self.subTest(provider=provider, key=key), self.assertRaises(InvalidAiSetting):
                await service.save_key(provider, key)
        self.assertEqual(secrets, {})


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.service, self.secrets = build_service()
        app = FastAPI()
        app.include_router(ai_router)
        app.state.ai_settings_service = self.service
        self.client = TestClient(app)
        import asyncio

        asyncio.run(self.service.load())

    def test_saved_keys_are_never_returned(self):
        saved = self.client.put("/api/settings/ai/keys/openai", json={"apiKey": KEY})
        read = self.client.get("/api/settings/ai")
        for response in (saved, read):
            self.assertEqual(response.status_code, 200, response.text)
            self.assertNotIn(KEY, response.text)
            self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(read.json()["keys"]["openai"], {"configured": True, "hint": "…WXYZ"})
        self.assertTrue(saved.json()["keyVerified"])
        removed = self.client.delete("/api/settings/ai/keys/openai").json()
        self.assertEqual(removed["keys"]["openai"], {"configured": False, "hint": None})

    def test_local_setup_reports_each_requirement(self):
        payload = self.client.get("/api/settings/ai/local-setup").json()
        self.assertEqual(
            payload,
            {
                "appleSilicon": True,
                "parakeetPackage": True,
                "parakeetModel": False,
                "kokoroInstalled": True,
                "kokoroRunning": False,
            },
        )

    def test_updates_use_frontend_names_and_report_clear_errors(self):
        refused = self.client.patch("/api/settings/ai", json={"llmProvider": "openai"})
        self.assertEqual(refused.status_code, 422)
        self.assertIn("API key first", refused.json()["detail"])
        updated = self.client.patch("/api/settings/ai", json={"chatModel": "openai/other-model"})
        self.assertEqual(updated.json()["preferences"]["chatModel"], "openai/other-model")
        for payload in ({}, {"chatModel": None}, {"apiKey": KEY}):
            self.assertEqual(self.client.patch("/api/settings/ai", json=payload).status_code, 422)


class SwitchingTests(unittest.IsolatedAsyncioTestCase):
    async def test_speech_switches_between_this_computer_and_openrouter_without_restarting(self):
        current = [AiPreferences()]
        runtime = VoiceProviderRuntime()
        runtime.use_ai_settings(lambda: current[0], {"openrouter": KEY}.get)
        runtime._tts_http = mock_client(lambda request: httpx.Response(200, json={"voices": ["af_heart"]}))
        runtime._parakeet = local_model = object()
        self.addAsyncCleanup(runtime.close)
        seen = []
        for provider in ("local", "openrouter", "local"):
            current[0] = apply_changes(current[0], {"stt_provider": provider, "tts_provider": provider})
            transcriber = runtime.create_batch_stt()
            speaker = runtime.create_tts_for_voice("af_heart")
            seen.append((transcriber is local_model, type(speaker).__name__, runtime.speech_identity()))
        local = (True, "KokoroFastApiTts", "local:kokoro:")
        self.assertEqual(
            seen,
            [local, (False, "CloudSpeechTts", "openrouter:hexgrad/kokoro-82m:af_heart"), local],
        )

    async def test_local_speech_is_ready_only_when_the_service_has_the_voice(self):
        runtime = VoiceProviderRuntime()
        self.addAsyncCleanup(runtime.close)
        for voices, expected in ((["af_heart"], True), (["bf_emma"], False)):
            runtime._tts_http = mock_client(
                lambda request, voices=voices: httpx.Response(200, json={"voices": voices})
            )
            self.assertEqual((await runtime.local_setup()).kokoro_running, expected)
            await runtime._tts_http.aclose()


class RouterTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_missing_key_explains_where_to_add_it(self):
        router = LlmRouter(AiPreferences, lambda provider: None)
        events = [event async for event in router.stream_chat([])]
        self.assertEqual(events, [StreamError("Add your OpenRouter API key in Settings.", "connect")])
        with self.assertRaisesRegex(LlmJsonError, "API key in Settings"):
            await router.complete_json("s", [], {}, schema_name="x")

    async def test_helper_requests_use_the_helper_model_and_new_keys_apply_at_once(self):
        preferences = AiPreferences(helper_model="openai/small")
        keys = {"openrouter": "first"}
        router = LlmRouter(lambda: preferences, keys.get)
        self.addAsyncCleanup(router.aclose)
        seen = []

        async def fake(adapter, *args, model=None, **kwargs):
            seen.append((adapter._client.api_key, model))
            return {}

        original = ChatCompletionsLlm.complete_json
        ChatCompletionsLlm.complete_json = fake
        try:
            await router.complete_json("s", [], {}, schema_name="x", model=HELPER_MODEL)
            keys["openrouter"] = "second"
            await router.complete_json("s", [], {}, schema_name="x")
        finally:
            ChatCompletionsLlm.complete_json = original
        self.assertEqual(seen, [("first", "openai/small"), ("second", None)])

    async def test_search_by_meaning_needs_openai_or_openrouter(self):
        preferences = AiPreferences(llm_provider="anthropic")
        router = LlmRouter(lambda: preferences, {"anthropic": KEY}.get)
        self.assertIsNone(router.embedding_provider())
        with self.assertRaisesRegex(EmbeddingError, "OpenAI or OpenRouter"):
            await router.embed(["a"], model="openai/text-embedding-3-small", dimensions=2)
        both = LlmRouter(lambda: preferences, {"anthropic": KEY, "openai": KEY}.get)
        self.assertEqual(both.embedding_provider(), "openai")


class OpenAiDialectTests(unittest.IsolatedAsyncioTestCase):
    async def test_openai_requests_omit_sampling_and_leave_room_for_reasoning(self):
        message = Mock(content='{"ok": true}', refusal=None)
        create = AsyncMock(return_value=Mock(choices=[Mock(message=message, finish_reason="stop")]))
        client = Mock()
        client.chat.completions.create = create
        llm = ChatCompletionsLlm(client, provider="openai", model="gpt-6-luna")
        self.assertEqual(await llm.complete_json("s", [], {}, schema_name="x", max_tokens=100), {"ok": True})
        sent = create.await_args.kwargs
        self.assertNotIn("temperature", sent)
        self.assertNotIn("max_tokens", sent)
        self.assertEqual((sent["max_completion_tokens"], sent["reasoning_effort"]), (4100, "low"))


def sse(*events):
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)


class AnthropicTests(unittest.IsolatedAsyncioTestCase):
    def llm(self, handler, model="claude-sonnet-5-5"):
        client = mock_client(handler)
        self.addAsyncCleanup(client.aclose)
        return AnthropicLlm(client, api_key=KEY, model=model)

    async def test_streams_a_reply_with_one_system_prompt_and_no_sampling_settings(self):
        requests = []

        def handle(request):
            requests.append(request)
            return httpx.Response(
                200,
                text=sse(
                    {"type": "message_start", "message": {"usage": {"input_tokens": 3}}},
                    {"type": "ping"},
                    {"type": "content_block_delta", "delta": {"type": "thinking_delta", "thinking": "x"}},
                    {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Hi!"}},
                    {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {}},
                    {"type": "message_stop"},
                ),
            )

        messages = [
            {"role": "system", "content": "Teach."},
            {"role": "system", "content": "Be kind."},
            {"role": "user", "content": "Hello"},
        ]
        events = [event async for event in self.llm(handle).stream_chat(messages)]
        self.assertEqual(events, [TextDelta("Hi!"), Completed("stop", {"input_tokens": 3})])
        body = json.loads(requests[0].content)
        self.assertEqual(body["system"], "Teach.\n\nBe kind.")
        self.assertEqual(body["messages"], [{"role": "user", "content": "Hello"}])
        self.assertEqual(body["output_config"], {"effort": "low"})
        self.assertFalse({"temperature", "top_p", "top_k"} & set(body))
        self.assertEqual(requests[0].headers["x-api-key"], KEY)
        self.assertEqual(requests[0].url.host, "api.anthropic.com")

    async def test_failures_and_cut_streams_become_safe_errors(self):
        cut = sse({"type": "content_block_delta", "delta": {"type": "text_delta", "text": "Hi"}})
        refusal = sse({"type": "message_delta", "delta": {"stop_reason": "refusal"}})
        for response in (
            httpx.Response(401, json={"error": "private"}),
            httpx.Response(200, text=cut),
            httpx.Response(200, text=refusal),
            httpx.Response(200, text="data: not json\n\n"),
        ):
            llm = self.llm(lambda request, response=response: response)
            events = [event async for event in llm.stream_chat([{"role": "user", "content": "a"}])]
            self.assertIsInstance(events[-1], StreamError)
            self.assertNotIn("private", events[-1].message)

    async def test_structured_answers_use_a_supported_schema(self):
        requests = []

        def handle(request):
            requests.append(json.loads(request.content))
            return httpx.Response(
                200,
                json={"stop_reason": "end_turn", "content": [{"type": "text", "text": '{"a": 1}'}]},
            )

        schema = {
            "type": "object",
            "properties": {"pattern": {"type": "integer", "minimum": 0, "maximum": 4}},
        }
        llm = self.llm(handle, model="claude-haiku-4-5")
        self.assertEqual(await llm.complete_json("s", [], schema, schema_name="x"), {"a": 1})
        sent = requests[0]["output_config"]
        self.assertNotIn("effort", sent)
        self.assertEqual(sent["format"]["schema"]["properties"], {"pattern": {"type": "integer"}})
        self.assertIn("minimum", schema["properties"]["pattern"], "the caller's schema is unchanged")

    async def test_incomplete_answers_are_never_accepted(self):
        for stop in ("max_tokens", "refusal"):
            payload = {"stop_reason": stop, "content": [{"type": "text", "text": '{"a": 1}'}]}
            llm = self.llm(lambda request, payload=payload: httpx.Response(200, json=payload))
            with self.assertRaises(LlmJsonError):
                await llm.complete_json("s", [], {}, schema_name="x")

    def test_conversations_always_start_and_end_with_the_learner(self):
        _, turns = split_messages([{"role": "assistant", "content": "Welcome"}])
        self.assertEqual([turn["role"] for turn in turns], ["user", "assistant", "user"])
        self.assertEqual(split_messages([{"role": "system", "content": "s"}])[1][0]["role"], "user")
        self.assertEqual(supported_schema({"oneOf": [{"minLength": 1}]}), {"anyOf": [{}]})


class CloudSpeechTests(unittest.IsolatedAsyncioTestCase):
    def transcriber(self, provider, model, handler):
        client = httpx.Client(transport=httpx.MockTransport(handler))
        self.addCleanup(client.close)
        return CloudStt(provider=provider, api_key=KEY, model=model, client=client)

    def test_each_provider_receives_its_own_transcription_format(self):
        requests = []

        def handle(request):
            requests.append(request)
            return httpx.Response(200, json={"text": " Hello there. "})

        for provider, model in (("openai", "gpt-transcribe"), ("openrouter", "openai/gpt-transcribe")):
            result = self.transcriber(provider, model, handle).transcribe(b"RIFFaudio")
            self.assertEqual(result.text, "Hello there.")
        openai, openrouter = requests
        self.assertEqual(openai.url.host, "api.openai.com")
        self.assertIn(b'name="languages[]"', openai.content)
        self.assertIn(b"recording.wav", openai.content)
        self.assertEqual(openrouter.url.host, "openrouter.ai")
        self.assertEqual(
            json.loads(openrouter.content)["input_audio"], {"data": "UklGRmF1ZGlv", "format": "wav"}
        )

    def test_transcription_failures_are_safe(self):
        failing = self.transcriber("openai", "gpt-transcribe", lambda r: httpx.Response(500, text="x"))
        with self.assertRaisesRegex(SttProviderError, "OpenAI could not transcribe"):
            failing.transcribe(b"a")
        with self.assertRaisesRegex(SttConfigError, "API key in Settings"):
            CloudStt(provider="openai", api_key=None, model="gpt-transcribe").transcribe(b"a")

    def speech(self, handler, *, api_key=KEY, model="hexgrad/kokoro-82m"):
        client = mock_client(handler)
        self.addAsyncCleanup(client.aclose)
        return CloudSpeechTts(
            provider="openrouter",
            api_key=api_key,
            model=model,
            voice="af_heart",
            sample_rate=24000,
            client=client,
        )

    async def test_cloud_speech_streams_pcm(self):
        requests = []

        def handle(request):
            requests.append(request)
            return httpx.Response(200, content=b"\x01\x00" * 50)

        adapter = self.speech(handle)
        adapter.set_speed(0.75)
        self.assertEqual(await adapter.synthesize("Hello."), (b"\x01\x00" * 50, 24000))
        self.assertEqual(
            json.loads(requests[0].content),
            {
                "model": "hexgrad/kokoro-82m",
                "input": "Hello.",
                "voice": "af_heart",
                "response_format": "pcm",
                "speed": 0.75,
            },
        )
        self.assertEqual(requests[0].headers["authorization"], f"Bearer {KEY}")

    async def test_cloud_speech_needs_a_key(self):
        with self.assertRaisesRegex(TtsConfigError, "API key in Settings"):
            await self.speech(lambda r: httpx.Response(200), api_key=None).connect()


class DirectoryTests(unittest.IsolatedAsyncioTestCase):
    def directory(self, handler):
        client = mock_client(handler)
        self.addAsyncCleanup(client.aclose)
        return HttpProviderDirectory(client)

    async def test_key_checks_separate_rejection_from_outage(self):
        def offline(request):
            raise httpx.ConnectError("offline")

        for handler, expected in (
            (lambda r: httpx.Response(200, json={"data": []}), "verified"),
            (lambda r: httpx.Response(401), "rejected"),
            (lambda r: httpx.Response(503), "unverified"),
            (offline, "unverified"),
        ):
            for provider in ("openrouter", "openai", "anthropic"):
                self.assertEqual(await self.directory(handler).check_key(provider, KEY), expected)

    async def test_openrouter_voice_list_only_offers_playable_models(self):
        data = [
            {"id": "hexgrad/kokoro-82m", "supported_voices": ["af_heart"]},
            {"id": "deepgram/flux-tts", "supported_voices": ["flux"]},
            {"id": "google/no-voices-tts", "supported_voices": None},
        ]
        directory = self.directory(lambda r: httpx.Response(200, json={"data": data}))
        options = await directory.models("openrouter", "tts", None)
        self.assertEqual([(o.id, o.voices) for o in options], [("hexgrad/kokoro-82m", ("af_heart",))])

    async def test_model_lists_fail_safely(self):
        directory = self.directory(lambda r: httpx.Response(500, text="private"))
        with self.assertRaisesRegex(AiSettingsError, "could not be loaded"):
            await directory.models("openrouter", "llm", None)
        with self.assertRaisesRegex(AiSettingsError, "API key"):
            await directory.models("openai", "llm", None)
        self.assertEqual(await directory.models("anthropic", "tts", None), [])


if __name__ == "__main__":
    unittest.main()
