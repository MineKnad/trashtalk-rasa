
from actions.waste_models import (
    Clarification,
    Fallback,
    LookupResult,
    WasteCondition,
    WasteKnowledge,
    WasteRule,
)



def normalize_item_name(item_name: str) -> str:
    """Normalize item names without removing relevant properties."""
    normalized = " ".join(
        item_name.casefold().replace("_", " ").split()
    ).strip(" .,!?\"'")

    for article in ("a ", "an ", "the "):
        if normalized.startswith(article):
            normalized = normalized[len(article):]
            break

    return normalized



def find_matching_rules(
    item_name: str,
    knowledge: WasteKnowledge,
) -> tuple[WasteRule, ...]:
    """Find all waste rules matching an item ID or known alias."""
    
    normalized_item_name = normalize_item_name(item_name)
    matching_rules = tuple(
        rule for rule in knowledge.rules
        if normalized_item_name in {
            normalize_item_name(name)
            for name in (rule.item_id, *rule.aliases)
        }
    )
    return matching_rules


def select_rule(
    rules: tuple[WasteRule, ...],
    condition: WasteCondition = WasteCondition.UNKNOWN,
) -> WasteRule | None:
    """Select a disposal rule without guessing the item or condition."""
    
    item_ids = {rule.item_id for rule in rules}
    
    if len(item_ids) != 1:
        # Multiple item IDs found, cannot select a single rule
        return None

    if len(rules) == 1 and rules[0].condition is WasteCondition.ANY:
        # Only one rule with condition ANY, return it
        return rules[0]
    
    if condition is WasteCondition.UNKNOWN:
        # No condition specified, cannot select a single rule
        return None
    
    matching_rules = tuple(
        rule for rule in rules
        if rule.condition is condition
    )
    
    return matching_rules[0] if len(matching_rules) == 1 else None


def lookup_disposal(
    item_name: str, 
    knowledge: WasteKnowledge,
    condition: WasteCondition = WasteCondition.UNKNOWN,    
) -> LookupResult:

    """Resolve an item into a disposal rule or a clarification question.
    
    Args:
        item_name: Name or alias of the requested waste item.
        knowledge: Available waste disposal knowledge.
        condition: The condition of the waste item, if known.
        
    Returns:
        A disposal rule, a clarification question, or None if no reliable result can be determined.
    """
    matching_rules = find_matching_rules(item_name, knowledge)
    
    selected_rule = select_rule(matching_rules, condition)
    
    if selected_rule is not None:
        return selected_rule
    
    item_ids = {rule.item_id for rule in matching_rules}
    
    if len(item_ids) > 1:
        # Multiple item IDs found, instructions unclear, cannot select a single rule or clarification
        return None
    
    search_name = next(iter(item_ids), item_name)
    normalized_name = normalize_item_name(search_name)
    clarifications = tuple(
        clarification for clarification in knowledge.clarifications
        if normalized_name in {
            normalize_item_name(name)
            for name in (clarification.identifier, *clarification.aliases)
        }
    )
    
    return clarifications[0] if len(clarifications) == 1 else None


def format_lookup_result(
    result: LookupResult,
    fallback: Fallback,
    ) -> str:
    """Format a disposal rule, clarification or fallback response."""
    if result is None:
        return f"{fallback.message}\n\nSource: {fallback.source_url}"
    
    if isinstance(result, Clarification):
        return result.question
    
    sections: list[str] = []
    
    if result.parts:
        sections.append("Separate the different parts:")
        sections.extend(
            f" - {part.name}: {part.bin}" 
            for part in result.parts
        )
    else: 
        sections.append(f"Disposal: {result.bin}")
    
    if result.preparation:
        sections.append(f"Preparation: {result.preparation}")
    
    sections.append(f"Why: {result.reason}")
    sections.append(f"Source: {result.source_url}")
    
    return "\n\n".join(sections)
    
    