from dataclasses import dataclass
from enum import Enum

# some comments on the code:
# setting the dataclasses to frozen=True makes sure that no changes can be made to the loaded knowledge
# using tuples instead of lists keeps rules and clarifications unchangeable
# using enums for conditions ensures that only valid conditions can be used in rules and clarifications


class WasteCondition(str, Enum):
    """Supported conditions of a waste item."""
    
    ANY = "any"
    CLEAN = "clean"
    GREASY = "greasy"
    MIXED = "mixed"
    UNKNOWN = "unknown"
    DIRTY = "dirty"
    

@dataclass(frozen=True)
class WastePart:
    """A separately disposable component of a waste item."""
    
    name: str
    bin: str


@dataclass(frozen=True)
class WasteRule:
    """A disposal rule for a specific item and condition."""
    
    item_id: str
    aliases: tuple[str]
    condition: WasteCondition
    bin: str | None
    preparation: str | None
    reason: str
    source_url: str
    verified_on: str
    review_status: str
    parts: tuple[WastePart, ...] = ()
    supporting_source_url: str | None = None
    source_note: str | None = None
    

@dataclass(frozen=True)
class Clarification:
    """A question used to resolve an ambiguous waste item."""
    
    #item_id: str
    identifier: str
    question: str
    aliases: tuple[str, ...] = ()
    allowed_conditions: tuple[WasteCondition, ...] = ()
    allowed_item_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class Fallback:
    """Guidance provided when no reliable rule can be selected."""
    
    message: str
    source_url: str
    

@dataclass(frozen=True)
class WasteKnowledge:
    """The loaded waste rules, clarifications and fallback guidance."""
    
    rules: tuple[WasteRule, ...]
    clarifications: tuple[Clarification, ...]
    fallback: Fallback
    
LookupResult = WasteRule | Clarification | None