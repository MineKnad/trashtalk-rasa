"""Custom Rasa actions for waste disposal guidance."""

import logging
import re

from rasa_sdk import Action, Tracker
from rasa_sdk.events import EventType, SlotSet
from rasa_sdk.executor import CollectingDispatcher
from rasa_sdk.types import DomainDict

from actions.waste_lookup import (
    format_lookup_result,
    lookup_disposal,
)
from actions.waste_models import (
    Clarification,
    LookupResult,
    WasteCondition,
    WasteKnowledge,
    WasteRule,
)
from actions.waste_repository import (
    KnowledgeBaseError,
    load_knowledge,
)

logger = logging.getLogger(__name__)


def load_knowledge_safely(
    dispatcher: CollectingDispatcher,
) -> WasteKnowledge | None:
    """Load waste knowledge or dispatch an error message."""
    try:
        return load_knowledge()
    except KnowledgeBaseError:
        logger.exception("Failed to load waste knowledge.")

        dispatcher.utter_message(
            text=(
                "I cannot access reliable disposal information "
                "right now. Please check the official DAR website: "
                "https://www.dar.nl/nijmegen/"
            )
        )
        return None


def get_waste_condition(
    tracker: Tracker,
) -> WasteCondition:
    """Convert the condition slot into a supported domain value."""
    try:
        return WasteCondition(tracker.get_slot("waste_condition"))
    except (ValueError, TypeError):
        return WasteCondition.UNKNOWN


def dispatch_lookup_result(
    dispatcher: CollectingDispatcher,
    result: LookupResult,
    knowledge: WasteKnowledge,
) -> None:
    """Dispatch guidance and invite another request after success."""
    response = format_lookup_result(result, knowledge.fallback)
    dispatcher.utter_message(text=response)

    if isinstance(result, WasteRule):
        dispatcher.utter_message(response="utter_can_do_something_else")


class ActionLookupWaste(Action):
    """Validate a waste item and provide initial disposal guidance."""

    def name(self) -> str:
        """Return the registered Rasa action name."""
        return "action_lookup_waste"

    def run(
        self,
        dispatcher: CollectingDispatcher,
        tracker: Tracker,
        domain: DomainDict,
    ) -> list[EventType]:
        """Resolve the item or prepare a condition clarification.

        Args:
            dispatcher: Dispatcher for sending responses.
            tracker: Current conversation state.
            domain: Configured Rasa domain.

        Returns:
            An empty list, as this action does not modify slots.
        """
        waste_item = tracker.get_slot("waste_item")

        if not isinstance(waste_item, str) or not waste_item.strip():
            dispatcher.utter_message(text="Please tell me what you want to throw away.")
            return []

        knowledge = load_knowledge_safely(dispatcher)

        if knowledge is None:
            return []

        # Preserve the item validation introduced in TT-04.
        waste_item = " ".join(waste_item.casefold().split()).strip(" .,!?\"'")

        message = " ".join(
            (tracker.latest_message.get("text") or "").casefold().split()
        )

        pattern = rf"(?<![\w-]){re.escape(waste_item)}(?![\w-])"

        if not waste_item or not re.search(pattern, message):
            dispatch_lookup_result(dispatcher, None, knowledge)
            return []

        condition = get_waste_condition(tracker)

        result = lookup_disposal(
            waste_item,
            knowledge,
            condition,
        )

        # Keep the validated item for the clarification turn.
        if isinstance(result, Clarification) and result.allowed_conditions:
            return [
                SlotSet("pending_condition_item", waste_item),
                SlotSet("condition_question", result.question),
                SlotSet("waste_condition", None),
            ]

        dispatch_lookup_result(dispatcher, result, knowledge)

        return []


class ActionResolveWasteCondition(Action):
    """Resolve a previously validated item using its condition."""

    def name(self) -> str:
        """Return the registered Rasa action name."""
        return "action_resolve_waste_condition"

    def run(
        self,
        dispatcher: CollectingDispatcher,
        tracker: Tracker,
        domain: DomainDict,
    ) -> list[EventType]:
        """Provide guidance after a condition clarification."""
        knowledge = load_knowledge_safely(dispatcher)

        if knowledge is None:
            return []

        waste_item = tracker.get_slot("pending_condition_item")
        condition = get_waste_condition(tracker)

        if not isinstance(waste_item, str) or not waste_item.strip():
            dispatch_lookup_result(dispatcher, None, knowledge)
            return []

        result = lookup_disposal(
            waste_item,
            knowledge,
            condition,
        )

        # Never guess a disposal rule for unresolved conditions.
        if not isinstance(result, WasteRule):
            result = None

        dispatch_lookup_result(dispatcher, result, knowledge)

        return []
