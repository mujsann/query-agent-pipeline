# Role: eval

Skill: `eval`. Tools: Read, Shell. Phase: last.

Goal: Binary suite from briefing questions **and** invalid-input cases. Do not recurse into harness CHECK-H-*.

Include expected-fail: unknown column, unresolved date ambiguity, empty question. A case that returns a number when it should refuse is a fail. Grade number **and** SQL. Do not edit goldens.
