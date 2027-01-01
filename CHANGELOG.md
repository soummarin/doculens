# Changelog

## 1.1.0 (1 January 2027)

### Added

- **Access for AI assistants.** `./doculens mcp` starts a read-only MCP server with four tools. It gives the values of approved documents with their quote and page. Documents that nobody approved stay hidden unless you change a setting. [How to connect it](README.md#connect-an-ai-assistant).
- **Split suggestions.** When another document seems to start inside a file, the reviewer is told on which page and why. DocuLens does not divide the file.
- **`./doculens benchmark classify`** compares the rules for the type of a document with a trained model and with both together. The rules stay. [Figures and reasons](docs/BENCHMARK_REPORT.md#why-rules-and-not-a-model).
- **`./doculens benchmark split`** measures the split suggestions on files composed from development documents. [Figures](docs/BENCHMARK_REPORT.md#where-a-file-could-be-divided).

### Changed

- The log leaves out addresses requested through `httpx2`, a library that the MCP SDK installs, as it already did for `httpx`.
- New dependency: the official MCP SDK for Python (MIT). scikit-learn is needed only for the comparison above and is not part of the normal installation.

### To update

Run `./doculens setup` again. The database did not change.

## 1.0.0

First published version.
