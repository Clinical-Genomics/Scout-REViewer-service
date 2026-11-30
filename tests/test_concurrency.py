"""Test that a running REViewer/trgt call does not block the service.

The tool calls are faked with ones that wait on each other, so a test only passes if
the calls run at the same time, rather than one after another on the event loop.
"""

import asyncio
import subprocess
import threading

import httpx2
import pytest

import service.generate_svg
from main import app

TIMEOUT = 5

REQUEST = {
    "reads": "/data/reads.bam",
    "reads_index": "/data/reads.bam.bai",
    "vcf": "/data/variants.vcf",
    "reference": "/data/reference.fasta",
    "catalog": "/data/catalog",
    "locus": "TR1",
}


def output_svg(cmd):
    """The svg file a faked REViewer or trgt command should write."""
    if "--image" in cmd:
        return cmd[cmd.index("--image") + 1]
    locus = cmd[cmd.index("--locus") + 1]
    return f"{cmd[cmd.index('--output-prefix') + 1]}.{locus}.svg"


@pytest.fixture
def fake_tool(monkeypatch):
    """Replace the tool calls with ones that write a dummy svg once `wait()` returns."""
    waits = []

    def run(cmd, **kwargs):
        waits[0]()
        with open(output_svg(cmd), "w") as handle:
            handle.write('<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"></svg>')
        return subprocess.CompletedProcess(cmd, 0, stdout=b"")

    monkeypatch.setattr(service.generate_svg.subprocess, "run", run)
    return waits


async def post_all(requests):
    transport = httpx2.ASGITransport(app=app)
    async with httpx2.AsyncClient(transport=transport, base_url="http://test") as client:
        return await asyncio.gather(*(client.post(path, json=json) for path, json in requests))


@pytest.mark.parametrize("path", ["/reviewer", "/trgt"])
def test_tool_calls_run_concurrently(fake_tool, path):
    # GIVEN tool calls that each wait until two of them are running
    barrier = threading.Barrier(2, timeout=TIMEOUT)
    fake_tool.append(barrier.wait)

    # WHEN sending two requests at the same time
    responses = asyncio.run(post_all([(path, REQUEST), (path, REQUEST)]))

    # THEN both tool calls ran at the same time and both requests succeed
    assert [res.status_code for res in responses] == [200, 200]


def test_root_answers_during_tool_call(fake_tool):
    # GIVEN a trgt call that runs until the root endpoint has answered
    tool_started = threading.Event()
    root_answered = threading.Event()

    def wait():
        tool_started.set()
        if not root_answered.wait(TIMEOUT):
            raise TimeoutError("/ did not answer while the tool was running")

    fake_tool.append(wait)

    async def plot_and_check_root():
        transport = httpx2.ASGITransport(app=app)
        async with httpx2.AsyncClient(transport=transport, base_url="http://test") as client:
            plot = asyncio.create_task(client.post("/trgt", json=REQUEST))
            assert await asyncio.to_thread(tool_started.wait, TIMEOUT)
            root = await client.get("/")
            root_answered.set()
            return root, await plot

    # WHEN asking the root endpoint while the plot is generated
    root, plot = asyncio.run(plot_and_check_root())

    # THEN the root endpoint answers before the plot is done
    assert root.status_code == 200
    assert plot.status_code == 200
