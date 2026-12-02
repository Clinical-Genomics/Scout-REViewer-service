import os
import subprocess

from service.errors import ServiceError, ToolError
from service.utils.get_tmp_data_path import get_request_tmp_path
from service.utils.settings import get_setting

# How much of a failed tool's output to return in the error message
MESSAGE_LINES = 20
MESSAGE_CHARS = 2000


def output_tail(output: str) -> str:
    """Return the last non-empty lines of a tool's output, where its error message is."""
    lines = [line for line in output.splitlines() if line.strip()]
    return "\n".join(lines[-MESSAGE_LINES:])[-MESSAGE_CHARS:]


def run_tool(name: str, path_setting: str, args: list[str]) -> str:
    """Run REViewer or trgt, logging its output. Return its output if it succeeds.

    Raises a ToolError with the end of the tool's error output if it fails, and a
    ServiceError if it can't be started.
    """
    tool_path = get_setting(path_setting)
    if not tool_path:
        raise ServiceError(f"service setting {path_setting} is not set, can't run {name}")
    try:
        result = subprocess.run([tool_path, *args], capture_output=True)
    except OSError as err:
        raise ServiceError(
            f"could not run {name} at {tool_path} (service setting {path_setting}): {err.strerror}"
        ) from err

    stdout = (result.stdout or b"").decode("utf-8", errors="replace")
    stderr = (result.stderr or b"").decode("utf-8", errors="replace")
    print(f"{name}:")
    print(stdout)
    if stderr:
        print(stderr)

    if result.returncode != 0:
        how = (
            f"was killed by signal {-result.returncode}"
            if result.returncode < 0
            else f"failed with exit code {result.returncode}"
        )
        message = output_tail(stderr) or output_tail(stdout)
        raise ToolError(f"{name} {how}" + (f":\n{message}" if message else ""))

    return output_tail(stderr) or output_tail(stdout)


def check_svg_written(name: str, path_to_svg: str, output: str) -> str:
    """Return the svg path, or raise a ToolError if the tool succeeded without writing it."""
    if not os.path.isfile(path_to_svg):
        raise ToolError(f"{name} made no plot" + (f":\n{output}" if output else ""))
    return path_to_svg


def generate_svg(data, file_id, files):
    output_prefix = f"{get_request_tmp_path(file_id)}/reviewer"
    locus = data.get("locus", "")

    args = [
        "--reads",
        files["reads"],
        "--vcf",
        files["vcf"],
        "--catalog",
        files["catalog"],
        "--locus",
        locus,
        "--reference",
        files["reference"],
        "--output-prefix",
        output_prefix,
    ]
    output = run_tool("REViewer", "REV_PATH", args)

    return check_svg_written("REViewer", f"{output_prefix}.{locus}.svg", output)


def generate_trgt_svg(data, file_id, files):
    locus = data.get("locus", "")
    output_file = f"{get_request_tmp_path(file_id)}/trgt.svg"

    args = [
        "plot",
        "--spanning-reads",
        files["reads"],
        "--vcf",
        files["vcf"],
        "--repeats",
        files["catalog"],
        "--repeat-id",
        locus,
        "--genome",
        files["reference"],
        "--image",
        output_file,
        "--plot-type",
        data.get("plot_type", "allele"),
        "--show",
        data.get("show", "motifs"),
    ]
    if data.get("squished"):
        args.append("--squished")
    output = run_tool("trgt", "TRGT_PATH", args)

    return check_svg_written("trgt", output_file, output)
