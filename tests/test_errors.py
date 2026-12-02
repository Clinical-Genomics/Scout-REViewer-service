"""Test that failed requests answer with a message saying what went wrong.

Covers tool failures, missing or empty input files, service defaults that are not set up,
and failed downloads.
"""

import functools
import http.server
import os
import socket
import subprocess
import threading

import pytest
from fastapi.testclient import TestClient

import service.generate_svg
from main import app
from service.utils.get_tmp_data_path import get_tmp_data_path

client = TestClient(app)

ENDPOINTS = ["/reviewer", "/trgt"]
SETTINGS = {
    "/reviewer": {"catalog": "REV_CATALOG_PATH", "reference": "REV_REF_PATH", "tool": "REV_PATH"},
    "/trgt": {"catalog": "TRGT_CATALOG_PATH", "reference": "TRGT_REF_PATH", "tool": "TRGT_PATH"},
}


def request_dirs():
    tmp_data = get_tmp_data_path()
    return set(os.listdir(tmp_data)) if os.path.isdir(tmp_data) else set()


@pytest.fixture
def fake_tool(monkeypatch):
    """Replace the tool call with one that gives the result in `results[0]`, without writing a plot."""
    results = []

    def run(cmd, **kwargs):
        return results[0](cmd) if callable(results[0]) else results[0]

    monkeypatch.setattr(service.generate_svg.subprocess, "run", run)
    return results


def failed(returncode, stderr=b"", stdout=b""):
    return subprocess.CompletedProcess([], returncode, stdout=stdout, stderr=stderr)


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_tool_failure_returns_tool_error_output(fake_tool, local_inputs, endpoint):
    # GIVEN a tool that fails with an error message, after some logging
    fake_tool.append(
        failed(1, stderr=b"[INFO] Loading reads\n[ERROR] Invalid contig name 18\n\n", stdout=b"")
    )
    before = request_dirs()

    # WHEN requesting a plot
    res = client.post(endpoint, json={**local_inputs, "locus": "TCF4"})

    # THEN the request fails with the tool's error output as the message
    assert res.status_code == 500
    tool = "REViewer" if endpoint == "/reviewer" else "trgt"
    assert res.json()["detail"] == (
        f"{tool} failed with exit code 1:\n[INFO] Loading reads\n[ERROR] Invalid contig name 18"
    )
    # THEN the scratch dir is still removed
    assert request_dirs() == before


def test_tool_failure_message_is_the_end_of_long_output(fake_tool, local_inputs):
    # GIVEN a tool that writes a lot before failing
    lines = [f"line {number}" for number in range(1000)]
    fake_tool.append(failed(2, stderr="\n".join(lines).encode()))

    # WHEN requesting a plot
    res = client.post("/trgt", json={**local_inputs, "locus": "TR1"})

    # THEN the message has the last lines, where the error is
    detail = res.json()["detail"]
    assert res.status_code == 500
    assert detail.endswith("line 998\nline 999")
    assert "line 979" not in detail


def test_tool_failure_without_error_output_uses_stdout(fake_tool, local_inputs):
    fake_tool.append(failed(1, stdout=b"Locus TCF4 not in catalog\n"))

    res = client.post("/reviewer", json={**local_inputs, "locus": "TCF4"})

    assert res.status_code == 500
    assert res.json()["detail"] == "REViewer failed with exit code 1:\nLocus TCF4 not in catalog"


def test_killed_tool(fake_tool, local_inputs):
    fake_tool.append(failed(-9))

    res = client.post("/trgt", json={**local_inputs, "locus": "TR1"})

    assert res.status_code == 500
    assert res.json()["detail"] == "trgt was killed by signal 9"


def test_tool_without_plot(fake_tool, local_inputs):
    # GIVEN a tool that succeeds without writing a plot
    fake_tool.append(failed(0, stderr=b"[WARN] nothing to plot\n"))

    # WHEN requesting a plot
    res = client.post("/trgt", json={**local_inputs, "locus": "TR1"})

    # THEN the request fails, with what the tool said
    assert res.status_code == 500
    assert res.json()["detail"] == "trgt made no plot:\n[WARN] nothing to plot"


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_tool_that_cannot_run(monkeypatch, local_inputs, tmp_path, endpoint):
    # GIVEN a tool path setting pointing to a missing binary
    setting = SETTINGS[endpoint]["tool"]
    monkeypatch.setenv(setting, str(tmp_path / "missing_tool"))

    # WHEN requesting a plot
    res = client.post(endpoint, json={**local_inputs, "locus": "TCF4"})

    # THEN the request fails, pointing at the setting
    assert res.status_code == 500
    assert str(tmp_path / "missing_tool") in res.json()["detail"]
    assert setting in res.json()["detail"]


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_missing_and_empty_input_files(fake_tool, local_inputs, endpoint):
    # GIVEN a request with a missing reads file and an empty VCF
    os.remove(local_inputs["reads"])
    open(local_inputs["vcf"], "w").close()

    # WHEN requesting a plot
    res = client.post(endpoint, json={**local_inputs, "locus": "TCF4"})

    # THEN the request is rejected without running the tool, listing both problems
    assert res.status_code == 422
    assert res.json()["detail"] == (
        f"reads file not found: {local_inputs['reads']}; VCF file empty: {local_inputs['vcf']}"
    )
    assert fake_tool == []


def test_reference_url_is_rejected(fake_tool, local_inputs):
    res = client.post(
        "/trgt",
        json={**local_inputs, "reference": "https://example.com/ref.fasta", "locus": "TR1"},
    )

    assert res.status_code == 422
    assert "not a URL" in res.json()["detail"]


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_default_catalog_and_reference_not_set(monkeypatch, fake_tool, local_inputs, endpoint):
    # GIVEN a request without catalog and reference, and no service defaults for them
    for key in ["catalog", "reference"]:
        monkeypatch.delenv(SETTINGS[endpoint][key], raising=False)
    request = {
        key: path for key, path in local_inputs.items() if key not in ["catalog", "reference"]
    }

    # WHEN requesting a plot
    res = client.post(endpoint, json={**request, "locus": "TCF4"})

    # THEN the request fails as a service problem, naming the settings
    assert res.status_code == 500
    assert res.json()["detail"] == (
        f"no catalog given, and service setting {SETTINGS[endpoint]['catalog']} is not set; "
        f"no reference given, and service setting {SETTINGS[endpoint]['reference']} is not set"
    )


def test_default_reference_missing(monkeypatch, fake_tool, local_inputs, tmp_path):
    # GIVEN a service default reference that does not exist
    monkeypatch.setenv("TRGT_REF_PATH", str(tmp_path / "missing.fasta"))
    request = {key: path for key, path in local_inputs.items() if key != "reference"}

    # WHEN requesting a plot without a reference
    res = client.post("/trgt", json={**request, "locus": "TR1"})

    # THEN the request fails as a service problem, naming the setting
    assert res.status_code == 500
    assert res.json()["detail"] == (
        f"reference file not found: {tmp_path}/missing.fasta (service setting TRGT_REF_PATH)"
    )


@pytest.fixture
def file_server(tmp_path):
    """Serve tmp_path/served over http, return the base url."""
    served = tmp_path / "served"
    served.mkdir()
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=served)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield served, f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def test_failed_downloads(fake_tool, local_inputs, file_server):
    # GIVEN reads that are not on the server, and an empty VCF
    served, url = file_server
    (served / "calls.vcf").write_text("")
    before = request_dirs()

    # WHEN requesting a plot with these urls, the reads one with an access token
    res = client.post(
        "/trgt",
        json={
            **local_inputs,
            "reads": f"{url}/reads.bam?token=secret",
            "vcf": f"{url}/calls.vcf",
            "locus": "TR1",
        },
    )

    # THEN the request is rejected with both problems, without the token
    assert res.status_code == 422
    assert res.json()["detail"] == (
        f"could not download reads from {url}/reads.bam: HTTP 404 File not found; "
        f"could not download vcf from {url}/calls.vcf: the file is empty"
    )
    assert fake_tool == []
    assert request_dirs() == before


def closed_port_url():
    """A url to a local port that nothing listens on."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    return f"http://127.0.0.1:{port}"


def test_unreachable_download(fake_tool, local_inputs):
    # GIVEN a url to a server that is not running
    url = closed_port_url()

    # WHEN requesting a plot with it
    res = client.post("/trgt", json={**local_inputs, "vcf": f"{url}/x.vcf", "locus": "TR1"})

    # THEN the request is rejected, saying why the download failed
    assert res.status_code == 422
    assert res.json()["detail"].startswith(
        f"could not download vcf from {url}/x.vcf: Cannot connect"
    )


def test_downloaded_inputs_are_used(fake_tool, local_inputs, file_server):
    # GIVEN reads, index and VCF on a file server
    served, url = file_server
    for name in ["reads.bam", "reads.bam.bai", "calls.vcf"]:
        (served / name).write_text("data")
    commands = []

    def run(cmd):
        commands.append(cmd)
        with open(cmd[cmd.index("--image") + 1], "w") as svg:
            svg.write('<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"/>')
        return failed(0)

    fake_tool.append(run)

    # WHEN requesting a plot with their urls
    res = client.post(
        "/trgt",
        json={
            **local_inputs,
            "reads": f"{url}/reads.bam",
            "reads_index": f"{url}/reads.bam.bai",
            "vcf": f"{url}/calls.vcf",
            "locus": "TR1",
        },
    )

    # THEN trgt gets the downloaded files
    assert res.status_code == 200
    cmd = commands[0]
    assert cmd[cmd.index("--spanning-reads") + 1].endswith("/reads.bam")
    assert cmd[cmd.index("--spanning-reads") + 1].startswith(get_tmp_data_path())
