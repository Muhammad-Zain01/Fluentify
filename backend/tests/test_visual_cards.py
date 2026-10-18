"""Visual teaching cards: schema, streaming extraction, turn events, history, and storage."""

import asyncio
import json
import os
import unittest
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker
from support.providers import voice_providers
from support.speech import FakeSpeech, RecordingSink

from app.contracts.llm import Completed, TextDelta
from app.contracts.voice import (
    AssistantTextDelta,
    AssistantTextDone,
    AssistantUi,
    ReplyCard,
    ReplyCardDropped,
    ReplyText,
    SpeechPhrase,
    TurnCompleted,
    TurnFailed,
)
from app.controllers.voice_event_dispatcher import VoiceEventDispatcher
from app.domain.learning_ui import (
    MAX_BLOCK_BYTES,
    CardError,
    card_json_schema,
    card_speech,
    context_content,
    validate_card,
    validate_parts,
)
from app.services.voice.context import visual_card_instructions
from app.services.voice.conversation import ConversationBuffer, llm_messages
from app.services.voice.reply_stream import ReplyStreamService
from app.services.voice.state import INTERRUPTED_MARKER
from app.services.voice.turn import VoiceTurnService
from app.services.voice.visual_blocks import CLOSE_TAG, OPEN_TAG, BlockCard, BlockText, VisualBlockParser

EXAMPLES = {
    "correction": {
        "items": [
            {
                "original": "Yesterday I go to work.",
                "corrected": "Yesterday I went to work.",
                "reason": "Use the past tense for a completed action.",
            }
        ]
    },
    "alternative": {
        "original": "I want some help.",
        "alternative": "Could you help me, please?",
        "explanation": "Both are acceptable. The second is a more polite request.",
    },
    "vocabulary": {
        "expression": "figure out",
        "meaning": "Understand something or find a solution.",
        "example": "I need to figure out why the microphone stopped working.",
    },
    "grammar": {
        "rule": "Use a plural noun after 'one of'.",
        "pattern": "one of + plural noun",
        "example": "This is one of the most important tasks.",
    },
    "pronunciation": {
        "word": "important",
        "pronunciation": "im-POR-tuhnt",
        "tip": "Stress the second syllable.",
    },
    "practice": {
        "instruction": "Describe one thing you did yesterday using the past tense.",
        "hint": "You can start with: Yesterday I...",
    },
}
CORRECTION = {"type": "correction", "data": EXAMPLES["correction"]}
PRACTICE = {"type": "practice", "data": {"instruction": "Say one more sentence about yesterday."}}


def block(card) -> str:
    return f"{OPEN_TAG}\n{json.dumps(card, ensure_ascii=False)}\n{CLOSE_TAG}"


REPLY = (
    f"You're describing yesterday, so use the past tense.\n\n{block(CORRECTION)}\n\n"
    "Can you try another sentence about yesterday?"
)


def run_parser(chunks):
    parser = VisualBlockParser()
    items = []
    for chunk in chunks:
        items.extend(parser.feed(chunk))
    items.extend(parser.finish())
    return items


def summarize(items):
    """Merge adjacent text so results compare independently of chunking."""
    out = []
    for item in items:
        if isinstance(item, BlockText) and out and out[-1][0] == "text":
            out[-1] = ("text", out[-1][1] + item.text)
        elif isinstance(item, BlockText):
            out.append(("text", item.text))
        elif isinstance(item, BlockCard):
            out.append(("card", item.card))
        else:
            out.append(("dropped", item.reason))
    # Spacing before a tag may stream out first; the turn trims it from the part.
    return [(kind, value.strip() if kind == "text" else value) for kind, value in out]


class CardSchemaTests(unittest.TestCase):
    def test_each_example_validates(self):
        for card_type, data in EXAMPLES.items():
            with self.subTest(card_type):
                self.assertEqual(
                    validate_card({"type": card_type, "data": data}), {"type": card_type, "data": data}
                )

    def test_practice_hint_is_optional_but_never_null(self):
        self.assertEqual(validate_card(PRACTICE), PRACTICE)
        with self.assertRaises(CardError):
            validate_card({"type": "practice", "data": {"instruction": "Try it.", "hint": None}})

    def test_strings_are_trimmed(self):
        card = validate_card({"type": "practice", "data": {"instruction": "  Try it.  "}})
        self.assertEqual(card["data"]["instruction"], "Try it.")

    def test_corrections_list_several_fixes_with_optional_reasons(self):
        items = [
            {"original": "I go yesterday", "corrected": "I went yesterday", "reason": "Past tense"},
            {"original": "friction to join that meeting", "corrected": "trouble joining the meeting"},
        ]
        card = validate_card({"type": "correction", "data": {"items": items}})
        self.assertEqual(card["data"]["items"], items)
        self.assertEqual(
            validate_card({"type": "vocabulary", "data": {"expression": "x", "meaning": "y"}})["data"],
            {"expression": "x", "meaning": "y"},
        )

    def test_single_fix_corrections_require_the_current_items_format(self):
        legacy = {
            "type": "correction",
            "data": {"original": "I go", "corrected": "I went", "reason": "Past."},
        }
        with self.assertRaises(CardError):
            validate_card(legacy)
        self.assertIsNone(validate_parts([legacy]))

    def test_invalid_cards_are_rejected(self):
        cases = {
            "version key": {"type": "correction", "version": 1, "data": EXAMPLES["correction"]},
            "extra data key": {"type": "correction", "data": {**EXAMPLES["correction"], "html": "<b>x</b>"}},
            "unknown type": {"type": "quiz", "data": {"question": "?"}},
            "text is not a card": {"type": "text", "data": {"text": "Hello"}},
            "missing field": {"type": "grammar", "data": {"rule": "A rule.", "example": "An example."}},
            "no corrections": {"type": "correction", "data": {"items": []}},
            "too many corrections": {
                "type": "correction",
                "data": {"items": [{"original": f"I go {n}", "corrected": f"I went {n}"} for n in range(5)]},
            },
            "correction item extra key": {
                "type": "correction",
                "data": {"items": [{"original": "I go", "corrected": "I went", "html": "<b>x</b>"}]},
            },
            "legacy correction extra key": {
                "type": "correction",
                "data": {"original": "I go", "corrected": "I went", "reason": "Past.", "html": "<b>x</b>"},
            },
            "empty field": {"type": "vocabulary", "data": {**EXAMPLES["vocabulary"], "meaning": "   "}},
            "number is not coerced": {
                "type": "pronunciation",
                "data": {**EXAMPLES["pronunciation"], "word": 7},
            },
            "list is not coerced": {"type": "practice", "data": {"instruction": ["Try", "it"]}},
            "too long": {"type": "vocabulary", "data": {**EXAMPLES["vocabulary"], "expression": "x" * 101}},
            "missing data": {"type": "practice"},
            "not an object": ["practice"],
        }
        for name, card in cases.items():
            with self.subTest(name), self.assertRaises(CardError):
                validate_card(card)

    def test_generated_schema_drives_the_prompt(self):
        schema = card_json_schema()
        self.assertEqual(
            set(schema["discriminator"]["mapping"]),
            {"correction", "alternative", "vocabulary", "grammar", "pronunciation", "practice", "clue"},
        )
        self.assertNotIn("version", json.dumps(schema))
        prompt = visual_card_instructions()
        self.assertIn(json.dumps(schema, separators=(",", ":")), prompt)
        self.assertNotIn("{{CARD_SCHEMA}}", prompt)

    def test_stored_parts_are_validated(self):
        parts = [{"type": "text", "data": {"text": "Hi."}}, CORRECTION]
        self.assertEqual(validate_parts(parts), parts)
        self.assertIsNone(
            validate_parts([{"type": "text", "data": {"text": "Hi."}}, {"type": "quiz", "data": {}}])
        )
        self.assertIsNone(validate_parts([CORRECTION, CORRECTION, PRACTICE]))
        self.assertIsNone(validate_parts("not a list"))

    def test_context_serialization_is_plain_and_ordered(self):
        text = context_content(
            [
                {"type": "text", "data": {"text": "Use the past tense. "}},
                CORRECTION,
                {"type": "text", "data": {"text": "Try again?"}},
            ]
        )
        self.assertTrue(text.startswith("Use the past tense.\n\n[Shown correction card"))
        self.assertIn("Yesterday I go to work. -> Yesterday I went to work. (Use the past tense", text)
        self.assertTrue(text.endswith("Try again?"))
        self.assertNotIn("{", text)

    def test_correction_speech_reads_each_fix_like_a_teacher(self):
        card = {
            "type": "correction",
            "data": {
                "items": [
                    {
                        "original": "a lot of issues in the past",
                        "corrected": "There have been a lot of issues in the past",
                        "reason": "this needs a subject and a verb",
                    },
                    {"original": "I will be going to implement React.", "corrected": "Are you using React?"},
                ]
            },
        }
        self.assertEqual(
            card_speech(validate_card(card)),
            'First, instead of "a lot of issues in the past", say '
            '"There have been a lot of issues in the past." This needs a subject and a verb. '
            'Second, instead of "I will be going to implement React", say "Are you using React?"',
        )
        self.assertEqual(
            card_speech(CORRECTION),
            'Instead of "Yesterday I go to work", say "Yesterday I went to work." '
            "Use the past tense for a completed action.",
        )

    def test_only_corrections_are_spoken(self):
        for kind, data in EXAMPLES.items():
            with self.subTest(kind=kind):
                speech = card_speech({"type": kind, "data": data})
                self.assertEqual(bool(speech), kind == "correction")
                self.assertNotIn("{", speech)


class VisualBlockParserTests(unittest.TestCase):
    expected = [
        ("text", "You're describing yesterday, so use the past tense."),
        ("card", CORRECTION),
        ("text", "Can you try another sentence about yesterday?"),
    ]

    def test_every_single_split_point_gives_the_same_result(self):
        for split in range(len(REPLY) + 1):
            with self.subTest(split=split):
                self.assertEqual(summarize(run_parser([REPLY[:split], REPLY[split:]])), self.expected)

    def test_character_by_character_stream(self):
        self.assertEqual(summarize(run_parser(list(REPLY))), self.expected)

    def test_text_never_contains_tags_or_json_at_any_split(self):
        for split in range(len(REPLY) + 1):
            text = "".join(
                item.text
                for item in run_parser([REPLY[:split], REPLY[split:]])
                if isinstance(item, BlockText)
            )
            self.assertNotIn("<", text)
            self.assertNotIn("{", text)

    def test_escaped_quotes_unicode_and_marker_like_text_inside_strings(self):
        card = {
            "type": "vocabulary",
            "data": {
                "expression": "café ☕ “quote”",
                "meaning": 'He said "</json>" then \\ left.',
                "example": 'Use <json> tags carefully: "{[}]".',
            },
        }
        reply = f"Here is a word. {block(card)} Nice!"
        for size in (1, 2, 3, 7):
            chunks = [reply[index : index + size] for index in range(0, len(reply), size)]
            with self.subTest(size=size):
                self.assertEqual(
                    summarize(run_parser(chunks)),
                    [("text", "Here is a word."), ("card", card), ("text", "Nice!")],
                )

    def test_more_than_two_cards_are_dropped_silently(self):
        reply = f"One. {block(CORRECTION)} Two. {block(PRACTICE)} Three. {block(PRACTICE)} Done."
        result = summarize(run_parser([reply]))
        self.assertEqual(
            [kind for kind, _ in result], ["text", "card", "text", "card", "text", "dropped", "text"]
        )
        self.assertEqual(result[5], ("dropped", "card limit reached"))

    def test_invalid_card_is_dropped_and_text_continues(self):
        bad = {"type": "correction", "version": 2, "data": EXAMPLES["correction"]}
        self.assertEqual(
            summarize(run_parser([f"Before. {block(bad)} After."])),
            [("text", "Before."), ("dropped", "invalid card: 1 schema error(s)"), ("text", "After.")],
        )

    def test_malformed_json_skips_to_the_closing_tag(self):
        result = summarize(run_parser(['Before. <json>{"type": "correction", "data": }}</json> After.']))
        self.assertEqual(result[0], ("text", "Before."))
        self.assertEqual(result[1][0], "dropped")
        self.assertEqual(result[-1], ("text", "After."))

    def test_content_after_json_before_close_is_dropped(self):
        result = summarize(run_parser([f"A. <json>{json.dumps(PRACTICE)} trailing</json> B."]))
        self.assertEqual(
            result, [("text", "A."), ("dropped", "unexpected content after JSON"), ("text", "B.")]
        )

    def test_missing_closing_tag_suppresses_the_rest(self):
        result = summarize(
            run_parser([f"Before. <json>{json.dumps(PRACTICE)} Spoken text that must not leak."])
        )
        self.assertEqual(result[0], ("text", "Before."))
        self.assertTrue(all(kind == "dropped" for kind, _ in result[1:]))

    def test_unfinished_block_and_partial_marker_are_discarded_at_end(self):
        self.assertEqual(
            summarize(run_parser(['Hello. <json>{"type": "pra'])),
            [("text", "Hello."), ("dropped", "unfinished block")],
        )
        self.assertEqual(summarize(run_parser(["Hello. <js"])), [("text", "Hello.")])

    def test_angle_brackets_in_ordinary_text_are_kept(self):
        self.assertEqual(
            summarize(run_parser(["3 < 5 and <b> is ", "not a <jsonx> tag."])),
            [("text", "3 < 5 and <b> is not a <jsonx> tag.")],
        )

    def test_oversized_block_is_dropped_while_buffering(self):
        parser = VisualBlockParser()
        items = parser.feed('Hi. <json>{"type":"practice","data":{"instruction":"' + "x" * MAX_BLOCK_BYTES)
        self.assertEqual(summarize(items), [("text", "Hi."), ("dropped", "oversized block")])
        self.assertLess(len(parser._buffer), len(CLOSE_TAG))
        items = parser.feed('"}}</json> Later.')
        self.assertEqual(summarize(items), [("text", "Later.")])

    def test_empty_block_and_non_object_are_dropped(self):
        self.assertEqual(
            summarize(run_parser(["A. <json></json> B."])),
            [("text", "A."), ("dropped", "block does not contain a JSON object"), ("text", "B.")],
        )
        self.assertEqual(summarize(run_parser(['A. <json>["practice"]</json> B.']))[1][0], "dropped")


class ScriptedLlm:
    def __init__(self, chunks, *, pause_after=None, pause=0.0):
        self.chunks, self.pause_after, self.pause = chunks, pause_after, pause
        self.messages = None

    async def stream_chat(self, messages):
        self.messages = messages
        for index, chunk in enumerate(self.chunks):
            yield TextDelta(chunk)
            if self.pause_after is not None and index in self.pause_after:
                await asyncio.sleep(self.pause)
        yield Completed("stop", None)


class ReplyStreamCardTests(unittest.IsolatedAsyncioTestCase):
    async def collect(self, llm, **options):
        return [event async for event in ReplyStreamService(**options).stream_reply(llm, [])]

    async def test_speech_never_receives_tags_or_json(self):
        for size in (1, 4, 9, 50):
            chunks = [REPLY[index : index + size] for index in range(0, len(REPLY), size)]
            events = await self.collect(ScriptedLlm(chunks))
            speech = " ".join(event.text for event in events if isinstance(event, SpeechPhrase))
            text = "".join(event.text for event in events if isinstance(event, ReplyText))
            with self.subTest(size=size):
                self.assertEqual(
                    " ".join(speech.split()),
                    "You're describing yesterday, so use the past tense. "
                    'Instead of "Yesterday I go to work", say "Yesterday I went to work." '
                    "Use the past tense for a completed action. "
                    "Can you try another sentence about yesterday?",
                )
                self.assertNotIn("Instead of", text)
                self.assertEqual(
                    [event.card for event in events if isinstance(event, ReplyCard)], [CORRECTION]
                )

    async def test_paragraph_before_a_card_is_flushed_as_its_own_phrase(self):
        events = await self.collect(ScriptedLlm([f"No full stop here {block(PRACTICE)} Next part."]))
        phrases = [event.text for event in events if isinstance(event, SpeechPhrase)]
        self.assertEqual(phrases, ["No full stop here", "Next part."])
        kinds = [type(event).__name__ for event in events if not isinstance(event, ReplyText)]
        self.assertLess(kinds.index("SpeechPhrase"), kinds.index("ReplyCard"))

    async def test_correction_is_spoken_after_its_card_but_not_added_to_chat_text(self):
        events = await self.collect(
            ScriptedLlm([f"One fix below. {block(CORRECTION)} {block(PRACTICE)} Ready?"])
        )
        kinds = [type(event).__name__ for event in events if not isinstance(event, ReplyText)]
        phrases = [event.text.strip() for event in events if isinstance(event, SpeechPhrase)]
        self.assertEqual(
            phrases,
            [
                "One fix below.",
                'Instead of "Yesterday I go to work", say "Yesterday I went to work."',
                "Use the past tense for a completed action.",
                "Ready?",
            ],
        )
        self.assertEqual(
            kinds[:6],
            ["SpeechPhrase", "ReplyCard", "SpeechPhrase", "SpeechPhrase", "ReplyCard", "SpeechPhrase"],
        )
        text = "".join(event.text for event in events if isinstance(event, ReplyText))
        # Spacing around blocks belongs to the layout; the parts keep the text apart.
        self.assertEqual(text, "One fix below.Ready?")

    async def test_timeout_flush_during_a_paused_block_speaks_nothing_from_it(self):
        long_text = "This is a long sentence that keeps going without any punctuation at all for a while "
        card = json.dumps(
            {
                "type": "vocabulary",
                "data": {
                    "expression": "keep going",
                    "meaning": "Continue without stopping even when it is hard to",
                    "example": "We kept going until the end of the long road home",
                },
            }
        )
        chunks = [long_text, OPEN_TAG, card[:40], card[40:], CLOSE_TAG, " Done."]
        events = await self.collect(ScriptedLlm(chunks, pause_after={0, 1, 2}, pause=0.03), flush_wait_ms=5)
        speech = "".join(event.text for event in events if isinstance(event, SpeechPhrase))
        self.assertEqual(" ".join(speech.split()), long_text + "Done.")
        self.assertEqual(sum(isinstance(event, ReplyCard) for event in events), 1)

    async def test_dropped_card_is_reported_without_content(self):
        events = await self.collect(ScriptedLlm(['Hi. <json>{"type":"secret quiz","data":{}}</json> Bye.']))
        dropped = [event for event in events if isinstance(event, ReplyCardDropped)]
        self.assertEqual(len(dropped), 1)
        self.assertNotIn("secret", dropped[0].reason)


class TurnCardTests(unittest.IsolatedAsyncioTestCase):
    def make_service(self, llm, *, persist=None):
        sink = RecordingSink()
        history = ConversationBuffer(persist_message=persist)
        history.append("user", "Yesterday I go to work.")
        speech = FakeSpeech()

        async def close_socket():
            pass

        service = VoiceTurnService(
            session_id="cards",
            deps=voice_providers(create_llm=lambda: llm, create_streaming_tts=lambda: speech),
            sink=sink,
            conversations=history,
            request_close=close_socket,
        )
        self.addAsyncCleanup(service.drop_tts)
        return service, sink, history, speech

    async def run_turn(self, service):
        await service.start("input")
        await asyncio.wait_for(service.active_turn.task, 1)

    async def test_ordered_parts_events_history_and_persistence(self):
        persist = AsyncMock()
        llm = ScriptedLlm([REPLY[:30], REPLY[30:90], REPLY[90:]])
        service, sink, history, speech = self.make_service(llm, persist=persist)
        await self.run_turn(service)

        deltas = [event for event in sink.events if isinstance(event, AssistantTextDelta)]
        cards = [event for event in sink.events if isinstance(event, AssistantUi)]
        self.assertEqual(len(cards), 1)
        self.assertEqual((cards[0].part_index, cards[0].ui), (1, CORRECTION))
        self.assertEqual({event.part_index for event in deltas}, {0, 2})
        self.assertEqual([event.sequence for event in deltas], list(range(len(deltas))))
        done = next(event for event in sink.events if isinstance(event, AssistantTextDone))
        expected_text = "You're describing yesterday, so use the past tense.\n\nCan you try another sentence about yesterday?"
        self.assertEqual(done.text, expected_text)
        self.assertEqual(
            done.parts,
            [
                {"type": "text", "data": {"text": "You're describing yesterday, so use the past tense."}},
                CORRECTION,
                {"type": "text", "data": {"text": "Can you try another sentence about yesterday?"}},
            ],
        )
        self.assertTrue(any(isinstance(event, TurnCompleted) for event in sink.events))
        self.assertNotIn("json", "".join(speech.phrases))
        self.assertNotIn("{", "".join(speech.phrases))

        persist.assert_awaited_once_with("assistant", expected_text, parts=done.parts)
        saved = history.snapshot()[-1]
        self.assertEqual((saved["content"], saved["parts"]), (expected_text, done.parts))
        context = llm_messages(history.snapshot())[-1]
        self.assertEqual(set(context), {"role", "content"})
        self.assertIn("[Shown correction card", context["content"])

    async def test_cards_are_prompted_only_for_capable_clients(self):
        llm = ScriptedLlm(["Plain reply."])
        service, _, _, _ = self.make_service(llm)
        await self.run_turn(service)
        self.assertFalse(
            any("{{" in m["content"] or "visual teaching cards" in m["content"] for m in llm.messages)
        )
        service.ui_cards = True
        await self.run_turn(service)
        system = [m["content"] for m in llm.messages if m["role"] == "system"]
        self.assertTrue(any("visual teaching cards" in content for content in system))
        self.assertTrue(all("parts" not in message for message in llm.messages))

    async def test_previous_cards_reach_the_next_request_as_text(self):
        service, _, _, _ = self.make_service(ScriptedLlm([REPLY]))
        await self.run_turn(service)
        follow_up = ScriptedLlm(["Great sentence!"])
        service._deps = voice_providers(
            create_llm=lambda: follow_up, create_streaming_tts=service._deps.create_streaming_tts
        )
        await self.run_turn(service)
        previous = follow_up.messages[-1]
        self.assertEqual(previous["role"], "assistant")
        self.assertIn("-> Yesterday I went to work.", previous["content"])
        self.assertNotIn(OPEN_TAG, previous["content"])

    async def test_plain_reply_keeps_text_only_contract(self):
        persist = AsyncMock()
        service, sink, history, _ = self.make_service(ScriptedLlm(["Hello ", "there."]), persist=persist)
        await self.run_turn(service)
        done = next(event for event in sink.events if isinstance(event, AssistantTextDone))
        self.assertEqual((done.text, done.parts), ("Hello there.", None))
        persist.assert_awaited_once_with("assistant", "Hello there.")
        self.assertNotIn("parts", history.snapshot()[-1])

    async def test_card_without_spoken_text_fails_the_reply(self):
        service, sink, history, _ = self.make_service(ScriptedLlm([block(PRACTICE)]))
        await self.run_turn(service)
        self.assertTrue(any(isinstance(event, TurnFailed) and event.stage == "llm" for event in sink.events))
        self.assertFalse(any(isinstance(event, AssistantTextDone) for event in sink.events))
        self.assertEqual(len(history.snapshot()), 1)

    async def test_interruption_keeps_completed_cards_and_drops_incomplete_ones(self):
        persist = AsyncMock()
        holding = asyncio.Event()

        class Interrupted:
            async def stream_chat(self, messages):
                yield TextDelta(f"Use the past tense. {block(CORRECTION)} Now ")
                yield TextDelta('try this. <json>{"type":"practice","data":{"instr')
                holding.set()
                await asyncio.Event().wait()

        service, sink, history, speech = self.make_service(Interrupted(), persist=persist)
        await service.start()
        await asyncio.wait_for(holding.wait(), 1)
        await asyncio.sleep(0.01)
        await service.cancel("learner_speaking")
        parts = [
            {"type": "text", "data": {"text": "Use the past tense."}},
            CORRECTION,
            {"type": "text", "data": {"text": "Now try this."}},
        ]
        persist.assert_awaited_once_with("assistant", "Use the past tense.\n\nNow try this.", parts=parts)
        self.assertEqual(history.snapshot()[-1]["content"], INTERRUPTED_MARKER)
        self.assertEqual(llm_messages(history.snapshot())[-1]["content"], INTERRUPTED_MARKER)
        self.assertNotIn("instr", "".join(speech.phrases) + speech.text)


class DispatcherCardTests(unittest.IsolatedAsyncioTestCase):
    async def test_wire_events_carry_part_indexes(self):
        writer = Mock()
        writer.send_control = AsyncMock()
        dispatcher = VoiceEventDispatcher("socket", writer)
        await dispatcher.dispatch(AssistantTextDelta("turn", 0, "Hi.", 0))
        await dispatcher.dispatch(AssistantUi("turn", 1, CORRECTION))
        await dispatcher.dispatch(
            AssistantTextDone("turn", "Hi.", [{"type": "text", "data": {"text": "Hi."}}, CORRECTION])
        )
        delta, ui, done = [call.args[0] for call in writer.send_control.await_args_list]
        self.assertEqual((delta["type"], delta["part_index"], delta["seq"]), ("assistant.text.delta", 0, 0))
        self.assertEqual(
            (ui["type"], ui["turn_id"], ui["part_index"], ui["ui"]), ("assistant.ui", "turn", 1, CORRECTION)
        )
        self.assertEqual((done["type"], done["parts"][1]), ("assistant.text.done", CORRECTION))


class SessionCardTests(unittest.IsolatedAsyncioTestCase):
    async def test_capability_negotiation_and_restored_parts(self):
        from app.controllers.voice_session import VoiceSession
        from app.repositories.sessions import SessionRepository
        from app.services.voice.registry import SessionRegistry

        parts = [{"type": "text", "data": {"text": "Use the past tense."}}, CORRECTION]
        persistence = Mock(spec=SessionRepository)
        persistence.start.return_value = [
            {"role": "user", "content": "Yesterday I go."},
            {"role": "assistant", "content": "Use the past tense.", "parts": parts},
        ]
        persistence.duration.return_value = 0
        persistence.performance_state.return_value = (None, 0)
        persistence.title_state.return_value = (True, 0)
        writer = Mock()
        writer.send_control = AsyncMock()

        async def ready_for(capabilities):
            writer.send_control.reset_mock()
            session = VoiceSession(
                session_id=str(uuid4()),
                writer=writer,
                deps=voice_providers(create_llm=Mock),
                close_socket=AsyncMock(),
                registry=SessionRegistry(),
                persistence=persistence,
                vocabulary=None,
                memory=None,
            )
            session._turns.ensure_tts = AsyncMock(return_value=Mock(sample_rate=24000))
            self.addAsyncCleanup(session.on_disconnect)
            await session.handle_event({"type": "session.start", "protocol_version": 1, **capabilities})
            event = next(
                call.args[0]
                for call in writer.send_control.await_args_list
                if call.args[0]["type"] == "session.ready"
            )
            return session, event

        session, ready = await ready_for({"capabilities": {"ui_cards": True}})
        self.assertTrue(session._turns.ui_cards)
        self.assertTrue(ready["capabilities"]["ui_cards"])
        self.assertEqual(
            ready["history"][1], {"role": "assistant", "text": "Use the past tense.", "parts": parts}
        )
        self.assertEqual(ready["history"][0], {"role": "user", "text": "Yesterday I go."})
        session, ready = await ready_for({})
        self.assertFalse(session._turns.ui_cards)
        self.assertFalse(ready["capabilities"]["ui_cards"])


@unittest.skipUnless(os.getenv("RUN_POSTGRES_TESTS") == "1", "Opt-in local PostgreSQL checks")
class PostgresPartsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from app.lib.database import engine
        from app.repositories.sessions import SessionRepository

        self.engine = engine
        self.connection = await engine.connect()
        self.transaction = await self.connection.begin()
        self.factory = async_sessionmaker(
            bind=self.connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        )
        self.persistence = SessionRepository(self.factory)
        self.identity = uuid4()

    async def asyncTearDown(self):
        try:
            await self.transaction.rollback()
        finally:
            await self.connection.close()
            await self.engine.dispose()

    async def test_parts_round_trip_and_invalid_parts_fall_back_to_text(self):
        from app.models import Message

        parts = [{"type": "text", "data": {"text": "Use the past tense."}}, CORRECTION]
        await self.persistence.start(self.identity)
        await self.persistence.append_message(self.identity, "user", "Yesterday I go to work.")
        await self.persistence.append_message(self.identity, "assistant", "Use the past tense.", parts)
        await self.persistence.append_message(self.identity, "assistant", "Old text reply.")
        history = await self.persistence.start(self.identity)
        self.assertEqual(history[1], {"role": "assistant", "content": "Use the past tense.", "parts": parts})
        self.assertEqual(history[2], {"role": "assistant", "content": "Old text reply."})
        self.assertNotIn("parts", history[0])

        async with self.factory.begin() as session:
            await session.execute(
                update(Message)
                .where(Message.session_id == self.identity, Message.sequence_number == 2)
                .values(parts=[{"type": "quiz", "data": {}}])
            )
        history = await self.persistence.start(self.identity)
        self.assertEqual(history[1], {"role": "assistant", "content": "Use the past tense."})
        async with self.factory() as session:
            stored = (
                await session.scalars(
                    select(Message.parts)
                    .where(Message.session_id == self.identity)
                    .order_by(Message.sequence_number)
                )
            ).all()
        self.assertEqual(stored, [None, [{"type": "quiz", "data": {}}], None])


class ResponseTurnTextTests(unittest.TestCase):
    def test_text_ends_cleanly_when_a_card_is_last(self):
        from app.services.voice.state import ResponseTurn

        turn = ResponseTurn(turn_id="t")
        turn.add_text("It means to solve something.\n\n")
        turn.add_card(PRACTICE)
        self.assertEqual(turn.text, "It means to solve something.")
        self.assertEqual(
            turn.snapshot_parts()[0], {"type": "text", "data": {"text": "It means to solve something."}}
        )
