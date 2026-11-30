from pathlib import Path
from collections import Counter
from ruamel.yaml import YAML

path = (
    Path(__file__).resolve().parent.parent
    / "knowledge"
    / "waste_rules.yml"
)

yaml = YAML(typ="safe")
yaml.allow_duplicate_keys = False

data = yaml.load(path.read_text(encoding="utf-8"))
rules = data["rules"]

required_fields = {
    "item_id",
    "aliases",
    "condition",
    "bin",
    "preparation",
    "reason",
    "source_url",
    "verified_on",
    "review_status",
}

errors = []
rule_keys = []

for index, rule in enumerate(rules, start=1):
    item_id = rule.get("item_id", "UNKNOWN")
    condition = rule.get("condition")

    missing = required_fields - rule.keys()

    if missing:
        errors.append(
            f"Rule {index} ({item_id}): "
            f"missing fields {sorted(missing)}"
        )

    rule_keys.append((item_id, condition))

    if rule.get("bin") is None and not rule.get("parts"):
        errors.append(
            f"{item_id}: no bin or parts defined"
        )

    if "verified on" in rule:
        errors.append(f"{item_id}: invalid field 'verified on'")

    if "supporting_source_id" in rule:
        errors.append(f"{item_id}: use supporting_source_url")

# Check duplicate item/condition combinations
for key, count in Counter(rule_keys).items():
    if count > 1:
        errors.append(f"Duplicate rule: {key} ({count} entries)")

# Check clarification references
known_items = {rule.get("item_id") for rule in rules}

for name, clarification in data.get("clarifications", {}).items():
    for item_id in clarification.get("allowed_item_ids", []):
        if item_id not in known_items:
            errors.append(
                f"{name}: references missing item {item_id}"
            )

if errors:
    print("VALIDATION FAILED\n")
    for error in errors:
        print(f"- {error}")
    raise SystemExit(1)

print("VALIDATION SUCCESSFUL")
print(f"{len(rules)} rules loaded")
print(f"{len(known_items)} unique items")
print("No duplicate rules")
print("All required fields present")
print("All item references resolved")
