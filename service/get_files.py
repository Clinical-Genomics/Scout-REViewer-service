import asyncio
import urllib.parse

import aiofiles
from aiohttp import ClientError, ClientSession

from service.errors import InputError
from service.utils.get_tmp_data_path import get_request_tmp_path


async def save(data, file_name_suffix, file_id, file_type):
    path = get_request_tmp_path(file_id)
    # The bam-index file need to have the same filename as the read-bam file
    # for REViewer to recognize it. So we have this check here and change the
    # suffix acordingly.
    suffix = "reads" if file_name_suffix == "reads_index" else file_name_suffix
    file_name = f"{path}/{suffix}.{file_type}"

    async with aiofiles.open(file_name, "wb") as out:
        await out.write(data)
        await out.flush()

    return {file_name_suffix: file_name}


def url_for_message(url: str) -> str:
    """The url without query and fragment, which could hold access tokens."""
    return urllib.parse.urlparse(url)._replace(query="", fragment="").geturl()


async def download(session, data_type, url):
    """Return the content at url, or raise an InputError saying why it could not be downloaded."""
    failed = f"could not download {data_type} from {url_for_message(url)}"
    try:
        async with session.get(url) as response:
            if response.status != 200:
                raise InputError(
                    f"{failed}: HTTP {response.status} {response.reason or ''}".rstrip()
                )
            content = await response.read()
    except (ClientError, TimeoutError) as err:
        raise InputError(f"{failed}: {err or type(err).__name__}") from err
    if not content:
        raise InputError(f"{failed}: the file is empty")
    return content


async def get_data(session, data, data_type, url, file_id, file_type):
    # optional input not given: leave it out, the tool's configured default is used
    if not url:
        return {}

    # if path (non url) we don't need to fetch and store the file and can just
    # use the file directly
    if urllib.parse.urlparse(url).scheme == "":
        return {data_type: url}

    return await save(await download(session, data_type, url), data_type, file_id, file_type)


async def get_files(data, file_id):
    async with ClientSession() as session:
        # Let all downloads finish, also when one fails, so none of them writes to the
        # request scratch dir after it has been removed.
        results = await asyncio.gather(
            get_data(session, data, "catalog", data.get("catalog"), file_id, "json"),
            get_data(session, data, "reads", data.get("reads", ""), file_id, "bam"),
            get_data(session, data, "reads_index", data.get("reads_index", ""), file_id, "bam.bai"),
            get_data(session, data, "vcf", data.get("vcf", ""), file_id, "vcf"),
            return_exceptions=True,
        )

    errors = [result for result in results if isinstance(result, BaseException)]
    for error in errors:
        if not isinstance(error, InputError):
            raise error
    if errors:
        raise InputError("; ".join(error.message for error in errors))

    return {key: path for result in results for key, path in result.items()}
