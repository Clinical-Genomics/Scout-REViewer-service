"""Service settings.

Settings are read from environment variables, so they can be set with e.g.
`docker run -e` or a compose `env_file`. Values in `.env` files are used as
defaults for anything not already set in the environment, in this order:

1. `/Scout-REViewer-service/.env`, where deployments mounted their site settings
   when that was the image's working directory (before 0.3).
2. `.env` in the working directory: in the Docker image, `/app/.env` with the
   defaults from `cg.env.docker`.
"""

import os

from dotenv import load_dotenv

LEGACY_DOTENV = "/Scout-REViewer-service/.env"


def load_settings(dotenv_files: tuple[str, ...] = (LEGACY_DOTENV, ".env")) -> None:
    """Fill in settings missing from the environment from the given .env files, first file first."""
    for dotenv_file in dotenv_files:
        if os.path.isfile(dotenv_file):
            load_dotenv(dotenv_file, override=False)


load_settings()


def get_setting(name: str) -> str | None:
    """Return a setting, e.g. REV_PATH, or None if it is not set."""
    return os.environ.get(name)
