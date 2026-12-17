from pce import __version__
from pce.core import Candidate, ConceptState


def test_version_exists():
    assert __version__ == "0.1.0"


def test_concept_state_can_hold_multiple_affordances():
    state = ConceptState(
        concept_id="screwdriver",
        affordances=[
            {"action": "rotate_fastener", "confidence": 0.99},
            {"action": "probe_gap", "confidence": 0.2},
        ],
    )
    assert len(state.affordances) == 2


def test_candidate_defaults_to_hypothesis():
    candidate = Candidate(candidate_id="c1", source_concepts=["screwdriver"])
    assert candidate.status == "hypothesis"
