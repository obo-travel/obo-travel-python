"""A complete agent loop with a stub model, no vendor SDK.

The stub stands in for a language model. It asks for search_destinations,
then find_cheapest_weekends, then writes an answer. Replace stub_model()
with a real model call: send `messages` and `tools`, get back either a tool
call or a final answer. Only catalogue tools are offered here (live=False),
so the loop never runs a live price search.

    python examples/agent_loop.py
"""

import argparse
import json
from typing import Any, Dict, List

from obo_travel import OboTravelClient
from obo_travel.agent_tools import dispatch, to_anthropic_tools, tool_definitions
from obo_travel.client import DEFAULT_BASE_URL

MAX_STEPS = 6


def stub_model(messages: List[Dict[str, Any]], tools: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Pretend model. A real one would decide from `messages` and `tools`.

    A real model call goes here, for example:
        reply = your_model_client.create(messages=messages, tools=tools)
    and you would turn `reply` into {"tool_call": {...}} or {"answer": "..."}.
    """
    tool_results = [m for m in messages if m["role"] == "tool"]
    if not tool_results:
        return {"tool_call": {"name": "search_destinations", "arguments": {"query": "Lisbon", "limit": 3}}}
    last = json.loads(tool_results[-1]["content"])
    if "error" in last:
        return {"answer": "The tool answered an error: {}".format(last["error"].get("message"))}
    if len(tool_results) == 1:
        candidates = last.get("candidates") or []
        if not candidates:
            return {"answer": "I could not find that place."}
        return {
            "tool_call": {
                "name": "find_cheapest_weekends",
                "arguments": {"destination_id": candidates[0]["destination_id"], "weeks": 8},
            }
        }
    weekends = last.get("weekends") or []
    if not weekends:
        return {"answer": "No upcoming weekend prices are tracked for that place."}
    best = weekends[0]
    total = ((best.get("price") or {}).get("total") or {})
    return {
        "answer": "The lowest priced weekend is {} to {} at {} {}. Book it here: {}".format(
            best.get("check_in"),
            best.get("check_out"),
            total.get("amount"),
            total.get("currency"),
            best.get("search_url"),  # passed on exactly as received
        )
    }


def run(client: OboTravelClient, question: str) -> str:
    tools = to_anthropic_tools(tool_definitions(live=False))
    messages: List[Dict[str, Any]] = [{"role": "user", "content": question}]
    for _ in range(MAX_STEPS):
        reply = stub_model(messages, tools)
        if "answer" in reply:
            return reply["answer"]
        call = reply["tool_call"]
        print("tool call: {} {}".format(call["name"], json.dumps(call["arguments"])))
        messages.append({"role": "assistant", "tool_call": call})
        messages.append({"role": "tool", "name": call["name"], "content": dispatch(client, call["name"], call["arguments"])})
    return "Stopped after {} steps.".format(MAX_STEPS)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    args = parser.parse_args()
    client = OboTravelClient(base_url=args.base_url)
    print(run(client, "When is the cheapest weekend in Lisbon?"))


if __name__ == "__main__":
    main()
