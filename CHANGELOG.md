# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.1] - 2026-12-24

### Changed

- Releases now run the tests and check that the tag matches the package
  version before publishing. Tests, build and upload run in separate jobs,
  without any cache, and only the upload job can publish to PyPI.

## [0.1.0] - 2026-12-22

### Added

- `add_file_routes` for FastAPI, Flask and Litestar, `file_routes` for Django.
- File conventions: `index.py`, `[name].py`, `[...name].py`, `prefix-[name].py`,
  `(group)/` folders, method suffixes such as `users.delete.py`, and `_` or `.`
  prefixes for ignored files.
- `load_routes` and `parse_path` to support other frameworks.

[Unreleased]: https://github.com/oumarbarry/unrouting-py/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/oumarbarry/unrouting-py/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/oumarbarry/unrouting-py/releases/tag/v0.1.0
