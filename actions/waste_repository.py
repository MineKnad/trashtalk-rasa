from pathlib import Path
from typing import Any, Mapping, cast

from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from actions.waste_models import (
    Clarification,
    Fallback,
    WasteCondition,
    WasteKnowledge,
    WastePart,
    WasteRule    
)

KNOWLEDGE_BASE_PATH = (
    Path(__file__).resolve().parent.parent
    / "knowledge"
    / "waste_rules.yml"
)


class KnowledgeBaseError(Exception):
    """Raised when the knowledge base cannot be loaded or parsed."""
    pass

def _parse_waste_rule(
    record: dict[str, Any]
    ) -> WasteRule:
    """Convert a YAML record into a typed waste disposal rule."""
    
    return WasteRule(
        item_id=record["item_id"],
        aliases=tuple(record.get("aliases", [])),
        condition=WasteCondition(record["condition"]),
        bin=record.get("bin"),
        preparation=record.get("preparation"),
        reason=record["reason"],
        source_url=record["source_url"],
        verified_on=record["verified_on"],
        review_status=record["review_status"],
        parts=tuple(
            WastePart(name=part["part"], bin=part["bin"])
            for part in record.get("parts", [])
        ),
        supporting_source_url=record.get("supporting_source_url"),
        source_note=record.get("source_note")
    )
    

def _parse_clarification(
    identifier: str,
    record: dict[str, Any]
    ) -> Clarification:
    """Convert a YAML record into a typed clarification question."""
    
    return Clarification(
        identifier=identifier,
        question=record["question"],
        aliases=tuple(record.get("aliases", [])),
        allowed_conditions=tuple(
            WasteCondition(condition) 
            for condition in record.get("allowed_conditions", [])
        ),
        allowed_item_ids=tuple(record.get("allowed_item_ids", [])),
    )


def load_knowledge(
    path: Path = KNOWLEDGE_BASE_PATH
    ) -> WasteKnowledge:
    """Load the waste rules, clarifications and fallback guidance.
    
    Args: 
        path: Path to the YAML knowledge base.
    
    Returns:
        WasteKnowledge: Waste knowledge represented by typed domain models.
    
    Raises:
        KnowledgeBaseError: If the knowledge base cannot be read, parsed or converted.    
    """
    
    yaml = YAML(typ="safe")
    yaml.allow_duplicate_keys = False
    
    try:
        data = yaml.load(path.read_text(encoding="utf-8"))
        
        return WasteKnowledge(
            rules=tuple(
                _parse_waste_rule(record)
                for record in data["rules"]
            ),
            clarifications=tuple(
                _parse_clarification(identifier, record)
                for identifier, record in data.get("clarifications", {}).items()
            ),
            fallback=Fallback(
                message=data["fallback"]["message"],
                source_url=data["fallback"]["source_url"]
            ),
        )
    except (OSError, YAMLError, KeyError, ValueError, TypeError, AttributeError) as error:
        raise KnowledgeBaseError(
            f"Failed to load knowledge base from {path}. \n{error}"
        ) from error
