import json
from pathlib import Path
import pytest
from research_evidence_index import build, candidate_groups, doi_key, expression_key, FILES


def test_exact_candidate_identity_is_not_equivalence_or_score_reuse():
    sha="a"*64
    def item(expr,generation,data=sha):
        return {"expression":expr,"generation":generation,"research_data_sha256":data}
    recursive={"research_champion":item("sqrt(x + 1)",1),
               "hall_of_fame":[item("sqrt( x+1 )",2),item("sqrt(1+x)",3),
                               item("sqrt(x+1)",4,"b"*64)]}
    auto={"data_sha256":sha,"trials":[{"candidate_id":"a","trial":1,"config":{"window":30}}]}
    groups=candidate_groups(recursive,auto,sha)
    assert len(groups)==4
    assert [len(g["references"]) for g in groups if g["exact_structural_match"]]==[2]
    assert not any(g["metrics_reuse_authorized"] or g["independent_evidence"] for g in groups)
    assert expression_key("x + 1")!=expression_key("1 + x")


def test_doi_normalization_is_reference_only():
    assert doi_key("https://doi.org/10.1234/ABC")==doi_key("doi:10.1234/abc")
    with pytest.raises(ValueError):
        doi_key("not a doi")


def test_live_index_read_only_and_scope():
    root=Path(".")
    out=root/"loto7_agent_output"
    if not all((out/n).exists() for n in FILES):
        pytest.skip("historical fixture predates shared evidence files")
    before={n:(out/n).read_bytes() for n in FILES}
    result=build(root)
    assert result==build(root)
    assert result["counts"]["proposals"]==len(result["themes"])
    assert result["counts"]["candidate_references"]>=result["counts"]["candidate_identity_groups"]
    assert result["reuse_policy"]["reference_lookup"] is True
    assert not any(v for k,v in result["reuse_policy"].items() if k!="reference_lookup")
    assert before=={n:(out/n).read_bytes() for n in FILES}


def test_workflow_archives_index_without_new_write_authority():
    w=Path(".github/workflows/research_intelligence_core.yml").read_text()
    assert "permissions:\n  contents: read" in w
    assert "python research_evidence_index.py --out-dir research_output/intelligence_core" in w
    assert "research_output/intelligence_core/research_evidence_index.json" in w
    assert "contents: write" not in w
