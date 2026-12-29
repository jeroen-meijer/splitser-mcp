"""Real MCP HTTP requests with a fake upstream client; no live account changes."""

import json
import unittest
from unittest.mock import AsyncMock, patch

from starlette.testclient import TestClient

from splitser_mcp.main import mcp
from splitser_mcp.remote import build_app

TOKEN = "fixture-token-not-for-production-123456789"
HOST = "splitser.example.test"
HEADERS = {
    "Authorization": f"Bearer {TOKEN}",
    "Host": HOST,
    "CF-Connecting-IP": "192.0.2.12",
    "Accept": "application/json, text/event-stream",
}


class RemoteTest(unittest.TestCase):
    def setUp(self):
        self.app = build_app(mcp, token=TOKEN, host=HOST, prefixes=["192.0.2.0/24"])
        self.client = TestClient(self.app, base_url=f"https://{HOST}")
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def call(self, method, params=None, headers=None):
        return self.client.post(
            "/mcp",
            headers=HEADERS if headers is None else headers,
            json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
        )

    def test_auth(self):
        self.assertEqual(self.call("tools/list", headers={}).status_code, 401)
        self.assertEqual(
            self.call(
                "tools/list", headers={**HEADERS, "Authorization": "Bearer wrong"}
            ).status_code,
            401,
        )
        self.assertEqual(
            self.call(
                "tools/list", headers={**HEADERS, "CF-Connecting-IP": "198.51.100.1"}
            ).status_code,
            403,
        )
        self.assertEqual(self.client.get("/health", headers=HEADERS).status_code, 404)
        self.assertEqual(
            self.call("tools/list", headers={**HEADERS, "Host": "unexpected.test"}).status_code,
            421,
        )

    def test_initialize_and_tools(self):
        init = self.call(
            "initialize",
            {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "smoke-test", "version": "1"},
            },
        )
        self.assertEqual(init.status_code, 200, init.text)
        self.assertIn("serverInfo", init.json()["result"])
        results = self.call("tools/list").json()["result"]["tools"]
        by_name = {tool["name"]: tool for tool in results}
        self.assertEqual(len(by_name), 22)
        expected_writes = {
            "splitser_create_list",
            "splitser_update_list",
            "splitser_add_member",
            "splitser_delete_member",
            "splitser_create_list_invitation",
            "splitser_create_expense",
            "splitser_update_expense",
            "splitser_delete_expense",
            "splitser_create_settle",
        }
        self.assertEqual(
            {name for name, tool in by_name.items() if not tool["annotations"]["readOnlyHint"]},
            expected_writes,
        )
        for name in expected_writes:
            self.assertTrue(by_name[name]["annotations"]["destructiveHint"])

    def test_read_tools(self):
        fake = AsyncMock()
        fake.list_lists.return_value = {"lists": [{"name": "Fixture", "id": "test-id"}]}
        with patch("splitser_mcp.main.SplitserClient") as factory:
            factory.return_value.__aenter__.return_value = fake
            response = self.call("tools/call", {"name": "splitser_list_lists", "arguments": {}})
            result = response.json()["result"]
            self.assertFalse(result.get("isError"), result)
            self.assertEqual(
                json.loads(result["content"][0]["text"])["lists"][0]["name"], "Fixture"
            )
            fake.list_lists.assert_awaited_once()

    def test_write_tool_uses_selected_payer_and_shares(self):
        fake = AsyncMock()
        fake.create_expense.return_value = {"id": "fixture-expense"}
        args = {
            "list_id": "fixture-list",
            "name": "Fixture groceries",
            "payed_by_member_id": "fixture-payer",
            "payed_on": "2026-12-29",
            "amount_euros": "12.34",
            "split_member_ids": ["fixture-payer", "fixture-friend"],
        }
        with patch("splitser_mcp.main.SplitserClient") as factory:
            factory.return_value.__aenter__.return_value = fake
            result = self.call(
                "tools/call", {"name": "splitser_create_expense", "arguments": args}
            ).json()["result"]
            self.assertFalse(result.get("isError"), result)
            self.assertEqual(fake.create_expense.await_args.args, ("fixture-list",))
            self.assertEqual(fake.create_expense.await_args.kwargs["amount_euros"], "12.34")
            self.assertEqual(
                fake.create_expense.await_args.kwargs["payed_by_member_id"], "fixture-payer"
            )
            self.assertEqual(
                fake.create_expense.await_args.kwargs["split_member_ids"], args["split_member_ids"]
            )


if __name__ == "__main__":
    unittest.main()
