import os

import pytest


@pytest.fixture(autouse=True)
def tool_paths(monkeypatch):
    """Tool path settings for tests that fake the tool calls, unless already set."""
    for setting, tool in [("REV_PATH", "REViewer"), ("TRGT_PATH", "trgt")]:
        if not os.environ.get(setting):
            monkeypatch.setenv(setting, tool)


@pytest.fixture
def local_inputs(tmp_path):
    """A request with dummy local input files, that pass the input checks."""
    paths = {
        "reads": "reads.bam",
        "reads_index": "reads.bam.bai",
        "vcf": "calls.vcf",
        "catalog": "catalog",
        "reference": "reference.fasta",
    }
    for name in paths.values():
        (tmp_path / name).write_text("data")
    return {key: str(tmp_path / name) for key, name in paths.items()}
