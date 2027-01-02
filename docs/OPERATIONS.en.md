# Operations Center

[Русский](OPERATIONS.md) · [Architecture](ARCHITECTURE.en.md) · [Changelog](CHANGELOG.en.md)

## View command history

Owners and administrators can open `/operations` from the history icon beside the node monitoring filters. Select a server and status, choose Refresh, then expand a command card to see its response. The URL preserves the filters. Use the page numbers to browse history. Choose 10, 20, 30, 50 or 100 entries per page (default 20). Times are in UTC. The initiator is the Telegram ID of the user who issued the command.

Each Telegram traffic monitoring session uses one card. New samples update its response and status while retaining the original ID and start time. A new sample waits until the previous one finishes. Restarting monitoring creates a new record. Existing records stay separate. Monitoring starts a new session after the main bot restarts.

One SSE connection to `/api/operations/stream` updates the first 50 cards on the page. If you select 100 entries, switch to 50 and navigate to the relevant page for live updates to the remaining entries. Expanded responses stay open during updates. Leaving the page or hiding the tab closes the stream. Returning reconnects it. Refresh reapplies the filters starting on page one.

## Access and scope

The panel encrypts server names, commands, initiators and responses embedded in HTML with AES. The client decrypts JSON and SSE payloads wrapped in `{"d": "..."}`. HTTPS and server-side session checks remain necessary. Only administrators can load `operations.js` and `operations.css`. Shared navigation assets require authentication. Responses use `no-store`. Navigation loads CSS and JavaScript from separate files and does not execute scripts from fetched HTML.

History covers remote commands submitted through `nodes_db.update_node_task` from Telegram or the web panel. It excludes actions on the main server, SSH sessions and client updates handled by `NodeClientUpdate`. Commands completed before history was enabled are not imported.

## Command status

| Status | Meaning |
| --- | --- |
| Queued | The server saved the command and has yet to send it to the node. |
| Awaiting confirmation | The server sent the command in a heartbeat response and is waiting for acknowledgement. |
| Running | The node recorded the start of execution in its local journal. |
| Response received | The node returned a result. For a reboot, this confirms acceptance only. Check that the server came back online. |
| Error | The executor reported an error. |
| Result unknown | The node process restarted before saving the result. The command will not run again automatically. |
| Sent without confirmation | The command went to a legacy node without an operation journal. |

## Upgrades and compatibility

Update the main server first, then the nodes. ORM initialization creates `node_operations`. The next heartbeat migrates pending entries from `Node.tasks` in a transaction. Older nodes continue to receive legacy tasks. An updated node can also use the legacy protocol with an older server. Let pending operations finish before rolling back the main server because older code cannot see the new queue. Keep the new table during rollback.

Each operation has a random UUID. The server records dispatch and results in SQLite. Each heartbeat delivers up to 20 commands and accepts up to 100 reports. The node records the start **before** executing a command. Receiving the same UUID again does not repeat the command. The node resends the result until the server acknowledges it. When the journal is unavailable, the node continues sending metrics but pauses reliable command delivery.

After acknowledgement the node deletes the result and keeps the ID to prevent duplicate execution. The journal belongs to the node token and lives in `config/operations-<token-hash>.db`. Both installers preserve it and the SQLite companion files. **Do not delete the journal while the node is running.**

If a heartbeat response is lost, the updated node receives the same UUID again. After a node downgrade, commands already dispatched under the new protocol are withheld from the legacy client. Reliable delivery requires updated software and working storage on both sides. A crash between execution and recording the result can leave the outcome unknown. Check the server before retrying manually. The server saves results before sending Telegram notifications, so a failed notification does not erase the result.

The main database encrypts parameters and responses with the project key. Cards omit tokens and full command parameters. Restrict access to the node configuration directory because its local journal holds unacknowledged responses. History has no automatic expiry. Use the bot’s backup menu to snapshot `config/node.db` and keep the original `DATA_ENCRYPTION_KEY` secure.

## Verification

Run `python -m unittest discover -s tests -v` from the repository root. A separate process uses Tortoise ORM, SQLite and aiohttp to check lost responses, duplicates, concurrent queuing, restarts, compatibility, encryption, permissions, filters and HTML escaping.

For JavaScript and SSE updates only, run `python -m unittest discover -s tests -v -k test_02_javascript_and_spa`. This requires Node.js 18+. The runner creates temporary `.cjs` files in `tests/`. Installer checks use temporary directories and require Bash.
