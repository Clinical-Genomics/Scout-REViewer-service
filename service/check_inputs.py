"""Fill in the service default catalog and reference, and check all input files before a tool runs.

Missing or unreadable files otherwise only show up as a REViewer or trgt failure, if at all.
"""

import os
import urllib.parse

from service.errors import InputError, ServiceError
from service.utils.settings import get_setting

NAMES = {
    "reads": "reads",
    "reads_index": "reads index",
    "vcf": "VCF",
    "catalog": "catalog",
    "reference": "reference",
}


def file_problem(path: str) -> str | None:
    """Return what is wrong with an input file, or None if it can be read."""
    if not os.path.exists(path):
        return "not found"
    if not os.path.isfile(path):
        return "not a file"
    if not os.access(path, os.R_OK):
        return "not readable"
    if os.path.getsize(path) == 0:
        return "empty"
    return None


def check_inputs(data: dict, files: dict, catalog_setting: str, reference_setting: str) -> dict:
    """Return the tool input files, with the catalog and reference defaults filled in.

    `files` are the request's files after any downloads. All problems are reported in one
    message: an InputError if any of them is with a file in the request, otherwise a
    ServiceError, since the problem is then with the service defaults.
    """
    reference = data.get("reference")
    if reference and urllib.parse.urlparse(reference).scheme:
        raise InputError(f"reference must be a path on the service host, not a URL: {reference}")

    inputs = {key: (files.get(key), None) for key in ["reads", "reads_index", "vcf"]}
    inputs["catalog"] = (
        (files["catalog"], None)
        if files.get("catalog")
        else (get_setting(catalog_setting), catalog_setting)
    )
    inputs["reference"] = (
        (reference, None) if reference else (get_setting(reference_setting), reference_setting)
    )

    problems = []
    request_problem = False
    for key, (path, setting) in inputs.items():
        if not path:
            problem = f"no {NAMES[key]} given"
            if setting:
                problem = f"{problem}, and service setting {setting} is not set"
        elif reason := file_problem(path):
            problem = f"{NAMES[key]} file {reason}: {path}"
            if setting:
                problem = f"{problem} (service setting {setting})"
        else:
            continue
        problems.append(problem)
        request_problem = request_problem or setting is None

    if problems:
        error = InputError if request_problem else ServiceError
        raise error("; ".join(problems))

    return {key: path for key, (path, _) in inputs.items()}
