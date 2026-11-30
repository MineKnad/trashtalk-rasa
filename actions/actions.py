from typing import Any, Dict, List, Text

from rasa_sdk import Action, Tracker
from rasa_sdk.events import SlotSet
from rasa_sdk.executor import CollectingDispatcher

#add same YAML parser as used in knowledge
import re

from pathlib import Path
from ruamel.yaml import YAML

WASTE_RULES_YAML_PATH = Path(__file__).parent.parent / "knowledge" / "waste_rules.yml"

def normalize_item(item: str) -> str:
    return " ".join(item.casefold().split()).strip(".,!?\"'")

def contains_item_phrase(message: str, item: str) -> bool:
    if not item:
        return False
    
    pattern = rf"(?<![\w-]){re.escape(item)}(?![\w-])"
    return re.search(pattern, message) is not None

class ActionSimpleDisposal(Action):
    def name(self) -> Text:
        return "action_simple_disposal"

    def run(
        self,
        dispatcher: CollectingDispatcher,
        tracker: Tracker,
        domain: Dict[Text, Any],
    ) -> List[Dict[Text, Any]]:
        # Load the waste rules from the YAML file
        yaml = YAML(typ="safe")
        knowledge = yaml.load(WASTE_RULES_YAML_PATH.read_text(encoding="utf-8"))

        item = normalize_item(tracker.get_slot("waste_item") or "")
        message = normalize_item(tracker.latest_message.get("text") or "")
        reset_item = [SlotSet("waste_item", None)]

        if not contains_item_phrase(message, item):
            dispatcher.utter_message(text=knowledge["fallback"]["message"])
            return reset_item

        matches = [
            rule
            for rule in knowledge["rules"]
            if rule["condition"] == "any" 
            and rule["bin"] 
            and item in {normalize_item(alias) for alias in rule["aliases"]}
        ]

        if len(matches) != 1:
            dispatcher.utter_message(text=knowledge["fallback"]["message"])
            return reset_item
        
        rule = matches[0]
        reply = [f"{rule['bin']}."]
        if rule["preparation"]:
            reply.append(f"Preparation: {rule['preparation']}")
        reply.append(rule["reason"])

        dispatcher.utter_message(text=" ".join(reply))
        dispatcher.utter_message(text="Anything else to throw away? Ask away!")
        return reset_item