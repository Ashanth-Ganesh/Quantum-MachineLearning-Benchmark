import json

import pytest
from PIL import Image

from qbext.config import default_config, load_config
from qbext.generation import cost, endpoint, extract, generate_run
from qbext.plots import write_figures


def test_code_extraction_keeps_candidate_semantics():
    raw = "Explanation\n```python\ndef wrong(): return 0\n```\n```py\ndef expected(): return 1\n```"
    assert extract(raw, "expected") == ("def expected(): return 1", "code_fence_extracted")
    assert extract("def expected(:", "expected")[1] == "entry_missing_or_invalid"


def test_hosted_generation_requires_paid_authorization(monkeypatch):
    config = load_config(default_config("hosted-example"))
    config["generation"]["models"][0]["enabled"] = True
    monkeypatch.delenv("ENABLE_PAID_GENERATION", raising=False)
    with pytest.raises(ValueError, match="explicit --allow-paid"):
        generate_run("test", config, None, False, False)


def test_dry_run_and_local_network_boundaries(capsys):
    config = load_config(default_config("local_multiframework"))
    generate_run("test", config, None, False, True)
    plan = json.loads(capsys.readouterr().out)
    assert plan["planned_calls"] == 135
    assert plan["estimated_hosted_ceiling_usd"] == 0
    assert cost({"provider": "local"}, 2000, 2000) == 0
    with pytest.raises(ValueError, match="literal loopback"):
        endpoint({"provider": "local", "endpoint": "https://example.com/v1/chat/completions"})


def test_png_svg_exports_and_missing_stems(tmp_path):
    missing = write_figures(tmp_path, {}, [], {"state_fidelity": 1, "process_fidelity": 0.0625})
    assert "01_pass_at_k" in missing
    assert "06_ghz_demo" not in missing
    assert (tmp_path / "06_ghz_demo.svg").read_text(encoding="utf-8").count("<svg") == 1
    with Image.open(tmp_path / "06_ghz_demo.png") as image:
        assert image.info["dpi"][0] == pytest.approx(250, abs=0.1)
