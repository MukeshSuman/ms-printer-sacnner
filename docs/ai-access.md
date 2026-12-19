# Using PrintHub from an AI assistant

1. In PrintHub open **Settings → AI access**, choose Print and/or Scan, and create a token.
2. Paste the shown text into your assistant. The token is shown once; revoke it there at any time.

## Claude Code

```bash
claude mcp add --transport http printhub https://print.example.com/mcp --header "Authorization: Bearer ph_..."
```

Tools: `status`, `create_upload_link`, `upload_document`, `print_document`, `print_job_status`, `scan`.

## claude.ai (web and mobile)

Add a custom connector with server URL `https://print.example.com/mcp`, set **Sign-in method** to
**API key**, paste the token and keep **Send as: Authorization: Bearer**. Use a separate token so you
can revoke it on its own.

To print a file from a chat, ask for an upload link. The assistant returns a one-time URL
(10 minutes): open it and pick the file, then say "done". If your assistant can run code and your
site's domain is on its network allowlist (claude.ai: **Settings → Capabilities**), it can upload
the file itself with `curl`. The URL only uploads one file; it cannot print or read anything.

## Claude Desktop

Add to `claude_desktop_config.json` (needs Node.js; `mcp-remote` is a third-party bridge):

```json
{ "mcpServers": { "printhub": { "command": "npx",
  "args": ["mcp-remote", "https://print.example.com/mcp", "--header", "Authorization:Bearer ph_..."] } } }
```

## Anything that can run commands

`curl -H "Authorization: Bearer ph_..." https://print.example.com/agent` prints the full help.

## Activity record

The **AI** tab lists every print and scan an assistant made, with the token name, time and a preview.
A copy of each document is kept in `DATA_DIR/ai` and never expires; removing an entry only hides it.
Dry runs are not recorded.

## Limits and safety

- One print job may use at most `AGENT_MAX_SHEETS` sheets (default 20).
- `dry_run=true` returns the sheet count without printing.
- If an access proxy (for example Cloudflare Access) protects your site, `/mcp` and `/agent` need a
  bypass or service-token rule; they are protected by the access token (`/agent/drop/...` by its
  one-time ticket).
- Use HTTPS outside your LAN: the token travels in a request header.
