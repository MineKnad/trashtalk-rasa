"""Custom Rasa actions for waste disposal guidance."""

import logging
import re

from rasa_sdk import Action, Tracker
from rasa_sdk.events import EventType
from rasa_sdk.executor import CollectingDispatcher
from rasa_sdk.types import DomainDict
from actions.waste_models import WasteRule

from actions.waste_lookup import (
    format_lookup_result,
    lookup_disposal,
)
from actions.waste_repository import (
    KnowledgeBaseError,
    load_knowledge,
)

logger = logging.getLogger(__name__)


class ActionLookupWaste(Action):
    """Provide knowledge-based waste disposal guidance."""

    def name(self) -> str:
        """Return the registered Rasa action name."""
        return "action_lookup_waste"

    def run(
        self,
        dispatcher: CollectingDispatcher,
        tracker: Tracker,
        domain: DomainDict,
    ) -> list[EventType]:
        """Resolve the requested waste item and dispatch its guidance.

        Args:
            dispatcher: Dispatcher for sending responses.
            tracker: Current conversation state.
            domain: Configured Rasa domain.

        Returns:
            An empty list, as this action does not modify slots.
        """
        waste_item = tracker.get_slot("waste_item")

        if not isinstance(waste_item, str) or not waste_item.strip():
            dispatcher.utter_message(
                text="Please tell me what you want to throw away."
            )
            return []

        try:
            knowledge = load_knowledge()
        except KnowledgeBaseError:
            logger.exception("Failed to load waste knowledge.")

            dispatcher.utter_message(
                text=(
                    "I cannot access reliable disposal information "
                    "right now. Please check the official DAR website: "
                    "https://www.dar.nl/nijmegen/"
                )
            )
            return []

        result = lookup_disposal(waste_item, knowledge)
        # new replacement for tt04 
        item = " ".join(waste_item.casefold().split()).strip(" .,!?\"'")
        message = " ".join(
            (tracker.latest_message.get("text") or "").casefold().split()
        )

        result = None
        if item and re.search(
            rf"(?<![\w-]){re.escape(item)}(?![\w-])", message
        ):
            result = lookup_disposal(item, knowledge)

        response = format_lookup_result(result, knowledge.fallback)
        dispatcher.utter_message(text=response)

        if isinstance(result, WasteRule):
            dispatcher.utter_message(response="utter_can_do_something_else")

        return []
        # old code:
        """
        response = format_lookup_result(result, knowledge.fallback)

        dispatcher.utter_message(text=response)

        return []
        """