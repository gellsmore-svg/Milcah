import pytest

from milcah.consult import bind_disclosures, complete_consultation, prepare_consultation


def test_disclosure_source_mismatch_does_not_reach_provider():
    request = {"request_id": "study", "propositions": [], "candidate": {"id": "x", "text": "The assay drifted."}}
    source = {"ref": ["source", "assay-log", 2], "start": 0, "end": 17, "sha256": "a" * 64}
    checked = {"x": {"source": source, "text": "The assay drifted."}}
    bound = bind_disclosures(request, checked)
    assert "The assay drifted." in prepare_consultation(bound)
    assert bound["candidate"]["source"] == source
    forged = {**request, "candidate": {**request["candidate"], "source": {"ref": ["source", "another", 1]}}}
    with pytest.raises(ValueError, match="verified disclosure"):
        bind_disclosures(forged, checked)
    assert complete_consultation(bound, "x" * 65537)["stop"]["reason"] == "malformed_output"
    assert complete_consultation({**bound, "max_model_calls": 0}, "[]")["stop"]["reason"] == "budget_exhausted"
