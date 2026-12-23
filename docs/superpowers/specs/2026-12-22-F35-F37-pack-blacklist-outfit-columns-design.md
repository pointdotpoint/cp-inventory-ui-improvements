# F35, F36, F37: hidden packs, outfit columns, remembered pack filter

Date: 2026-12-22. Target version: 1.1.0 (three features, one release). Base: `main` at c3f6aa7 (1.0.10).
Worktree `~/.mod-worktrees/cp-inventory-ui-improvements-F35`, branch `feature/F35-F37-pack-blacklist-outfit-columns`.

One spec and one branch for all three: F35 and F37 both change `WardrobeTabsPackList`, the PACK list's rows and
the pack click handler, and all three add saved fields and header buttons in the same index space. Built apart
they would conflict in the same 200 lines and need three sets of game turns on three game versions.

## The user's words

- F35: "we need a setting on the mod settings where the user will be able to blacklist packs from the select. for
  example blacklisting "base game" would hide base game entry from the wardrobe pack select (and hide it's items
  from the wardrobe grid)"
- F36: "the outfit grid needs a column number picker just like we have for the main wardrobe grid. it should range
  from 1-4 columns and the selected choice should be remembered between launches."
- F37: "the pack select should remember the options the user last chose. also add a clear icon to reset the current
  choices."

## Goals

- F35: a player can hide BASE GAME and any mod pack. A hidden pack has no row in the PACK list and its items never
  show in the card grid, whatever filter or search is on.
- F36: 1 2 3 4 buttons in the OUTFITS view pick the outfit grid's columns; the choice survives a relaunch.
- F37: the ticked packs survive closing the wardrobe and a relaunch; an X on the PACK button unticks them all.

## Non-goals

- No change to the card grid's own 4 5 6 7 picker, to Equipment-EX's or WEAVE's filters, or to the archive.
- Hidden packs do not change outfits, the body column, what V wears or what an outfit load puts on.
- No settings shared across savegames beyond what Mod Settings stores (see Constraints).
- No gamepad route for the new buttons (the mod's buttons are mouse-only today).

## Anti-goals

- No `@replaceMethod`; nothing new hooked in Equipment-EX or WEAVE.
- No new hard requirement (Mod Settings stays optional; no RedFileSystem or other storage plugin).
- No Mod Settings `String` setting: it exists only in Mod Settings 0.2.39; the 2.5 and 2.31 installs run 0.2.25
  and 0.2.21.
- Nothing worn may become impossible to take off because its pack is hidden (the body column still lists it).

## Constraints found

1. **Mod Settings cannot list the player's packs.** Its settings are fields of a script class, fixed at compile
   time (Bool, numbers, enums; free text only since 0.2.39). Packs are found in game from the player's own items
   (`WardrobeTabsDetectPack`), so no fixed list exists to put there. BASE GAME is the one choice every player has.
2. Saved state the mod already has is `persistent` fields added to `OutfitSystem` (`m_wtColumns`, `m_wtOutfitSort`,
   `m_wtFavourites`): stored in the savegame, so per save. `array<CName>` of names made at runtime is proven by
   `m_wtFavourites`. Mod Settings values are global (`user.ini`).
3. The pack list (`ViewManager.m_wtPackList`) lives for one game session; `ViewManager` is a `ScriptableSystem`,
   made anew per load. Packs are appended as their first item is met, so a saved choice must be keyed by the pack's
   prefix (`yv`), not by its index.
4. Buttons are indexed (`WardrobeTabsConfig.*Button()`); the click handler's last branches catch every index above
   `ColumnButton(4)`. New buttons go after `SourceButton(2)` and are dispatched before those branches.
5. With a filter on, `WardrobeTabsUpdateMatches` runs `WardrobeTabsMatches` on every item of every slot. Pack
   detection is cached per record for the session and per item; counting packs on every opening was once most of
   the mod's opening time with 9000 items, so the cost of hiding has to be measured.
6. Outfit cells are script-made and pooled at a fixed size with 7 icon slots each, in flat arrays
   (`m_wtOutfitIcons[cell * 7 + slot]`).

## Approaches for F35

- **A. Mod Settings only, text field** ("hidden packs: yv, kozsa"). Meets the words literally, but needs Mod
  Settings 0.2.39 (not on 2.31/2.5 installs), and players would type prefixes they cannot see. Rejected.
- **B. Mod Settings switch for BASE GAME, mod packs hidden from inside the PACK list.** The user's own example
  works exactly as said; mod packs are hidden where they can be listed. Two places, but each is the only place
  that can do its part. **Picked.**
- **C. Everything inside the PACK list, nothing in Mod Settings.** One place, but drops the Mod Settings entry the
  user asked for, and BASE GAME would be per save.

**Decision to confirm at approval:** B. If the user wants every pack in Mod Settings, that is not possible on
2.31/2.5 (constraint 1); if they prefer C, only the BASE GAME switch moves.

## Design

### F35: hidden packs

- **Mod Settings:** new switch `hideBaseGame` (default off) in `WardrobeTabsSettings`, category "Packs":
  "Hide base-game items" / "Removes BASE GAME from the PACK list and base-game items from the item grid.
  Hide other packs with HIDE PACKS at the bottom of the PACK list." Read like the other two settings: a fresh
  copy per wardrobe opening. Without Mod Settings it stays off.
- **Mod packs:** new saved field `OutfitSystem.m_wtHiddenPacks: array<CName>` (pack prefixes). The PACK list gets a
  footer button HIDE PACKS (below the rows). It switches the list to a hide mode: rows show every pack with owned
  items, hidden ones included (no ALL, no BASE GAME row); a hidden pack reads HIDDEN where its count was and is
  dimmed; a click hides or shows it. The footer reads DONE in this mode. DONE, PACK, or closing the list leaves
  the mode and refills the grid once.
- **Effect** (`WardrobeTabsPackList.hidden` state: `baseHidden`, each pack's `hidden`, `hiddenCount`):
  - Each item's flag (`InventoryGridItemData.m_wtPackHidden`) is worked out when first asked for and kept until the
    hidden set changes (`m_wtPackStamp` against `hideVersion`, read through `WardrobeTabsPackHiddenOf`). Each slot's
    hidden count is kept on the session's pack list (`slotHides`) with what it was counted from, so an opening
    with the same hidden packs and the same lists reads no item for it; a slot whose list changed is recounted
    alone. (Changed after game turn #765, which measured 12 ms per opening for a pass over every item.) The grid
    fill (`WardrobeTabsApply`), `WardrobeTabsMatches` and the NEW dots test the flag only while something is
    hidden (`WardrobeScreenController.m_wtHideList`), and `WardrobeTabsFiltering` stays false, so the unfiltered
    fast paths are kept.
  - The PACK list in normal mode has no row for a hidden pack (and no BASE GAME row while it is hidden); ALL's
    count leaves hidden items out.
  - Hiding a pack unticks it (and removes it from F37's saved ticks). A hidden pack with no owned items
    stays listed in hide mode, so it can be shown again.
  - NEW: hidden items light no dot (slot chips, area tabs, PACK, ALL) and are not in the NEW filter. Their tags
    stay stored, so they show as NEW again if the pack is shown. CLEAR ALL still clears every tag.
  - Slots left with no visible item hide their chip, as they do today under any filter.
  - Not affected: body column (worn items of hidden packs are listed and can be unequipped there), outfits view,
    outfit loads, hover try-on of visible cards.
- The opening's `ready` log line gains `hide base game <bool>, <n> packs hidden`.

### F37: remembered ticks and the clear icon

- New saved fields `OutfitSystem.m_wtPackTicked: array<CName>` (prefixes) and `m_wtPackBaseTicked: Bool`, written
  after every `Toggle` from the click handler and the clear icon.
- Restore when the session's pack list is created (`WardrobeTabsPacks()`): each saved prefix gets its pack entry
  made at once (find-or-create by prefix, factored out of `WardrobeTabsDetectPack`, same naming) with
  `selected = true`, then the counters are recomputed (`Recount()`, split out of `Toggle`). So the first grid fill
  of the first opening is already filtered and the button reads `PACK: <name>` / `PACK: n SELECTED`.
- Per save, like the columns (constraint 2): a new game starts with ALL.
- A remembered pack that no longer has items (mod removed, other item source) keeps its ticked row with count 0,
  as a ticked pack does today, so it can be unticked; the X also clears it.
- **Clear icon:** an X at the right end of the PACK button, built like the search box's X (its own canvas added
  after the button so it takes the click, press/release paired through `m_wtPressed`). Shown only while at least
  one pack is ticked; the button's label narrows by the X's width while it shows. A click unticks everything
  (`Toggle(0)`), saves, refills the grid and leaves the list open or closed as it was. ALL in the list keeps
  working as today.

### F36: outfit columns

- New saved field `OutfitSystem.m_wtOutfitColumns: Int32` (0 = never picked = 4, today's layout);
  `WardrobeTabsOutfitColumns()` clamps to 1..4.
- Buttons 1 2 3 4 (`OutfitColumnButton(n)`) in the OUTFITS header at the place the 4 5 6 7 buttons have in the
  wardrobe view (those are hidden in OUTFITS), in `m_wtOutfitsOnly`, the picked one highlighted the same way.
- Fewer columns make bigger cells, as in the card grid. The grid keeps its width (1632), so per count:

  | Columns | Cell width | Icon size | Cell height | Icons shown (last reads +N) |
  |---|---|---|---|---|
  | 4 (default) | 396 | 46 | 172 | 7 (unchanged) |
  | 3 | 533 | 60 | 186 | 7 |
  | 2 | 808 | 80 | 206 | 9 |
  | 1 | 1632 | 100 | 226 | 15 |

  Width = (1632 − 16 × (n − 1)) / n; height = 126 + icon size; icons = floor((width − 26) / (icon size + 6)).
  Name and info lines run the new width. Sizes are a starting point to tune in the first game turn.
- A pick stores the count, drops the pooled cells (each removed from the content canvas; hover, pressed and
  icon-path caches cleared), resets the scroll to the top and refills with `WardrobeTabsShowOutfits`, which makes
  cells at the new size. `WardrobeTabsConfig.OutfitColumns()/OutfitCellWidth()/OutfitCellHeight()/OutfitIcons()/
  OutfitIconSize()` become functions of the count; every use of them (fill, style, scroll, hit index) takes it.
- Search, SORT, favourites, worn bar, delete, SAVE OUTFIT, the watcher: unchanged.

### Shared

- Localization: new keys in all 19 `localization/*.yaml` (Settings-Packs, Settings-HideBaseGame, its -Desc at
  most 255 characters, Pack-Hide, Pack-Done, Pack-Hidden), `tools/gen_localization.py` rerun. The X and the
  digits need no text.
- Version 1.1.0 in `WardrobeTabsConfig.Version()`, README, `release/NEXUS.bbcode`, CLAUDE.md sections for packs,
  columns and settings.
- No archive change: `WardrobeTabs.archive` stays byte-identical to 1.0.10's.

## Performance (the user's condition at approval, 2026-12-22)

"approved. just make sure none of these changes will impact the mod's performance negatively": no slower wardrobe
opening, grid fill, PACK list opening, scrolling or search than 1.0.10.

- With nothing hidden and nothing ticked, the added work per opening is: one settings field, one pass over the
  slots (not the items) that finds nothing to flag, and four more buttons. No added per-tick work except one
  visibility compare for the X.
- Hidden packs: the first opening after the hidden set or a slot's list changed counts that slot's hidden items
  (all slots on a session's first opening, which also detects every record's pack once, as 1.0.10 does at the first
  PACK list opening or tick). Later openings read the kept counts and flag only the items of the slot shown. A
  slot's kept count is trusted while its size, first item, last item and WEAVE's hidden count are the same, and
  only while it leaves the slot at least one item: a slot that would be empty is always counted again, so a
  slot's chip is never hidden, and the selection never moved, on an old count. A list changed in the middle with
  those four equal keeps an old count until the next change: the number on the slot's row and in the header
  can be off by the items swapped; the cards shown are always right (each item's own flag).
- Pack detection (review 1): a record's prefix is looked up in a map instead of being compared with every known
  pack, and the list of known names is read once per pack. With hundreds of packs the comparison was most of the
  first detection of a session (1.0.10's first PACK list opening, 1.1.0's first opening with a hidden pack or a
  remembered tick). The first opening of a session with a hidden pack or a remembered tick still detects every
  record once: that cost is measured and stated in the packet, and is the user's call (hub D327).
- With nothing hidden, the item test of the search and filters (`WardrobeTabsMatches`) is 1.0.10's: the
  hidden-pack test is made by its callers, in a separate loop used only while something is hidden.
- Remembered ticks are restored when the session's pack list is made, before the first capture: the first grid
  fill is already the filtered one, with no second refill. The same filter cost as ticking by hand today.
- Saved fields are written only in click handlers, when a choice changes; nothing is written per opening or tick.
- HIDE PACKS refills the grid once, on leaving the mode, and only if something changed.
- Outfit cells: at 4 columns the sizes and the cell pool are the ones of 1.0.10; the pool is rebuilt only on a
  pick. Scrolling moves one canvas as before.
- Measured in the game turn, 1.0.10 against this build, same save, same item source (WARDROBE STORE, 14,320
  items), Verbose probe timings, three openings each: opening (capture to first fill), a slot switch, a search,
  opening the PACK list, a tick. The numbers go into the release packet.

## Acceptance criteria

Offline (O) or in game (G). In-game ones run on 2.51 (WEAVE 1.7.2) in full; on 2.5 (WEAVE 1.6.4) and 2.31 (plain
Equipment-EX 1.2.9) the short list marked *.

1. O: the release zip's scripts compile on the 1.0.10 matrix (2.51: WEAVE 1.7.2, 1.6.4, plain EEX 1.3.3; 2.5:
   WEAVE 1.6.4; 2.31: plain EEX 1.2.9, WEAVE 1.7.2), with and without Mod Settings' scripts present.
2. O: `gen_localization.py --check` passes; every new description is at most 255 characters in every language.
3. O: the archive in the zip has the same sha256 as 1.0.10's.
4. G*: Mod Settings shows "Hide base-game items" under Wardrobe UI Improvements. On: the PACK list has no BASE
   GAME row, a slot that held base-game and mod items shows only the mod items, ALL's count equals the sum of the
   listed packs. Off again: BASE GAME and its items are back. (Screenshots of both, `ready` log line.)
5. G*: HIDE PACKS: hide one mod pack, DONE: its row is gone, its items are gone from the grid and from a search for
   an item name of that pack and for the pack's name; show it again: all back. (Screenshots, Verbose log.)
6. G: a hidden pack that was ticked is unticked; a worn item of a hidden pack is still in the body column and
   middle-click takes it off; an outfit holding such an item still loads it.
7. G: a NEW item of a hidden pack lights no dot and is not under NEW; shown again, it is NEW.
8. G*: tick two packs, quit to desktop from the game menu, relaunch, load the same save: the button reads
   `PACK: 2 SELECTED` before the list is opened, the grid is filtered, both rows are ticked. Same for one pack
   (`PACK: <name>`) and for BASE GAME. Hidden packs also survive the relaunch.
9. G*: the X shows only while a pack is ticked; a click unticks all, the grid refills, the label reads
   `PACK: ALL`, the X goes; after a relaunch nothing is ticked. The X's click does not reach a card or open the list.
10. G*: OUTFITS shows 1 2 3 4 with 4 lit on a save that never picked; each pick lays the cells out in that many
    columns at the table's sizes with no overlap or clipped text, scroll bar and wheel reach the last row, click
    wears the right outfit, star and delete act on the right cell (checked at 1 and 3 columns).
11. G*: pick 2, quit, relaunch, load: OUTFITS opens with 2 columns and 2 lit. The card grid's own column choice is
    unchanged by it, and the other way round.
12. G: saves (quality bar C5): a 1.0.10 save loads with 1.1.0 (ALL, nothing hidden, 4 columns); a 1.1.0 save with
    ticks, hidden packs and 2 columns loads without the mod with 0 script errors.
13. G: performance against 1.0.10 on the 14,320-item WARDROBE STORE, medians of three: with nothing hidden or
    ticked, opening, slot switch, search and PACK list opening are each no slower than 1.0.10 beyond run-to-run
    noise (at most 5% or 3 ms, whichever is larger); with one pack hidden, opening is no slower than 1.0.10 with
    nothing hidden; a restored tick causes exactly one grid fill on opening (probe: one `Apply` line). Outfits
    view at 4 columns: fill time no slower than 1.0.10. Table in the packet.
14. G: regression: the 1.0.10 hand checklist (packet `docs/releases/v1.0.10.md`) passes on the release zip,
    including Enter in the delete popup and UPDATE / REVERT.

## Test plan

- Offline: `tools/compile-check.sh` variants and the compile-case kit from 1.0.10
  (`/mnt/ssd_1tb/mod_backups/wardrobe/evidence-1.0.10-20261221/compile/cases.py`), localization check, a length
  check on descriptions, `sha256sum` of the archive.
- In game: the 1.0.10 turn kit (`kit.sh 251|25|231 backup`, `inst`, `start`, `ui.sh`, `save`, `restore`), one game
  at a time, WEAVE's `outfits_presets.json` backed up and restored. Verbose on in a dev copy for the first turn
  (tuning the outfit cell sizes, log lines for ticks/hidden/columns); the last turn installs the release zip with
  Verbose off. Each criterion gets a screenshot named by its number; relaunch criteria (8, 9, 11) quit from the
  game menu and compare the `ready` line and a screenshot before and after. Criterion 12 uses throwaway saves that
  the restore removes. Criterion 13 reads the existing probe timings.
- Mod Settings `user.ini` is backed up before the turn and restored after (criterion 4 writes to it).
- Then the user's hand check on the Steam 2.51 game before any release step.

## Risks

- **Not what the user pictured for F35** (a list of packs inside Mod Settings). Raised above; cheap to redirect
  before the build.
- A remembered pack filter can make a slot look empty on a later launch. The PACK button stays highlighted with
  its label and the X while a filter is on; hidden packs show nowhere until HIDE PACKS is opened, so the README
  and the setting's description say where to undo it.
- The per-capture pass while something is hidden (criterion 13). Fallback: skip slots whose children did not
  change since the last pass.
- Four new saved fields on `OutfitSystem`: same mechanism as eight existing ones; criterion 12 covers it.
- Rebuilding outfit cells on a column pick with 40+ outfits may hitch once per pick; measured in the first turn.
- Per save, not global: a player with several saves sets ticks, hidden mod packs and outfit columns in each.

## Size

About 350 to 450 changed lines in `WardrobeTabs.reds`, 8 in `WardrobeTabsSettings.reds`, 6 keys × 19 languages,
docs. Two to three game turns (dev tuning on 2.51, then the release zip on 2.51, 2.5 and 2.31).
