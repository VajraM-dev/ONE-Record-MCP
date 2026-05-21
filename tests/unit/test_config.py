"""Config validation — YAML node loader + auth discriminator."""

from __future__ import annotations

from pathlib import Path

import yaml

from onerecord_mcp.config import NodesFile


def test_load_minimal_nodes_yaml(tmp_path: Path):
    p = tmp_path / "nodes.yaml"
    p.write_text(
        """
nodes:
  - base_url: http://a.example
    auth:
      type: bearer
      token_env: A_TOKEN
""",
        encoding="utf-8",
    )
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    parsed = NodesFile.model_validate(raw)
    assert len(parsed.nodes) == 1
    assert parsed.nodes[0].auth.type == "bearer"
