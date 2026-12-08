# Changelog

## 0.1.0

First release.

- `OboTravelClient`: one method for each of the 14 public search tools of the MCP server, plus `call_tool`, `list_tools`, `initialize` and `ping`. Standard library only.
- Typed results that tolerate unknown and missing fields and keep the raw dict in `.raw`.
- Errors as exceptions (`ToolError`, `RateLimitedError`, `InvalidInputError`, `NotFoundError`, `OfferExpiredError`, `TransportError` and more). Nothing retries or sleeps.
- Optional personal key sent in `X-OBO-Key`, never shown in `repr()` or error text.
- `obo_travel.agent_tools`: tool definitions for language models, reshaping helpers and `dispatch()`.
- Command line: `python -m obo_travel`.
- Examples and a test suite that runs against an in-repo mock server.
