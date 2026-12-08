import json
import unittest

from support import MockTestCase

from obo_travel import agent_tools
from obo_travel.agent_tools import (
    CATALOGUE_TOOLS,
    LIVE_TOOLS,
    dispatch,
    to_anthropic_tools,
    to_openai_tools,
    tool_definitions,
)


class DefinitionTests(unittest.TestCase):
    def test_constants(self):
        self.assertEqual(len(LIVE_TOOLS), 8)
        self.assertEqual(len(CATALOGUE_TOOLS), 6)
        self.assertFalse(LIVE_TOOLS & CATALOGUE_TOOLS)

    def test_static_default_is_catalogue_only(self):
        defs = tool_definitions()
        self.assertEqual({d["name"] for d in defs}, set(CATALOGUE_TOOLS))

    def test_static_live(self):
        defs = tool_definitions(live=True)
        self.assertEqual(len(defs), 14)
        self.assertEqual({d["name"] for d in defs}, LIVE_TOOLS | CATALOGUE_TOOLS)
        for d in defs:
            self.assertEqual(set(d), {"name", "description", "input_schema"})
            self.assertEqual(d["input_schema"]["type"], "object")
            self.assertTrue(d["description"])
            for req in d["input_schema"].get("required", []):
                self.assertIn(req, d["input_schema"]["properties"])

    def test_required_arguments(self):
        defs = {d["name"]: d for d in tool_definitions(live=True)}
        self.assertEqual(defs["search_hotels"]["input_schema"]["required"], ["check_in", "check_out"])
        self.assertEqual(defs["compare_hotels"]["input_schema"]["required"], ["hotel_ids", "check_in", "check_out"])
        self.assertEqual(defs["get_hotel_offers"]["input_schema"]["required"], ["check_in", "check_out"])
        self.assertEqual(defs["get_offer_policies"]["input_schema"]["required"], ["offer_id"])
        self.assertNotIn("required", defs["get_booking_link"]["input_schema"])
        self.assertNotIn("required", defs["get_hotel_details"]["input_schema"])

    def test_static_copy_matches_wire_fixture(self):
        from support import load_fixture

        wire = load_fixture("tools_list")["tools"]
        self.assertEqual(
            [{"name": t["name"], "description": t["description"], "input_schema": t["inputSchema"]} for t in wire],
            tool_definitions(live=True),
        )

    def test_schemas_are_strict(self):
        for d in tool_definitions(live=True):
            self.assertIs(d["input_schema"].get("additionalProperties"), False, d["name"])

    def test_typed_methods_cover_every_schema_argument(self):
        import inspect

        from obo_travel import OboTravelClient

        for d in tool_definitions(live=True):
            params = set(inspect.signature(getattr(OboTravelClient, d["name"])).parameters) - {"self"}
            missing = set(d["input_schema"]["properties"]) - params
            self.assertEqual(missing, set(), d["name"])

    def test_copies_are_independent(self):
        tool_definitions()[0]["name"] = "changed"
        self.assertNotEqual(tool_definitions()[0]["name"], "changed")

    def test_no_booking_tool(self):
        names = [d["name"] for d in tool_definitions(live=True)]
        self.assertEqual([n for n in names if "book" in n], ["get_booking_link"])

    def test_openai_shape(self):
        out = to_openai_tools(tool_definitions())
        self.assertEqual(out[0]["type"], "function")
        self.assertEqual(set(out[0]["function"]), {"name", "description", "parameters"})

    def test_anthropic_shape(self):
        out = to_anthropic_tools(tool_definitions())
        self.assertEqual(set(out[0]), {"name", "description", "input_schema"})


class ServerDefinitionTests(MockTestCase):
    def test_from_client(self):
        defs = tool_definitions(client=self.client)
        self.assertEqual(self.last_call()["method"], "tools/list")
        self.assertEqual({d["name"] for d in defs}, set(CATALOGUE_TOOLS))
        self.assertIn("properties", defs[0]["input_schema"])
        self.assertEqual(len(tool_definitions(client=self.client, live=True)), 14)


class DispatchTests(MockTestCase):
    def test_success(self):
        out = json.loads(dispatch(self.client, "search_destinations", {"query": "Lisbon"}))
        self.assertEqual(out["candidates"][0]["destination_id"], "d_example_lisbon")

    def test_string_arguments(self):
        out = json.loads(dispatch(self.client, "find_cheapest_weekends", '{"destination": "Lisbon"}'))
        self.assertEqual(len(out["weekends"]), 2)
        self.assertEqual(self.last_call()["params"]["arguments"], {"destination": "Lisbon"})

    def test_links_unchanged(self):
        from support import load_fixture

        out = json.loads(dispatch(self.client, "get_booking_link", {"hotel_id": "h_example_001"}))
        self.assertEqual(out["url"], load_fixture("get_booking_link")["url"])

    def test_booking_link_gets_default_source_context(self):
        dispatch(self.client, "get_booking_link", {"hotel_id": "h_example_001"})
        self.assertEqual(self.last_call()["params"]["arguments"]["source_context"], "github-python")

    def test_booking_link_explicit_null_sends_none(self):
        dispatch(self.client, "get_booking_link", '{"hotel_id": "h_example_001", "source_context": null}')
        self.assertNotIn("source_context", self.last_call()["params"]["arguments"])

    def test_booking_link_model_value_kept(self):
        dispatch(self.client, "get_booking_link", {"hotel_id": "h_example_001", "source_context": "agent.v1"})
        self.assertEqual(self.last_call()["params"]["arguments"]["source_context"], "agent.v1")

    def test_booking_link_client_without_default(self):
        from obo_travel import OboTravelClient

        client = OboTravelClient(base_url=self.server.url, source_context=None)
        dispatch(client, "get_booking_link", {"hotel_id": "h_example_001"})
        self.assertNotIn("source_context", self.last_call()["params"]["arguments"])

    def test_other_tools_get_no_source_context(self):
        dispatch(self.client, "search_destinations", {"query": "Lisbon"})
        self.assertNotIn("source_context", self.last_call()["params"]["arguments"])

    def test_tool_error_becomes_json(self):
        self.server.mode = "tool_error"
        self.server.error_code = "HOTEL_NOT_FOUND"
        out = json.loads(dispatch(self.client, "get_hotel_details", {"hotel_id": "h_missing"}))
        self.assertEqual(out["error"]["code"], "HOTEL_NOT_FOUND")
        self.assertFalse(out["error"]["retryable"])
        self.assertIsNone(out["error"]["retry_after_seconds"])

    def test_rate_limit_becomes_json(self):
        self.server.mode = "rate_limited"
        out = json.loads(dispatch(self.client, "search_destinations", {"query": "Lisbon"}))
        self.assertEqual(
            out["error"], {"code": "RATE_LIMITED", "message": out["error"]["message"], "retryable": True, "retry_after_seconds": 30}
        )
        self.assertEqual(len(self.server.requests), 1)

    def test_transport_error_becomes_json(self):
        self.server.mode = "http503"
        out = json.loads(dispatch(self.client, "search_destinations", {"query": "Lisbon"}))
        self.assertEqual(out["error"]["code"], "UNAVAILABLE")
        self.assertEqual(out["error"]["retry_after_seconds"], 120)

    def test_unknown_tool(self):
        out = json.loads(dispatch(self.client, "book_hotel", {}))
        self.assertEqual(out["error"]["code"], "UNKNOWN_TOOL")
        self.assertEqual(self.server.requests, [])

    def test_bad_arguments(self):
        out = json.loads(dispatch(self.client, "search_destinations", "{not json"))
        self.assertEqual(out["error"]["code"], "INVALID_INPUT")
        out = json.loads(dispatch(self.client, "search_destinations", "[1]"))
        self.assertEqual(out["error"]["code"], "INVALID_INPUT")
        self.assertEqual(self.server.requests, [])

    def test_module_exports(self):
        for name in agent_tools.__all__:
            self.assertTrue(hasattr(agent_tools, name))


if __name__ == "__main__":
    unittest.main()
