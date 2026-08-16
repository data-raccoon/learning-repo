import glob
import json
from pathlib import Path


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


paths = ["agent-pack.json", "schemas/agent-pack.schema.json", "schemas/agent-definition.schema.json", "resources/aaqs-criteria.json"] + glob.glob("agents/*.json") + glob.glob("schemas/*schema.json") + glob.glob("tests/fixtures/*.json")
for path in paths:
    read_json(path)
assert len(read_json("resources/aaqs-criteria.json")["criteria"]) == 10
assert len(glob.glob("agents/*.json")) == 9
print("VALIDATION PASSED: JSON, 9 agents, 10 AAQS criteria")
