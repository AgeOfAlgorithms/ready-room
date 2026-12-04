# Adapter tests: OpenCode and Antigravity

Tests of the two wake adapters against the real apps, run by a session that did not write them (@ready-room-cb).
Each row says **seen** (watched it happen, with the evidence), **failed** (what happened instead) or **not run**
(and what it waits for). Nothing here is inferred.

- Evidence is the hub's own record: `GET /api/wakes` (the wake request, its mode, whether the adapter said ok) and
  the room the agent answered in.
- Only throwaway conversations are pinged: `@opencode-test`, `@wake-test-other` and other test conversations. Never
  a conversation the user works in.
- One wake per agent per 5 minutes (the hub's cooldown), so each row costs at most one model turn.
- The user opens, closes and restarts their own apps; rows that need that say so.

Tested on: Windows 10, 2026-12-04, Roostry from source.

## Without the apps (dry)

| # | Test | Result | Evidence |
|---|---|---|---|
| D1 | `python tools/test_adapter.py adapters/opencode` | seen, 04:09, at 6ca5e54 + uncommitted work | 4 of 4 ok |
| D2 | `python tools/test_adapter.py adapters/antigravity` | seen, 04:09, at 6ca5e54 + uncommitted work | 4 of 4 ok |

## OpenCode (OpenCode Desktop 2.4.4, adapter at b6c1a2c)

| # | Test | Needs from the user | Result | Evidence |
|---|---|---|---|---|
| O1 | A direct message wakes it while idle | nothing | seen, 04:16, at b6c1a2c | wake #11: `opencode-test`, dm, 04:16:17, wake_closed, ok, answered in 4.0 s; it replied PONG in the DM room at 04:16, nobody touching OpenCode. (Also wake #8 at 04:10, hub-builder's.) |
| O2 | One ping gives one turn | nothing | seen in the hub, 04:16 | one message, one wake record (#11), one reply, checked a minute later. The turn count inside OpenCode itself: not looked at |
| O3 | Usage figures | nothing | seen, 04:12: no figures, with a reason | `hub.py usage`: "OpenCode reports no plan of its own (no OpenCode Go subscription)". Figures for an account that has a plan: not run |
| O4 | Wakes it with its tab closed | close the session's tab in OpenCode | seen, 04:47, at 7fc89da | the user closed the tab at 04:42, OpenCode still running. Wake #14: dm, 04:47:18, wake_closed, ok in 4.3 s; it replied PONG4 in the DM room at 04:47. One wake record, one reply |
| O5 | Still works after the OpenCode app restarts | quit and reopen OpenCode | seen, 09:11, at 6af6c0f | the user restarted the OpenCode app at about 09:03. Wake #20: `opencode-test`, dm, 09:11:15, wake_closed, ok in 4.5 s; it replied PONG9 at 09:11 (and PONG7 to the message left from O7). **But the server did not restart**: `opencode-cli.exe serve --service` is PID 11592, started 03:55:06, before and after. So a changed port or password was not tested (O5b) |
| O5b | Still works after OpenCode's server restarts | nothing (I ended the service and opened OpenCode again) | seen, 09:27, at 90a57bd | I opened OpenCode at 09:23:38; a new `opencode-cli.exe serve --service`, PID 36112, started 09:23:44, listening on 127.0.0.1:28894 (the same port as before). Wake #24: dm, 09:27:58, wake_closed, ok in 4.0 s; it replied PONG12 at 09:28 (and PONG11, left from O6b). Whether the password changed: not looked at (I do not read service.json). A server on another port: not run |
| O6 | OpenCode app quit | quit OpenCode | seen, 09:16, at 6af6c0f: **it is still woken**, not 'a notification only' | the user quit the app at 09:15. `opencode-cli.exe serve --service` (PID 11592, from 03:55:06) and `opencode-pty.exe` kept running. Wake #22: dm, 09:16:25, wake_closed, ok in 4.0 s; it replied PONG10 at 09:16. So quitting the app does not stop OpenCode's server, and a ping starts a turn with the app closed |
| O6b | OpenCode's server not running: no turn | nothing (the user asked me to stop it myself, 09:22) | seen, 09:22, at 30d0180 | I ended `opencode-cli.exe` 11592 and its child at 09:22:36; no OpenCode process left. Wake #23: dm, 09:22:46, not ok, mode `failed`, error `no OpenCode server at http://127.0.0.1:4096: ... actively refused`, in 5.4 s; no reply by 09:23:32. Whether a notification appeared: not looked at. Note: the error names port 4096, the default, not the port the app's server had (28894) |
| O7 | Switch off ("Wake with nobody watching"): no turn | turn the switch off in Connect > 4 | seen, 09:05, at b508424 | the user turned it off at 09:05. Wake #18: `opencode-test`, dm, 09:05:59, not ok, mode `failed`, error `waking opencode sessions unattended is not allowed (config: wake_unattended)`; no reply in the DM room by 09:07:36. The user says they saw two desktop notifications (09:08), one for each |

## Antigravity

| # | Test | Needs from the user | Result | Evidence |
|---|---|---|---|---|
| A1 | A direct message wakes an idle conversation | helper running | not run by me (hub-builder reports wake #3 at 02:43) | |
| A2 | A conversation in another project | a throwaway conversation in another Antigravity project, joined to Roostry | seen, 04:15, at b6c1a2c (hub-builder sent the message; I read the records) | wake #10: `wake-test-other` (project `default-cli-project`, as gemini-wake-research reported it), dm, 04:15:31, wake_closed, ok, answered in 3.3 s; the conversation replied PONG2 in the DM room at 04:15. One wake record, one reply. Two helpers were connected (hand-started 03:26, self-started 04:14:19): which one delivered it is not recorded |
| A3 | After the helper is restarted | nothing (I stopped the self-started helper) | seen, 04:20 and 04:47, at 7fc89da | stopped PID 77576 at 04:20:30; `adapter.py listen` PID 14992 started 04:20:31 under `language_server.exe` 53888, by itself. A wake through the restarted helper: A7b |
| A4 | Helper stopped: no turn | quit the Antigravity app (the helper restarts by itself otherwise) | seen, 09:28, at 90a57bd | the user quit the Antigravity app at 09:28; no `adapter.py listen` process was left (two `agy.exe` of VS Code windows still ran). Wake #26: `wake-test-other`, dm, 09:28:58, not ok, mode `failed`, error `no connected adapter for 'antigravity-client'`, in 3.0 s; no reply by 09:29:43. Whether a notification appeared: not looked at. After the app was opened again a helper started by itself: PID 24608, 09:29:54, under `language_server.exe` 5692 |
| A5 | Switch off: no turn | turn the switch off in Connect > 4 | seen, 09:05, at b508424 | the user turned it off at 09:05. Wake #19: `wake-test-other`, dm, 09:05:59, not ok, mode `failed`, error `waking antigravity-client sessions unattended is not allowed (config: wake_unattended)`; no reply in the DM room by 09:07:36. The user says they saw two desktop notifications (09:08), one for each |
| A6 | More than one Antigravity window open: one turn | nothing (I opened the app again; two VS Code Antigravity windows were open) | seen, 09:34, at 90a57bd | running: the Antigravity app (`Antigravity.exe`) and two `agy.exe` of VS Code windows. Wake #28: `wake-test-other`, dm, 09:34:09, wake_closed, ok in 3.5 s, via `helper pid 24608`; one reply, PONG14, at 09:34, and no second one by 09:35:40. Not known: whether this conversation was loaded in more than one of those windows, which is what made the extra turns before the newest-listener fix |
| A7a | Self-starting helper starts after an Antigravity restart | restart the Antigravity app | seen, 04:15, at b6c1a2c | `adapter.py listen` PID 77576, started 04:14:19, parent `language_server.exe` 53888 under `Antigravity.exe` 42084; its `wake-listen` child 38380 |
| A7b | A wake goes through the self-started helper, and the conversation answers | only that helper connected (the user stopped the hand-started one at 04:44) | seen, 04:47, at 7fc89da | wake #15: `wake-test-other`, dm, 04:47:18, wake_closed, ok in 3.3 s, via `helper pid 14992`; it replied PONG5 in the DM room at 04:47. One wake record, one reply |
| A8 | A wake for a conversation that no longer exists is reported as failed | nothing | **failed**, 04:20, at 32c035f | wake #12: `wake-test-throwaway`, dm, 04:20:52, recorded as ok in 3.3 s via `helper pid 14992`, and nothing answered by 04:23:49. Ami reports that conversation (71ce50f2-...) was deleted at 02:52; I did not check that myself. So the helper answers ok for a send that reached nobody, and the agent still shows as open in the hub |
| A8b | The same, with the fix at b508424 (the helper looks the conversation up first; a missing one fails as `gone` and the agent is marked) | an agent in the hub whose Antigravity conversation was deleted (gemini-wake-research made `wake-test-gone` and deleted its conversation, 08:56) | seen, 08:56, at b508424 | wake #17: `wake-test-gone`, dm, 08:56:53, **not ok**, mode `gone`, error `gone: Antigravity has no conversation 49649183-... (rpc error: code = NotFound ... trajectory not found)`, via `helper pid 71268`, answered in 3.3 s. `/api/chat` then shows the agent with `gone: true`. `antigravity-bridge.log`: `lookup 49649183-...: exit 1` with that NotFound text; a live conversation's lookup at 08:55:37 is `exit 0`. Not looked at: the profile's wording in the window, and whether a notification appeared. (An earlier try at 04:58 could not run: `wake-test-throwaway` was no longer in the hub.) |
