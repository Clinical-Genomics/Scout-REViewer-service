# Change Log
All notable changes to this project will be documented in this file.
This project adheres to [Semantic Versioning](http://semver.org/).

About changelog [here](https://keepachangelog.com/en/1.1.0/)

## [unreleased]
### Added
- Failed requests answer with a message: tool failures with the end of REViewer's or trgt's error output, which is now also logged
- Input files are checked before a tool runs: missing, unreadable or empty files, failed downloads and unset or missing default catalog/reference give a 422 or 500 with all problems listed
### Fixed
- A download that failed, e.g. with HTTP 404, was saved as the input file and passed on to the tool

## [0.3]
### Added
- `/trgt` plot options `plot_type` (allele/waterfall), `show` (motifs/meth) and `squished`, passed on to `trgt plot`
- trgt integration tests on the trgt repository example, run in CI with the pinned trgt binary
### Changed
- Use uv for dependency management, with a locked `uv.lock`; drop conda `environment.yml`
- Docker image built on uv/python 3.14 slim images, running as non-root user, with checksum-pinned trgt (v5.1.0) and REViewer (v0.2.7) release binaries
- Updated GitHub Actions versions; lint and test with uv on pull requests
- REViewer integration tests run in CI with the pinned REViewer binary and a small stub GRCh37 reference; expected SVG regenerated for REViewer v0.2.7
- Settings are read from environment variables, with `.env` values as defaults, so compose `env_file` and `docker run -e` now work
- trgt plots get a `viewBox`, like REViewer plots, so they can be scaled to fit a page
### Fixed
- Documentation for trgt endpoint
- Temporary files left in `tmp_data`: REViewer metrics/phasing outputs, trgt plots, and everything from failed requests. Each request now uses its own scratch directory, removed when the request finishes
- `/trgt` requests without a catalog used the REViewer catalog instead of `TRGT_CATALOG_PATH`
- A locus with path separators could make REViewer/trgt write outside the request scratch dir: the locus is now validated, and trgt writes to a fixed file name
- REViewer/trgt runs blocked the event loop, so the service handled one request at a time and even `/` waited for a running plot: the tools now run in worker threads
- Site settings in a `.env` mounted at `/Scout-REViewer-service/.env`, the image's working directory before this release, were ignored by the new image: they are read again, ahead of the image's `/app/.env` defaults

## [0.2]
### Added
- Added trgt endpoint
- Added version endpoint
- Keep a changelog
- Use pyproject.toml for build
### Changed
- Changed build system: use bioconda

## [0.1]
- Initial release