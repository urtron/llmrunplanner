import pytest
import yaml

from llmrunplanner.config import KNOWLEDGE_BASE_DIR
from llmrunplanner.validator import load_rules
from llmrunplanner.validator.registry import PENDING_RULES, RULE_CLASSES

from .test_skeleton_rules import SKELETON_CASES
from .test_week_rules import WEEK_CASES

RULES_YAML = KNOWLEDGE_BASE_DIR / "rules.yaml"
ALL_CASES = SKELETON_CASES + WEEK_CASES


def test_cases_cover_exactly_the_registered_rules():
    assert {rule_id for rule_id, *_ in ALL_CASES} == set(RULE_CLASSES)


@pytest.mark.parametrize("rule_id", sorted(RULE_CLASSES))
def test_every_rule_has_a_passing_and_a_violating_case(rule_id):
    expected = [exp for rid, _, _, exp in ALL_CASES if rid == rule_id]
    assert None in expected
    assert any(exp is not None for exp in expected)


def test_graded_rules_have_soft_and_hard_cases():
    for rule_id in ("S3", "S4", "T4"):
        kinds = {exp for rid, _, _, exp in ALL_CASES if rid == rule_id}
        assert {None, "SOFT", "HARD"} == {None if k is None else k.name for k in kinds}


def test_registry_holds_a_rule_for_every_class(rules):
    assert len(RULE_CLASSES) == 14
    assert PENDING_RULES == frozenset()
    assert {r for r in RULE_CLASSES} == set(rules.specs)
    for rule_id in RULE_CLASSES:
        assert rules.rule(rule_id).id == rule_id


@pytest.mark.parametrize("rule_id", sorted(RULE_CLASSES))
def test_yaml_level_and_kind_match_class(rules, rule_id):
    spec = rules.spec(rule_id)
    assert spec.level == RULE_CLASSES[rule_id].level
    assert spec.kind == RULE_CLASSES[rule_id].kind


def test_s7_is_a_week_level_rule(rules):
    assert rules.spec("S7").level == "week"


def test_yaml_entry_without_class_raises(tmp_path):
    text = RULES_YAML.read_text(encoding="utf-8")
    entry = (
        "\n- id: X9\n  level: week\n  kind: hard\n  thresholds: {}\n"
        "  title: Reguła bez klasy\n  description: Opis.\n  rationale: Uzasadnienie.\n  source: Brak.\n"
    )
    path = tmp_path / "rules.yaml"
    path.write_text(text.rstrip("\n") + "\n" + entry, encoding="utf-8")
    with pytest.raises(ValueError, match="X9"):
        load_rules(path)


def test_class_without_yaml_entry_raises(tmp_path):
    raw = yaml.safe_load(RULES_YAML.read_text(encoding="utf-8"))
    path = tmp_path / "rules.yaml"
    path.write_text(yaml.safe_dump([r for r in raw if r["id"] != "T7"], allow_unicode=True), encoding="utf-8")
    with pytest.raises(ValueError, match="T7"):
        load_rules(path)


def test_real_yaml_loads():
    assert set(load_rules(RULES_YAML).specs) == set(RULE_CLASSES)
