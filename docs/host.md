# Shortest Path Forever navigation

The alpha supports WoW Forever 1.60.1.71619, interface 16001. Enable Journeys in Shortest Path Forever. Outside combat, Shift-click a creature in the Next! target picker to request directions. Core resolves the destination and handles picker feedback. Connect controls the adapter lifetime.

## Host reference

Reviewed [release v1.59.5](https://github.com/cjber/shortest-path-forever/tree/23351f059c5a6ed90fe5fe092bb488101dcf3439) and [upstream revision 0350ee2](https://github.com/cjber/shortest-path-forever/tree/0350ee2511fec7265e80990d01c23d5380a712fa). Both publish `ShortestPathForever.API` version 2, minor 18. The adapter requires version 2 and both functions. [JourneyState appeared in minor 6](https://github.com/cjber/shortest-path-forever/blob/v1.59.5/docs/api.md#L30-L35). The capability check also works without a minor field.

| API | Behavior |
| --- | --- |
| [JourneyState()](https://github.com/cjber/shortest-path-forever/blob/v1.59.5/Core/API.lua#L739-L746) | Returns a [fresh state](https://github.com/cjber/shortest-path-forever/blob/v1.59.5/Core/APIStops.lua#L34-L69) or `nil, "loading"`. The [state fields](https://github.com/cjber/shortest-path-forever/blob/v1.59.5/docs/api.md#L361-L378) distinguish ownership, combat, corpse guidance and work in progress. |
| [Navigate(owner, map, x, y, title, kind)](https://github.com/cjber/shortest-path-forever/blob/v1.59.5/Core/API.lua#L605-L608) | The [one-stop call](https://github.com/cjber/shortest-path-forever/blob/v1.59.5/docs/api.md#L115-L122) takes owner `QuestTargets`, a positive UI map ID, two 0–1 fractions, the localized target name and kind `objective`. Only literal `true` confirms acceptance. Pathfinding can still fail later. |

The upstream [TOC](https://github.com/cjber/shortest-path-forever/blob/v1.59.5/ShortestPathForever.toc#L1-L9) declares [GPL-3.0-or-later](https://github.com/cjber/shortest-path-forever/blob/v1.59.5/LICENSE). The [legacy Next! behavior](https://github.com/simonjacknine/next/blob/0af080115cc1bdf69d8c9958aab88057cffe365f/QuestTargets/ShortestPath.lua) was reviewed under [GPL v3](https://github.com/simonjacknine/next/blob/0af080115cc1bdf69d8c9958aab88057cffe365f/LICENSE). This [MIT-licensed plugin](../LICENSE) calls the public API and bundles no host source, libraries or data.

## Click handling

Availability probes, enable and disable leave the journey untouched. For a click, call `Navigate(ctx, request)` directly. It validates the four fields from [SourceContract.Navigation](https://github.com/simonjacknine/next/blob/0af080115cc1bdf69d8c9958aab88057cffe365f/QuestTargets/SourceContract.lua#L69-L77), reads journey state once and checks the active context, combat and API identity again before submission. `Check(ctx)` is an independent read-only inquiry. Calling it before navigation would read state twice.

- `busy` protects player guidance, foreign owners including paused routes, combat, corpse runs, pending searches and settling plans. A settled route owned by `QuestTargets` may be replaced.
- `failed` covers an obsolete context, unsupported API, invalid destination, loading or unreadable state, host errors and rejected calls.
- No click is queued or replayed. A synchronous callback cannot submit the same click again. The adapter never cancels a route, reads a database or creates UI.

## Verification

Run `python -m pytest -q tests/test_adapter.py` with Lupa and Lua 5.1. These tests use host doubles. The API modules from both reviewed revisions also ran in an isolated Lua 5.1 smoke test with simulated journey and game services.

WoWHated's local Forever UI export was 1.60.1.71346 and its globals index is incomplete. The 71619 client source confirms [the interface return](https://github.com/Gethe/wow-ui-source/blob/2b3f09328bec9bc7ccc08aa3a15090d0307d86ac/Interface/AddOns/Blizzard_APIDocumentationGenerated/BuildDocumentation.lua#L10-L21), [combat guard](https://github.com/Gethe/wow-ui-source/blob/2b3f09328bec9bc7ccc08aa3a15090d0307d86ac/Interface/AddOns/Blizzard_AddOnPerformance/AddOnPerformance.lua#L54) and [secret-value check](https://github.com/Gethe/wow-ui-source/blob/2b3f09328bec9bc7ccc08aa3a15090d0307d86ac/Interface/AddOns/Blizzard_APIDocumentationGenerated/FrameScriptDocumentation.lua#L287-L301).

In game, verify ordinary clicks, a successful Shift-click, replacing a Next! route, paused foreign guidance, disabled Journeys and a combat transition. Confirm no delayed route starts on leaving combat. Live input, taint and actual pathfinding require a client.
