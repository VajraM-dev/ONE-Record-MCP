"""Bundled ontology load + SHACL pre-flight.

`pyshacl.validate` is synchronous and CPU-bound — wrap via asyncer.asyncify.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import orjson
import pyshacl
from asyncer import asyncify
from rdflib import Graph
from rdflib.namespace import SH

ONTOLOGY_DIR = Path(__file__).resolve().parents[3] / "ontology"
CARGO_TTL = ONTOLOGY_DIR / "iata-cargo-3.2.0.ttl"
API_TTL = ONTOLOGY_DIR / "one-record-api-2.2.0.ttl"
SHAPES_TTL = ONTOLOGY_DIR / "iata-shapes.ttl"


class OntologyError(RuntimeError):
    def __init__(self, violations: list[dict]) -> None:
        super().__init__(f"{len(violations)} SHACL violation(s)")
        self.violations = violations


@dataclass
class Ontology:
    shapes: Graph

    @classmethod
    def load(cls) -> Ontology:
        g = Graph()
        for path in (CARGO_TTL, API_TTL, SHAPES_TTL):
            if path.exists():
                g.parse(path, format="turtle")
        return cls(shapes=g)

    async def validate(self, payload: dict) -> None:
        data_graph = Graph()
        # JSON-LD → RDF. rdflib's json-ld parser handles this directly.
        await asyncify(data_graph.parse)(data=orjson.dumps(payload).decode(), format="json-ld")
        conforms, results_graph, _ = await asyncify(pyshacl.validate)(
            data_graph=data_graph,
            shacl_graph=self.shapes,
            inference="rdfs",
            abort_on_first=False,
        )
        if conforms:
            return
        raise OntologyError(_parse_violations(results_graph))


def _parse_violations(results_graph: Graph) -> list[dict]:
    out: list[dict] = []
    for v in results_graph.subjects(predicate=SH["resultPath"]):
        path = next(results_graph.objects(v, SH["resultPath"]), None)
        message = next(results_graph.objects(v, SH["resultMessage"]), None)
        out.append(
            {
                "path": str(path) if path else "",
                "message": str(message) if message else "",
            }
        )
    return out
