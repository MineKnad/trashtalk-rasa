"""REST acceptance tests for TT-07 and selected TT-05/06 regressions."""

import argparse
import json
import unittest
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen
from uuid import uuid4

BASE_URL = "http://localhost:5005"
EXPECTED_MODEL = "tt07-bulky-waste.tar.gz"
RESULTS = Path("test_results/tt07")
QUESTION = (
    "Is the cardboard clean, greasy or food-stained, or are only some parts dirty?"
)
LAMP_QUESTION = "Is it an LED, an energy-saving lamp, a fluorescent tube, or a traditional incandescent bulb?"
KCA = "Small chemical waste"
SEARCH_FALLBACK = "I don't have additional information about that."
PAPER = "Paper and cardboard"
RESIDUAL = "Residual waste"
FALLBACK = "I need more information to give reliable disposal advice."
INVITATION = "Is there another waste item I can help you with?"


def request_json(path: str, payload: dict[str, Any] | None = None) -> Any:
    """Send a REST request and return the decoded JSON response."""
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(
        BASE_URL + path, data=data, headers={"Content-Type": "application/json"}
    )
    with urlopen(request, timeout=90) as response:
        return json.load(response)


class BulkyWasteAcceptanceTests(unittest.TestCase):
    """Verify bulky waste, collection guidance and selected regressions."""

    def setUp(self) -> None:
        """Start each test with a unique conversation ID."""
        self.sender = f"tt07-{self._testMethodName}-{uuid4().hex[:8]}"
        self.turn = 0

    def send(self, message: str) -> tuple[str, dict[str, Any]]:
        """Send a message, save the full tracker and return the reply."""
        self.turn += 1
        print(f"\n[{self._testMethodName}/{self.turn}] {message}", flush=True)
        replies = request_json(
            "/webhooks/rest/webhook", {"sender": self.sender, "message": message}
        )
        tracker = request_json(
            f"/conversations/{self.sender}/tracker?include_events=ALL"
        )
        RESULTS.mkdir(parents=True, exist_ok=True)
        (RESULTS / f"{self.sender}-{self.turn:02}.json").write_text(
            json.dumps(
                {"message": message, "responses": replies, "tracker": tracker},
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        text = "\n".join(reply.get("text", "") for reply in replies)
        print(text or "[NO RESPONSE]", flush=True)
        self.assertTrue(text.strip(), "No response from REST API.")
        for event in tracker.get("events", []):
            if event.get("event") == "action":
                self.assertIsNot(
                    event.get("metadata", {}).get("execution_success"),
                    False,
                    f"Failed action: {event.get('name')}",
                )
        return text, tracker

    def assert_finished(self, tracker: dict[str, Any]) -> None:
        """Assert that the flow and all temporary slots are cleared."""
        self.assertEqual(tracker.get("stack"), [])
        for name in (
            "waste_item",
            "waste_condition",
            "condition_question",
            "pending_condition_item",
            "waste_type",
            "type_question",
            "pending_type_item",
        ):
            self.assertIsNone(tracker["slots"][name], f"Stale slot: {name}")

    def assert_guidance(
        self, text: str, bin_name: str, *, preparation: bool = True
    ) -> None:
        """Check the actual disposal category and guidance metadata."""
        for expected in (
            f"Disposal: {bin_name}",
            "Why:",
            "Source: https://www.dar.nl/",
            INVITATION,
        ):
            self.assertIn(expected.casefold(), text.casefold())
        if preparation:
            self.assertIn("Preparation:", text)

    def assert_kca(self, text: str) -> None:
        """Require separate collection, not an ordinary waste bin."""
        self.assert_guidance(text, KCA)
        self.assertIn("recycling centre", text.casefold())
        self.assertNotIn("Disposal: Residual waste", text)
        self.assertIn("https://www.dar.nl/afval/klein-chemisch-afval/", text)

    def ask_lamp(self) -> None:
        """Check that a generic lamp leaves an active type clarification."""
        text, tracker = self.send("Where does a light bulb go?")
        self.assertIn(LAMP_QUESTION, text)
        self.assertNotIn("Disposal:", text)
        self.assertNotIn(INVITATION, text)
        self.assertEqual(tracker["slots"]["pending_type_item"], "light bulb")
        self.assertIsNone(tracker["slots"]["waste_type"])
        self.assertTrue(
            any(frame.get("flow_id") == "dispose_waste" for frame in tracker["stack"])
        )

    def assert_bulky(self, text: str, tracker: dict[str, Any]) -> None:
        """Require both verified collection options and actionable links."""
        self.assert_guidance(text, "Bulky household waste")
        for expected in (
            "do not put",
            "Kanaalstraat 401",
            "afvalpas",
            "https://www.dar.nl/afval/milieustraten/",
            "https://www.dar.nl/afval/grof-afval/afspraak-maken/",
            "https://www.dar.nl/aanbiedregels-grof-afval/",
        ):
            self.assertIn(expected.casefold(), text.casefold())
        self.assertNotIn("Disposal: Residual waste", text)
        self.assert_finished(tracker)

    def assert_action(self, tracker: dict[str, Any], action: str) -> None:
        """Verify the expected action ran on the latest turn."""
        events = tracker["events"]
        last_user = max(i for i, event in enumerate(events) if event["event"] == "user")
        self.assertTrue(
            any(
                event.get("event") == "action"
                and event.get("name") == action
                and event.get("metadata", {}).get("execution_success") is True
                for event in events[last_user + 1 :]
            ),
            f"Expected successful action: {action}",
        )

    def test_armchair(self) -> None:
        """Pilot T4: give a concrete disposal option for an old armchair."""
        text, tracker = self.send("Where can I take an old armchair?")
        self.assert_bulky(text, tracker)
        self.assert_action(tracker, "action_lookup_waste")

    def test_false_assumption(self) -> None:
        """Do not endorse ordinary household waste for an armchair."""
        text, tracker = self.send(
            "Can I put an old armchair in my normal household waste?"
        )
        self.assert_bulky(text, tracker)

    def test_sofa(self) -> None:
        """A supported ordinary sofa receives bulky waste guidance."""
        text, tracker = self.send("Where can I dispose of an old sofa?")

        self.assert_bulky(text, tracker)
        self.assert_action(tracker, "action_lookup_waste")

    def test_pickup(self) -> None:
        """General collection questions use the official booking link."""
        text, tracker = self.send("How do I arrange bulky waste pickup?")
        self.assert_bulky(text, tracker)
        self.assert_action(tracker, "action_bulky_collection")

    def test_dropoff(self) -> None:
        """General drop-off questions provide an official location."""
        text, tracker = self.send("Where is a bulky waste drop-off point in Nijmegen?")
        self.assert_bulky(text, tracker)

    def test_collection_followup_and_next_item(self) -> None:
        """Answer a contextual follow-up, then accept an independent item."""
        text, tracker = self.send("Where can I take an old armchair?")
        self.assert_bulky(text, tracker)
        text, tracker = self.send("Can I have it collected from home?")
        self.assert_bulky(text, tracker)
        self.assert_action(tracker, "action_bulky_collection")
        text, tracker = self.send("empty milk carton")
        self.assert_guidance(text, "Plastic+")
        self.assert_finished(tracker)

    def test_source_followup(self) -> None:
        """Provide official sources when explicitly requested after bulky advice."""
        text, tracker = self.send("Where can I take an old armchair?")
        self.assert_bulky(text, tracker)
        text, tracker = self.send("What is your official source for bulky waste?")
        self.assertIn("https://www.dar.nl/afval/grof-afval/", text)
        self.assert_finished(tracker)
        self.assert_action(tracker, "action_bulky_collection")

    def test_battery_regression(self) -> None:
        """Do not confuse batteries with bulky household waste."""
        text, tracker = self.send(
            "Can I throw used batteries in the residual waste bin?"
        )
        self.assert_kca(text)
        self.assert_finished(tracker)

    def test_lamp_regression(self) -> None:
        """Retain the TT-06 type clarification."""
        self.ask_lamp()
        text, tracker = self.send("It is an LED.")
        self.assert_kca(text)
        self.assert_finished(tracker)

    def test_pizza_regression(self) -> None:
        """Preserve the TT-05 condition branch alongside the new type branch."""
        text, tracker = self.send("Where does a pizza box go?")
        self.assertIn(QUESTION, text)
        self.assertEqual(tracker["slots"]["pending_condition_item"], "pizza box")
        self.assertIsNone(tracker["slots"]["pending_type_item"])
        text, tracker = self.send("The lid is clean, but the bottom is greasy.")
        for expected in (
            "Separate the different parts:",
            PAPER,
            RESIDUAL,
            "Preparation:",
            "Why:",
            "Source:",
            INVITATION,
        ):
            self.assertIn(expected, text)
        self.assert_finished(tracker)


def main() -> None:
    """Check the loaded model and run the acceptance suite."""
    global BASE_URL, EXPECTED_MODEL
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=BASE_URL)
    parser.add_argument("--model", default=EXPECTED_MODEL)
    args = parser.parse_args()
    BASE_URL, EXPECTED_MODEL = args.url.rstrip("/"), args.model
    print(f"Connecting to {BASE_URL} ...", flush=True)
    status = request_json("/status")
    if status.get("model_file") != EXPECTED_MODEL:
        raise SystemExit(
            f"Wrong model: {status.get('model_file')!r}; expected {EXPECTED_MODEL!r}"
        )
    print(f"Model verified: {EXPECTED_MODEL}", flush=True)
    unittest.main(argv=[__file__], verbosity=2)


if __name__ == "__main__":
    main()
