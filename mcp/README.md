# splitser-mcp

MCP server on top of [`splitser-api`](../api/README.md). Uses `MCPServer` from the official Python MCP SDK (v2).

> [!NOTE]
> Not affiliated with Splitser BV or WieBetaaltWat. See [Disclaimer](../README.md#disclaimer).

> [!WARNING]
> This project was partially written by AI. Use at your own risk.

## Run

```bash
cd mcp
uv sync
export SPLITSER_EMAIL='you@example.com'
export SPLITSER_PASSWORD='your-password'
./run_mcp.sh
```

Stdio. Set credentials in env (or in your MCP client config).

## Cursor

`~/.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "splitser": {
      "command": "/absolute/path/to/splitser-mcp/mcp/run_mcp.sh",
      "env": {
        "SPLITSER_EMAIL": "you@example.com",
        "SPLITSER_PASSWORD": "your-password"
      }
    }
  }
}
```

WieBetaaltWat: `"SPLITSER_BASE_URL": "https://app.wiebetaaltwat.nl"`, `"SPLITSER_LANG": "nl"`.

Reload MCP after edits.

## Tools

All return JSON strings.

### Session

| Tool | Purpose |
| --- | --- |
| `splitser_validate_session` | Logged-in user |

### Lists

| Tool | Purpose |
| --- | --- |
| `splitser_list_lists` | Your lists |
| `splitser_get_list` | One list |
| `splitser_create_list` | New list |
| `splitser_update_list` | Rename / change currency |

### Members

| Tool | Purpose |
| --- | --- |
| `splitser_list_members` | Members on a list |
| `splitser_add_member` | `nickname` (new) or `user_id` (existing) |
| `splitser_delete_member` | Remove member |
| `splitser_create_list_invitation` | Invite link |
| `splitser_friends_sync` | Friends you can add |

### Expenses

| Tool | Purpose |
| --- | --- |
| `splitser_list_expenses` | List expenses |
| `splitser_get_expense` | One expense |
| `splitser_create_expense` | Create (`amount_euros` or `amount_fractional`; optional `shares`) |
| `splitser_update_expense` | Update (needs `shares_json`) |
| `splitser_delete_expense` | Delete |
| `splitser_search_categories` | Category by text |

### Balances and settlements

| Tool | Purpose |
| --- | --- |
| `splitser_get_list_balance` | Balance per member on one list |
| `splitser_list_balances` | Your balances on all lists |
| `splitser_settlement_preview` | Preview before settling |
| `splitser_list_settles` | Past settlements |
| `splitser_get_settle` | One settlement |
| `splitser_create_settle` | Settle a list |

Amounts: fractional cents (`1234` = EUR 12.34). On create/update you can pass `amount_euros` instead.

`shares` / `shares_json` rows (create and update):

```json
[
  {"member_id": "…", "exact_euros": "5.00"},
  {"member_id": "…", "factor": 2},
  {"member_id": "…", "factor": 1}
]
```

Exact amounts first; remainder split by `factor` or `percent`. Or omit `shares` and use `split_member_ids` + `split_type` for a simple equal/percent split.

## Out of scope

No iDEAL/Bancontact or bank linking.

## Dev

```bash
uv run ruff check src
```

Repo root: [../README.md](../README.md). Agents: [../AGENTS.md](../AGENTS.md).

## Private HTTP deployment

The Docker image keeps all stdio tools available over stateless MCP Streamable HTTP.
It is intended for a single owner, not a public multi-user service. Build and
publish on ARM64 using the repository workflow; the portable Compose file does
not publish host ports.

1. Provision a private socket directory writable by container UID 10001, and
   mount it into an HTTPS reverse proxy. Route only `/mcp` to `mcp.sock`.
   No other service may access that directory. Cloudflare Tunnel can mount it
   read-only and use a Unix socket origin.
2. Download [ChatGPT connector IP ranges](https://openai.com/chatgpt-connectors.json)
   to a local file, validate its nonempty CIDRs and refresh the file regularly.
   Restart the container after refreshing the file. The proxy must supply the
   genuine `CF-Connecting-IP` header; never route an untrusted proxy to the socket.
3. Set Compose parameters `SPLITSER_SOCKET_DIR`, `SPLITSER_IP_RANGES_FILE` and
   `SPLITSER_MCP_HOST` to the actual origin hostname (without scheme or path).
   Set a unique random `SPLITSER_MCP_TOKEN` of at least 32 ASCII characters via
   the deployment secret manager. Set upstream account credentials using the
   same manager, not in Git, plugin files or chat. The server can start before
   upstream credentials are configured; account calls won't work until then.
4. Configure the private MCP connection with the HTTPS endpoint and the separate
   MCP bearer credential. Test anonymous and invalid requests (401), an
   unauthorized source address (403), and authenticated discovery through the
   connector. Verify a read of the owner's lists before using write tools.
5. The Docker volume persists the private session cookie. Back it up only to
   encrypted private storage. Rotate the MCP credential and revoke the upstream
   session if either is exposed.

The API does not move real funds; write tools change shared expense records.
Review the exact list, payer, amount, split and date before writing. Never
retry a failed expense creation blindly. If a timeout occurs, read the list
to determine whether the write succeeded.

The HTTP smoke test uses synthetic requests and mock account data:

```bash
cd mcp
uv run python -m unittest discover -s tests
```
