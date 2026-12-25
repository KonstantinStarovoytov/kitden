# Test cases

What each browser test does on the page, step by step; what the page does that no test checks yet;
and what to check by hand before a release. How the tests run, and what they prove against the
real clients: [Developing Kitden](development.md#what-runs-where).

How to read it:

- A section is a tab of the page. Open a feature, then a case. One case is one browser test.
- Each row is a step and what the test checks right after it ("—": nothing yet).
- **Browsers:** "all three" is Chrome, Firefox and WebKit. Browser tests run every
  night on the demo sample, with no network and no real client; they do not run on pull requests.
- **No test yet:** no browser test does it. Unit or the page's Node tests may cover a part.
- **By hand: H\<n\>:** a [hand case](#by-hand), for what needs a signed-in client.

## Overview

16 cases with a test · 3 with no test yet.

<details>
<summary><b>Cards, worst first</b> · 8</summary>

<details>
<summary>O1. After Apply the skill list card says the new limit and leaves Needs attention</summary>

**Why:** A fixed limit would still be shown as a problem to a person.<br>
**Test:** `test_context_numbers.py::test_after_apply_the_overview_card_says_a_new_chat_shows_it`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code; in the fix click **Set to 1.1%**. | — |
| 2 | Click **Apply**. | **Undo** shows |
| 3 | Go to Overview. | The "Skill list in Claude Code" card says "The limit was changed after this chat: it is 1.1% now."; the **Needs attention** group does not hold that card |

</details>
<details>
<summary>O2. The lede's number matches the attention cards shown</summary>

**Why:** The Overview would promise a number of problems that does not match what a person sees.<br>
**Test:** `test_context_counts.py::test_the_lede_counts_the_cards_it_shows`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: brandkit turned off in the user's Claude Code settings; brainstorming and dup-a to dup-d copied into Claude Code's and Cursor's skill folders | — |
| 2 | Open the Overview | The lede says "need your attention"; the first attention card shows; the number in the lede equals the number of attention cards; there is one "load more than once" card |

</details>
<details>
<summary>O3. The first card is the skill list, and its button leads to its skills</summary>

**Why:** the biggest problem would hide below smaller ones, and a person would change a setting before they saw which skills it is about<br>
**Test:** `test_worst_first.py::test_the_first_card_is_the_skill_list_and_leads_to_its_skills`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the medium sample with dup-a, dup-b, dup-c and dup-d in ~/.claude/skills and ~/.cursor/skills | — |
| 2 | Open the Overview | The first card under Needs attention says "Skill list in Claude Code" and "4 skills appeared by name only in the last chat."; it does not say "Set to 1.1%" |
| 3 | Press **See 4 skills** on that card | Context opens; its fix has **Set to 1.1%** |

</details>
<details>
<summary>O4. Four copy cards fold into one row that opens and closes</summary>

**Why:** many cards of one kind would push every other problem off the screen<br>
**Test:** `test_worst_first.py::test_many_copy_cards_fold_into_one_row`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the medium sample with dup-a, dup-b, dup-c and dup-d in ~/.claude/skills and ~/.cursor/skills | — |
| 2 | Open the Overview | A row says "4 skills load more than once"; its cards are hidden |
| 3 | Press **Show** on the row | 4 cards show, each with **Keep one…**; none of the buttons inside is a primary button |
| 4 | Press **Hide** | The cards are hidden |

</details>
<details>
<summary>O5. The unreadable file card names its project and offers Copy path</summary>

**Why:** the person would not know which file is broken or where to find it<br>
**Test:** `test_worst_first.py::test_the_unreadable_file_card_names_its_project_and_copies_its_path`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the medium sample with dup-a, dup-b, dup-c and dup-d in ~/.claude/skills and ~/.cursor/skills | — |
| 2 | Open the Overview | The "Could not read mcp.json" card says "In project website" and has a **Copy path** button |

</details>
<details>
<summary>O12. See 4 skills opens Context on the four skills and changes nothing</summary>

**Why:** A person would have to find the cut skills on Context by hand, or change a setting before seeing them.<br>
**Test:** `test_verdict_link.py::test_see_on_the_overview_shows_the_four_skills_on_context`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: one run with the mouse, one with Enter and reduced motion on; Kitden names 4 skills behind Context's count, in 2 groups | — |
| 2 | On the "Skill list in Claude Code" card press **See 4 skills** (click, or focus and Enter) | Context opens on Claude Code (`#context?sel=client%3Aclaude_code`); the 2 groups that hold the skills are open; the 4 pills are lit; the first has focus and is in view; with reduced motion it has no animation |
| 3 | — | **Set to 1.1%** is offered in the fix; the preview has no **Apply**; the page sent no change or preview request |

</details>
<details>
<summary>O13. A rescan after See 4 skills does not show the skills again</summary>

**Why:** Every rescan would take the focus back to the first skill.<br>
**Test:** `test_verdict_link.py::test_a_rescan_after_see_does_not_show_the_skills_again`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the Overview; press **See 4 skills** | The first lit pill has focus |
| 2 | Put focus on **4 of 20 skills showed only a name** in the verdict; press **Rescan** without moving the focus | The page reads Context again; the count link keeps the focus |

</details>
<details>
<summary>O11. Servers that did not connect in the last chat get a card</summary>

**Why:** A person would not learn that a server's tools were missing from their last chat.<br>
**Test:** `test_context_tools.py::test_the_overview_says_which_servers_did_not_connect`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the last Claude Code chat's log says linear needs sign-in and postgres did not answer | — |
| 2 | Open the Overview | Needs attention holds "2 servers did not connect" with "In your last Claude Code chat: linear needs sign-in, postgres did not answer."; the lede's number is 3, the number of attention cards (2 without this one) |

</details>

</details>

<details>
<summary><b>Copies of a skill</b> · 4</summary>

<details>
<summary>O6. A copies card offers Keep one only where a copy can be kept</summary>

**Why:** A person would be offered to keep one copy where that would remove a plugin's copy they still need.<br>
**Test:** `test_context_counts.py::test_the_copies_card_of_a_skill_a_plugin_also_has_says_keep_one_only_where_it_can`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: brandkit turned off in the user's Claude Code settings; brainstorming and dup-a to dup-d copied into Claude Code's and Cursor's skill folders; open the Overview | — |
| 2 | Press **Show** on the "4 skills load more than once" card | That card says "Each has a copy you can keep."; the brainstorming card stands under **Can improve** and says "Two copies load in Claude Code and Cursor."; it does not say "keep one"; it has no **Keep one…** button |
| 3 | Press **Keep one…** on the dup-a card | Details show the list **Copies in Cursor** with 2 copies |

</details>
<details>
<summary>O7. Keep one… opens the skill with both copies named</summary>

**Why:** the person would not see which copies load or where they are<br>
**Test:** `test_numbers.py::test_keep_one_lands_on_the_skill_with_its_copies_named`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the medium sample with dup-skill in ~/.claude/skills and ~/.cursor/skills | — |
| 2 | Open the Overview | The dup-skill card says "Two copies" |
| 3 | Press **Keep one…** on that card | Details mention dup-skill; the dup-skill card is on screen; **Copies in Cursor** has 2 items, naming ~/.claude/skills and ~/.cursor/skills |

</details>
<details>
<summary>O8. Keeping one copy goes through preview, Apply and Undo, and Undo restores it byte for byte</summary>

**Why:** removing a copy could take a skill from another client, or Undo could not bring the folder back<br>
**Test:** `test_numbers.py::test_keep_one_copy_goes_through_preview_apply_and_undo`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the medium sample with dup-skill in ~/.claude/skills and ~/.cursor/skills | — |
| 2 | Open the Overview; press **Keep one…** on the dup-skill card | The card says "Two copies"; the ~/.cursor/skills copy in **Copies in Cursor** has no button |
| 3 | Press **Keep this one…** on the ~/.claude/skills copy | Both dup-skill folders are still on disk |
| 4 | Press **Apply** in the tray | **Undo** shows; the change is recorded as verified; the ~/.claude/skills copy is still there; the ~/.cursor/skills copy is gone |
| 5 | Press **Undo** | The change is recorded as undone; both SKILL.md files are byte for byte as before; the restored folder holds only SKILL.md |

</details>
<details>
<summary>O9. The skill's Details in the Library count the same copies the Overview card counts</summary>

**Why:** two pages would give different numbers for the same skill<br>
**Test:** `test_numbers.py::test_the_library_counts_the_copies_the_overview_counts`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the medium sample with dup-skill in ~/.claude/skills and ~/.cursor/skills | — |
| 2 | Open the Overview; press **Keep one…** on the dup-skill card | The card says "Two copies" |
| 3 | Open the Library's map with dup-skill picked | Details say "Cursor loads it twice" |

</details>

</details>

<details>
<summary><b>Opening the page</b> · 1</summary>

<details>
<summary>O10. The page opens on the sample with all three clients</summary>

**Why:** the page would not open, or would not show the clients<br>
**Test:** `test_flows.py::test_the_page_opens_on_the_sample`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the page | The title is "Overview · Kitden"; Claude Code, Codex and Cursor are shown; the server says it runs the demo |

</details>

</details>

<details>
<summary><b>Notes</b> · 3</summary>

<details>
<summary>O14. A note opens the card it is about</summary>

**Why:** the note would open another skill of the same name<br>
**Test:** `test_library_links.py::test_a_note_opens_the_card_it_is_about`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: brainstorming in superpowers and in pr-review; superpowers' planning in a folder alias-folder; pr-review's folder planning holds different-skill; an older superpowers with old-skill; Claude Code's settings cannot be read | — |
| 2 | Press **Show N notes**, open the folded rows, press the note on brainstorming | The Library's map; superpowers' brainstorming is selected; its Details open first; the address names it |
| 3 | Reload | The same |
| 4 | Do the same with the notes on planning and different-skill | superpowers' alias-folder; pr-review's planning |

</details>
<details>
<summary>O15. A note on an older version's skill opens its plugin</summary>

**Why:** the note would open another item, or nothing<br>
**Test:** `test_library_links.py::test_a_note_on_a_second_version_opens_its_plugin`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: as O14 | — |
| 2 | Press the note on old-skill | The Library's map; superpowers is selected; its Details open; the address names it |
| 3 | Reload | The same |

</details>
<details>
<summary>O16. The note on the Claude account opens Claude Code</summary>

**Why:** the person would not learn where the account's plugins are kept<br>
**Test:** `test_library_links.py::test_the_account_note_opens_claude_codes_card`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the Overview; press **Show N notes**, then the note on Claude account plugins and connectors | The Library's map; Claude Code's Details open; "From your Claude account" is in sight, with that line under it |
| 2 | Do the same in a window 500 px high | The same: the Details have scrolled to it |
| 3 | Reload | Claude Code's Details open |
| 4 | Close them; do step 1 again in a window 390 px wide | Claude Code's Details open as the drawer; "From your Claude account" is in sight |

</details>

</details>

<details>
<summary><b>No test yet</b> · 3</summary>

- **Can improve**: the "servers can move" card and **Open in Gateway**
- **Connect** on a card for a client the gateway does not reach
- **Your setup** map: pointing at a card shows it there

</details>

## Every page

15 cases with a test · 2 with no test yet.

<details>
<summary><b>One state on every tab</b> · 3</summary>

<details>
<summary>E1. A change waiting in the tray is marked on the Library's map card and on the Gateway's row and card</summary>

**Why:** A person would not see which items a pending change touches when they switch between tabs, or between the Gateway's list and map.<br>
**Test:** `test_one_state.py::test_a_waiting_change_is_marked_on_every_row_and_card`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: Codex's browser plugin is off in atlas's config; website's settings set the skill list share to 1.5%; atlas's local settings set release-notes to Name only | — |
| 2 | In the Library, open **demo-market**, superpowers' Details, click **Turn off for all projects…** | The tray mentions "superpowers" |
| 3 | Look at the superpowers card on the Library's map | It says "in preview" |
| 4 | Click **Cancel** in the tray; on the Gateway list open files' Details and click the delete_file tool switch | The tray mentions "delete_file" |
| 5 | Press Escape; then show the Gateway as a map | The files row says "in preview"; the files card on the map says "in preview" |

</details>
<details>
<summary>E2. A switch, an add and a move are marked as in preview</summary>

**Why:** A person would not see that an add or a move is still waiting.<br>
**Test:** `test_one_state.py::test_a_switch_an_add_and_a_move_are_marked`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: Codex's browser plugin is off in atlas's config; website's settings set the skill list share to 1.5%; atlas's local settings set release-notes to Name only | — |
| 2 | In the Library, open **demo-market**, superpowers' Details, click **Turn off for all projects…** | The tray mentions "superpowers" |
| 3 | Look at the superpowers card on the Library's map | It says "in preview" |
| 4 | Click **Cancel**; open brandkit's Details, click **Add to Codex…**, tick **Codex** | The tray mentions "brandkit"; the brandkit card on the map says "Preview · Codex" |
| 5 | Open **Context** and click the **Codex** card | **Codex** is pressed; the page says "Added · in preview" |
| 6 | Click **Cancel**; on the Gateway list click **Move in…** on the analytics row, then press Escape | The tray mentions "analytics"; the analytics row says "in preview" |

</details>
<details>
<summary>E3. Where a client has no switch, the page says so there</summary>

**Why:** A person would look for a switch that does not exist and not learn why.<br>
**Test:** `test_same_actions.py::test_where_a_client_has_no_switch_the_page_says_so_there`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: Codex's code-review skill is off; atlas's local settings turn superpowers off | — |
| 2 | Open **Context**, click the **Cursor** card, then the ui-polish pill | Details say "Cursor has no switch to turn off one skill." and "disable-model-invocation: true" |
| 3 | Press Escape; open the Library's map with the PreToolUse: Bash hook picked | Details say "Kitden only shows hooks" |
| 4 | Press Escape; on the Gateway list click the github row | Details say "Kitden has no switch to turn it off in Claude Code" |

</details>

</details>

<details>
<summary><b>Page change motion</b> · 3</summary>

<details>
<summary>E4. Going from Gateway to Context fades the old page at its own width</summary>

**Why:** the old page would stretch or squeeze while it fades, which looks broken<br>
**Test:** `test_page_change.py::test_gateway_to_context_keeps_the_old_page_at_its_own_width`<br>
**Browsers:** skipped where the browser has no view transitions

| # | Step | Expect |
|---|---|---|
| 1 | Setup: a window 1600 by 900, motion on | — |
| 2 | Open the Gateway | — |
| 3 | Go to Context | The old page fades out as a picture; the Gateway is more than 100 px wider than Context; the fading picture is as wide as the Gateway was, within 1 px |

</details>
<details>
<summary>E5. Going from Context to Gateway fades the old page at its own width</summary>

**Why:** the old page would stretch or squeeze while it fades, which looks broken<br>
**Test:** `test_page_change.py::test_context_to_gateway_keeps_the_old_page_at_its_own_width`<br>
**Browsers:** skipped where the browser has no view transitions

| # | Step | Expect |
|---|---|---|
| 1 | Setup: a window 1600 by 900, motion on | — |
| 2 | Open Context | — |
| 3 | Go to the Gateway | The old page fades out as a picture; Context is more than 100 px narrower than the Gateway; the fading picture is as wide as Context was, within 1 px |

</details>
<details>
<summary>E6. With reduced motion a page change shows the new page at once</summary>

**Why:** a person who asked for less motion would still get fading pages<br>
**Test:** `test_page_change.py::test_with_reduced_motion_a_page_change_draws_the_new_page_at_once`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: a window 1600 by 900, reduced motion | — |
| 2 | Open the Gateway, then go to Context | No fading picture of the old page; the heading reads "Do your skills fit?" |
| 3 | Close the tab | The page had no errors |

</details>

</details>

<details>
<summary><b>The search box</b> · 4</summary>

<details>
<summary>E7. Typing a server name in the search box on the Overview goes to the Gateway</summary>

**Why:** a search for a server from the Overview would land on a page that has no servers<br>
**Test:** `test_worst_first.py::test_one_search_box_finds_a_server_from_the_overview`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the medium sample with dup-a, dup-b, dup-c and dup-d in ~/.claude/skills and ~/.cursor/skills | — |
| 2 | Open the Overview | The search box **Search skills, plugins, servers and tools** is shown |
| 3 | Type github in the search box | The page goes to the Gateway; the search box keeps focus |

</details>
<details>
<summary>E8. The magnifier and the "/" sit 10 px inside the search box</summary>

**Why:** the top bar would look crooked<br>
**Test:** `test_top_bar.py::test_the_magnifier_and_slash_sit_ten_pixels_inside_the_box`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the page | The magnifier is 10 px from the box's left edge and "/" 10 px from its right edge, within 0.5 px; the project switch lines up with the box, within 1 px |

</details>
<details>
<summary>E9. While a search shows its count, the "/" keeps its room</summary>

**Why:** the count would push the "/" against the box's edge<br>
**Test:** `test_top_bar.py::test_the_chip_and_slash_keep_their_room_while_a_search_counts`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the Gateway; type docs in the search box | The count chip shows a count; "/" is still 10 px from the box's right edge, within 0.5 px |

</details>
<details>
<summary>E10. At 800 px the search box keeps its room and the page does not scroll sideways</summary>

**Why:** in a narrow window the top bar would crowd and the page would scroll sideways<br>
**Test:** `test_top_bar.py::test_at_800_px_the_search_box_keeps_its_room_and_the_page_does_not_scroll_sideways`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: a window 800 by 900, reduced motion | — |
| 2 | Open the page | The magnifier and "/" are 10 px inside the box, within 0.5 px; the page does not scroll sideways |

</details>

</details>

<details>
<summary><b>The menu in a narrow window</b> · 2</summary>

<details>
<summary>E11. The highlight stays on the active link when the Overview count changes</summary>

**Why:** in a narrow window the highlight would point at the wrong page after the count changes<br>
**Test:** `test_rail_row.py::test_the_mark_stays_on_its_link_when_the_count_changes`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: a window 800 by 700, so the menu is a row of icons; open the Library; wait until the Overview count shows | — |
| 2 | Change the Overview count through a run of values (run three times: 3 then none; none, 9, 10; 10 then 9) | After each value the highlight sits on the Library link, within 0.5 px |

</details>
<details>
<summary>E12. With no count the menu icons are evenly spaced</summary>

**Why:** the icon row would look uneven in a narrow window<br>
**Test:** `test_rail_row.py::test_the_icons_are_spaced_evenly_with_no_count`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: a window 800 by 700, so the menu is a row of icons; open the Library; wait until the Overview count shows | — |
| 2 | Clear the Overview count | All menu links are the same width and the gaps between them are equal, within 0.5 px |

</details>

</details>

<details>
<summary><b>Browser Back</b> · 1</summary>

<details>
<summary>E13. Back to the first page opens the Overview</summary>

**Why:** the browser's Back would leave the person on a blank or wrong page<br>
**Test:** `test_back.py::test_back_to_the_first_page_opens_the_overview`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the page | The heading is "Overview" |
| 2 | Click **Library** in the menu | The heading is "Library" |
| 3 | Press the browser's Back | The heading is "Overview"; the Overview link is marked as the current page |

</details>

</details>

<details>
<summary><b>Presses are not lost</b> · 2</summary>

<details>
<summary>E14. Data that comes while the mouse button is down waits for the click</summary>

**Why:** the page would put a new button in place of the pressed one, and the press would do nothing<br>
**Test:** `test_press.py::test_a_read_that_ends_during_a_press_draws_after_the_click`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the Library's map and pick the project atlas, with one read held: the Library's rows, the map or the Overview (one run each) | — |
| 2 | Hold the mouse button down on **+ Add** and let the read end | The button is still the same one |
| 3 | Release the mouse button | The Add a plugin or skill panel opens; then the page draws with the new data |

</details>
<details>
<summary>E15. A page change runs only as long as something moves</summary>

**Why:** while it runs, the browser gives the page no press<br>
**Test:** `test_press.py::test_a_page_change_runs_only_what_moves`<br>
**Browsers:** skipped where the browser has no view transitions

| # | Step | Expect |
|---|---|---|
| 1 | Go from the Overview to the Gateway, the Library or Context (one run each) | The old page fades; the rail and the top bar run no animation of their own |

</details>

</details>

<details>
<summary><b>No test yet</b> · 2</summary>

- The Project menu: worktrees under their checkout, gone folders left out, **Other folders**
- **Clients**: turn a client off and on

</details>

## Library

79 cases with a test · 6 with no test yet.

<details>
<summary><b>Skills and groups</b> · 3</summary>

<details>
<summary>L1. A plugin's Details say what it takes and open its group on Context</summary>

**Why:** A person would not know how much of the skill list a plugin takes, or could not jump between the Library and Context.<br>
**Test:** `test_context_groups.py::test_the_library_says_what_a_plugin_takes_and_opens_its_group`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context; then the Library's map with superpowers picked | Details show "superpowers" and "In Claude Code's skill list: 2 skills · " |
| 2 | Press **Show in Context** | Context opens; the superpowers group is open and its toggle has focus |
| 3 | Press the group's name (**superpowers: Details in the Library**) | The Library's map opens; the superpowers card is selected; Details show "superpowers" |

</details>
<details>
<summary>L2. A plugin's skill in the Library says what it sends and opens its group on Context</summary>

**Why:** A person would not see a plugin skill's share of the skill list, or could not find it on Context.<br>
**Test:** `test_context_groups.py::test_a_plugins_skill_in_the_library_says_what_it_takes_and_opens_its_group`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context; then the Library's map with superpowers' brainstorming picked | Details show "brainstorming" and "Sends its description (N characters) in Claude Code's skill list." |
| 2 | Press **Show in Context** | Context opens; the superpowers group's toggle has focus |

</details>
<details>
<summary>L3. Removing the outer skill names the inner one, and Undo brings both back</summary>

**Why:** A person would delete a nested skill without being told, or Undo would not bring it back.<br>
**Test:** `test_codex_nested.py::test_removing_the_outer_skill_names_the_inner_one_and_undo_brings_both_back`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: a newer Codex chat only; skill qdrant with hybrid-search inside its folder | — |
| 2 | Open the Library's map and **Your skills**; turn the page | hybrid-search is on the first page, qdrant on the second |
| 3 | In qdrant's Details press **Remove from Codex** | The Changes tray says "Remove qdrant from" |
| 4 | Press **Show changes** | Details say "This also removes hybrid-search, which is inside this folder." |
| 5 | Press **Apply**; look at both pages | The qdrant folder is gone; the qdrant and hybrid-search cards are gone |
| 6 | Press **Undo**; look at both pages | The change is "undone"; hybrid-search's file is back; both cards are back |

</details>

</details>

<details>
<summary><b>Copies of a skill</b> · 7</summary>

<details>
<summary>L4. Keep this one is not offered where Codex's config names a copy</summary>

**Why:** Keeping one copy would break a project's Codex setting that points at the other copy.<br>
**Test:** `test_last_tails.py::test_keep_is_not_offered_where_a_codex_skills_config_names_a_copy`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: cxproj and cxplain in both Codex skill folders; atlas's Codex config names cxproj's first copy | — |
| 2 | Press Escape; open the Library's map with cxproj picked | Details show "cxproj"; **Copies in Codex** lists 2 copies; no **Keep this one…** button |
| 3 | Press Escape; open the Library's map with cxplain picked | Details show "cxplain"; **Copies in Codex** lists 2 copies; 2 **Keep this one…** buttons |

</details>
<details>
<summary>L5. A plugin's copy offers no Keep this one</summary>

**Why:** Keeping the plugin's copy would delete the user's folder that other projects still need.<br>
**Test:** `test_keep_plain.py::test_a_plugins_copy_offers_no_keep`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: brainstorming in Claude Code's and Cursor's skill folders beside superpowers' copy; px in ~/.agents/skills and in atlas's own skills | — |
| 2 | Open the Library's map with brainstorming picked | **Copies in Cursor** has one **Keep this one…**; **Copies in Claude Code** lists 2 copies, says "a plugin's" and has no **Keep this one…** |

</details>
<details>
<summary>L6. A project's copy offers no Keep this one</summary>

**Why:** Keeping atlas's copy would delete the user's copy that other projects still need.<br>
**Test:** `test_keep_plain.py::test_a_projects_copy_offers_no_keep`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: brainstorming in Claude Code's and Cursor's skill folders beside superpowers' copy; px in ~/.agents/skills and in atlas's own skills | — |
| 2 | Open the Library's map with atlas and px picked | **Copies in Codex** lists 2 copies; no **Keep this one…** |

</details>
<details>
<summary>L7. Remove names the projects left without the skill</summary>

**Why:** The preview would say the skill still loads, while a project is left with none.<br>
**Test:** `test_keep_plain.py::test_remove_names_the_projects_left_without_the_skill`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: brainstorming in Claude Code's and Cursor's skill folders beside superpowers' copy; px in ~/.agents/skills and in atlas's own skills | — |
| 2 | Open the Library's map with brainstorming picked | — |
| 3 | Press **More** in Details, then **Remove from Claude Code…** | The Changes tray says "Remove brainstorming from Claude Code" and "Claude Code: None in website."; it does not say "Claude Code: Loads once" |
| 4 | Press **Show changes** | The **Review change** panel says "Claude Code still loads another copy of brainstorming, but none in website." |

</details>
<details>
<summary>L8. A project's copy is named as that project's, with a line on where to remove it</summary>

**Why:** A person would see a project's copy called Codex's own, with no hint how to remove the shared copy.<br>
**Test:** `test_keep_plain.py::test_a_projects_copy_is_named_as_that_projects_with_a_line_where_to_remove`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: brainstorming in Claude Code's and Cursor's skill folders beside superpowers' copy; px in ~/.agents/skills and in atlas's own skills | — |
| 2 | Open the Library's map with atlas and px picked | **Copies in Codex** says "atlas's own"; Details say "To remove the copy all projects load, pick All projects." and "Codex loads a copy from atlas." |

</details>
<details>
<summary>L9. Remove names the project that keeps its own copy</summary>

**Why:** The preview would say the skill is removed everywhere, while a project still loads its own copy.<br>
**Test:** `test_keep_plain.py::test_remove_names_the_project_that_keeps_its_own_copy`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: brainstorming in Claude Code's and Cursor's skill folders beside superpowers' copy; px in ~/.agents/skills and in atlas's own skills | — |
| 2 | Open the Library's map with px picked; press **Remove from Codex…** | The Changes tray says "Remove px from Codex and Cursor for all projects" and "Codex and Cursor: Removed, except in atlas." |
| 3 | Press **Show changes** | The **Review change** panel says "Codex still loads another copy of px in atlas." and "Cursor still loads another copy of px in atlas." |
| 4 | Press **Apply** | The tray says "Removed px from Codex and Cursor for all projects"; ~/.agents/skills/px is gone; atlas's own px is still there |

</details>
<details>
<summary>L10. A review opened while Kitden reads Context again stays open</summary>

**Why:** The review a person just opened would be covered by Details a moment later.<br>
**Test:** `test_keep_plain.py::test_a_review_opened_while_details_read_again_stays`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: brainstorming in Claude Code's and Cursor's skill folders beside superpowers' copy; px in ~/.agents/skills and in atlas's own skills | — |
| 2 | Open the Library's map with px picked | **Remove from Codex…** shows in Details |
| 3 | Setup: hold back the page's Context reads; press **Remove from Codex…** | The page starts a Context read; the Changes tray says "Codex and Cursor: Removed, except in atlas." |
| 4 | Press **Show changes** | The **Review change** panel says "Codex still loads another copy of px in atlas." |
| 5 | Setup: let the held reads go and wait until the page has drawn | The **Review change** panel still says "Codex still loads another copy of px in atlas." |

</details>

</details>

<details>
<summary><b>The map's stacks</b> · 4</summary>

<details>
<summary>L11. Selecting a client lights only its own skills on a stack that mixes two clients</summary>

**Why:** A person who picks a client on the map would see the wrong skills lit, or the stack would jump, and could not tell which skills that client loads.<br>
**Test:** `test_map_stacks.py::test_a_selected_client_lights_only_its_own_skills_on_a_stack_that_mixes_two`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: add 7 Codex skills (aa-codex, ab-codex, ac-codex, ba-codex, bb-codex, mn-codex, yy-codex) and 4 Claude Code skills (ad-claude, bc-claude, mm-claude, zz-claude) beside the sample's own | — |
| 2 | Open **Library** on the map and wait until the **Your skills** stack stands still | The **Your skills** stack shows; Claude Code and Codex each load some skills the other does not |
| 3 | Look at the stack with nothing selected | No card is dim; every card has the same edge colour |
| 4 | Click the **Claude Code** block, let it go (pointer on empty map, Escape), click **Codex**, let it go, then click **Claude Code** again | After each click: that client is selected; the stack is lit; its badge says "N of M" (the client's skills of all in the group); the front three cards are the client's first skills and are lit, the cards behind are other skills and dim; only lit cards have the accent edge; the stack keeps its place and size; its label says "N of M linked: <client's first skill>, " |
| 5 | Move the pointer to empty map and press Escape | Claude Code is no longer selected; the badge is back to what it was; the stack looks as before (no dim card, one edge colour, same label) |

</details>
<details>
<summary>L12. Pointing at a client lights its skills on the stack until the pointer leaves</summary>

**Why:** Hovering a client would not preview which skills it loads, or the stack would stay lit after the pointer leaves.<br>
**Test:** `test_map_stacks.py::test_pointing_at_a_client_does_the_same_until_the_pointer_leaves_it`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: add 7 Codex skills and 4 Claude Code skills beside the sample's own (as in the case above) | — |
| 2 | Open **Library** on the map and wait until the **Your skills** stack stands still | The **Your skills** stack shows; Claude Code and Codex each load some skills the other does not |
| 3 | Look at the stack with nothing pointed at | No card is dim; every card has the same edge colour |
| 4 | Point at the **Codex** block, then at the **Claude Code** block | After each: the stack is lit; badge "N of M" counts the client's skills; the client's first three skills are in front and lit, others behind and dim; only lit cards have the accent edge; the stack keeps its place and size |
| 5 | Point at the **Library** heading | The badge is back to what it was; the stack looks as before (no dim card, one edge colour, same label) |

</details>
<details>
<summary>L13. A selection on the second page keeps the page and lights both side stacks apart</summary>

**Why:** Picking a client while paging through skills would turn the page back or mark the wrong cards on either side.<br>
**Test:** `test_map_stacks.py::test_a_selection_keeps_the_page_and_tells_the_stacks_beside_it_apart`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: add 7 Codex skills and 4 Claude Code skills beside the sample's own | — |
| 2 | Open **Library** on the map and wait until the **Your skills** stack stands still | The **Your skills** stack shows; Claude Code and Codex each load some skills the other does not |
| 3 | Click the **Your skills** stack to open it, then click the stack after the shown cards to turn to the second page | The stack before the shown cards is visible; the stack after them stands still |
| 4 | Click the **Claude Code** block; then let it go (pointer on empty map, Escape) and click the **Codex** block | For each: the group has more than 12 skills; of the five cards shown (6th to 10th), only the client's own are lit; the stack before (first five) and the stack after (11th on) each hold some of the client's skills and some not; each of the two stacks is lit, its badge counts the client's skills in it, the client's cards are in front and lit, others behind and dim, accent edge on lit cards only; both stacks keep their place (the page did not turn) |

</details>
<details>
<summary>L14. A stack with none of the selected client's items dims as a whole and keeps its cards</summary>

**Why:** A group that a client does not use at all would look as if the client uses it, or would shuffle its cards for nothing.<br>
**Test:** `test_map_stacks.py::test_a_stack_with_none_of_the_clients_cards_dims_whole_and_keeps_its_front`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: add 7 Codex skills and 4 Claude Code skills beside the sample's own | — |
| 2 | Open **Library** on the map and wait until the **Your skills** stack stands still | The **Your skills** stack shows; Claude Code and Codex each load some skills the other does not |
| 3 | Look at the **demo-market** marketplace stack (plugins of Claude Code only) | No card is dim; every card has the same edge colour |
| 4 | Click the **Codex** block | The **Your skills** stack is lit; the demo-market stack is not lit; the whole demo-market stack is dimmed (opacity 0.4, saturate 0.6); its cards are the same as before, none dim one by one, one edge colour |

</details>

</details>

<details>
<summary><b>Details and switches</b> · 6</summary>

<details>
<summary>L15. Library Details say nothing of a skill list Kitden cannot read, and say what the last chat sent</summary>

**Why:** The Library would claim facts about Cursor's skill list that Kitden cannot see, or disagree with Context about a project's list.<br>
**Test:** `test_one_state.py::test_library_details_say_nothing_of_a_list_context_cannot_read`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: Codex's browser plugin is off in atlas's config; website's settings set the skill list share to 1.5%; atlas's local settings set release-notes to Name only | — |
| 2 | Open **Context** | The **Skill list limit** handle shows |
| 3 | In the Library, open the Details of ui-polish (a Cursor skill) | Details show "ui-polish"; they do not mention a "skill list" |
| 4 | Open **Context** for the project website (no chat of its own) | The page says "Last chat · Oct 1 · in atlas" |
| 5 | In the Library for website, open brandkit's Details | Details show "brandkit" and "Shows only its name in Claude Code's skill list." |

</details>
<details>
<summary>L16. A plugin's skill list line in the Library is the same as its group line on Context</summary>

**Why:** The Library and Context would give different sizes for the same plugin or skill, and a person would not know which to trust.<br>
**Test:** `test_one_state.py::test_a_plugins_line_in_the_library_is_its_group_line_on_context`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: same sample changes as the case above | — |
| 2 | Open **Context** and read the superpowers group's line | The **Skill list limit** handle shows; the line starts with "2 skills" |
| 3 | Open superpowers' Details in the Library | Details say "In Claude Code's skill list: <the same line>." |
| 4 | Open the Details of superpowers' brainstorming in the Library | Details say "Sends its description (186 characters)" |

</details>
<details>
<summary>L17. The Library's skill list line follows an Apply and an Undo</summary>

**Why:** After turning a plugin off or undoing it, the Library would still show the old state.<br>
**Test:** `test_one_state.py::test_the_library_line_follows_an_apply`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: same sample changes as the case above | — |
| 2 | Open **Context** | The **Skill list limit** handle shows |
| 3 | In the Library, open **demo-market**, superpowers' Details, click **Turn off for all projects…**, then **Apply** in the tray | **Undo** shows |
| 4 | Open superpowers' Details in the Library | Details say "In Claude Code's skill list: Off" |
| 5 | Click **Undo**, then open superpowers' Details again | The change is recorded as undone; Details say "In Claude Code's skill list: 2 skills"; no "Off" |

</details>
<details>
<summary>L18. In a project view a plugin set by that project's Codex settings gets Codex's own switch</summary>

**Why:** A person could not turn a plugin back on in the project whose own settings turned it off.<br>
**Test:** `test_one_state.py::test_a_project_view_offers_codexs_own_switch_for_a_plugin_its_settings_set`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: Codex's browser plugin is off in atlas's config (and the other sample changes as above) | — |
| 2 | In the Library for project atlas, open browser's Details | **Turn on in this project…** shows; Details say "Codex's setting for this comes from atlas's shared settings."; no "None yet" |

</details>
<details>
<summary>L19. A skill set to Name only in a project's local file shows Name only in the Library</summary>

**Why:** The Library would show a skill as On in a project where it only sends its name.<br>
**Test:** `test_one_state.py::test_a_skill_set_to_name_only_in_a_projects_local_file_says_so_in_the_library`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: atlas's local settings set release-notes to Name only (and the other sample changes as above) | — |
| 2 | In the Library for project atlas, open release-notes' Details | Details say "Name only in Claude Code" |

</details>
<details>
<summary>L20. A skill turned off in the Library can be turned back on there</summary>

**Why:** After turning a skill off, a person could not turn it on again from the same place, or the settings file would keep a leftover entry.<br>
**Test:** `test_same_actions.py::test_a_skill_turned_off_in_the_library_turns_on_and_takes_name_only_there`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: Codex's code-review skill is off in config.toml; atlas's local settings turn superpowers off | — |
| 2 | Open **Context**, then brandkit's Details in the Library | The **Skill list limit** handle shows; the "Claude Code · all projects" switch has **On**, **Name only**, **Off** |
| 3 | Click **Off**, then **Apply** | 1 change is recorded; **Undo** shows in the tray |
| 4 | Open brandkit's Details again | **Off** is pressed; Details say "Off in Claude Code" |
| 5 | Click **On**, then **Apply** | 2 changes are recorded; **Undo** shows; Claude Code's settings.json no longer mentions brandkit |

</details>

</details>

<details>
<summary><b>Plugins</b> · 2</summary>

<details>
<summary>L21. The Library groups Claude account plugins and turns one off with Apply and Undo</summary>

**Why:** A person could not see or turn off plugins that the Claude app adds from their account.<br>
**Test:** `test_account_plugins.py::test_the_library_groups_them_and_turns_one_off_with_undo`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: copy a made-up Claude app folder (with the garden plugin) into the sample, and a newest chat where the Claude app listed garden:rivals | Claude Code's settings have no garden@inline entry |
| 2 | Open **Library**, open **From your Claude account**, click garden | Details say "From your Claude account", "The Claude app adds it from your Claude account." and "2 skills · 1 agent · 1 MCP server" |
| 3 | Click **Turn off for all projects…**, then **Apply** | **Undo** shows; settings set garden@inline to false |
| 4 | Click **Undo** | The change is recorded as undone; settings have no garden@inline entry |

</details>
<details>
<summary>L22. A plugin removed from Claude Code is gone from its settings</summary>

**Why:** Removing a plugin would leave its entry in Claude Code's settings.<br>
**Test:** `test_plugins.py::test_a_sample_plugin_removed_from_claude_code_is_gone_from_its_settings`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Check Claude Code's settings | pr-review@demo-market is there and off |
| 2 | In the Library open **demo-market**, pr-review's Details, click **More**, **Remove from Claude Code…**, then **Apply** | **Undo** shows; pr-review@demo-market is gone from enabledPlugins |

</details>

</details>

<details>
<summary><b>Details after a rescan</b> · 7</summary>

<details>
<summary>L23. A copy moved out on disk drops from the open Details, which stay on the skill</summary>

**Why:** open Details would show a copy that no longer exists and offer to keep it<br>
**Test:** `test_live_details.py::test_a_copy_moved_out_leaves_open_details`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the medium sample with the skill duo in ~/.claude/skills and ~/.cursor/skills | — |
| 2 | Open the Library's map with duo picked | **Copies in Cursor** lists .claude/skills; there is at least one **Keep this one…** button |
| 3 | Setup: duo's folder is moved out of ~/.claude/skills | The Details no longer mention .claude/skills; no **Keep this one…** button; the heading duo is still shown |

</details>
<details>
<summary>L24. Details of a skill that is gone from every folder close</summary>

**Why:** the page would keep showing Details of a skill that no longer exists<br>
**Test:** `test_live_details.py::test_details_of_a_thing_that_is_gone_close`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the medium sample with the skill duo in ~/.claude/skills and ~/.cursor/skills | — |
| 2 | Open the Library's map with duo picked | **Copies in Cursor** lists .claude/skills |
| 3 | Setup: duo's folder is moved out of both skill folders | The Details panel closes |

</details>
<details>
<summary>L25. A redraw of open Details keeps the focused button and the scroll place</summary>

**Why:** a keyboard user would lose their place each time the page rescans in the background<br>
**Test:** `test_live_details.py::test_a_redraw_keeps_focus_and_scroll`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the medium sample with the skill duo in ~/.claude/skills and ~/.cursor/skills; a window 1280 by 420 | — |
| 2 | Open the Library's map with duo picked | **Copies in Cursor** lists .claude/skills |
| 3 | Focus the first **Keep this one…** button; scroll the Details panel 200 px down | The panel has scrolled down |
| 4 | Setup: a new skill "other" is written to ~/.claude/skills; wait until the page rescans and draws the Details again | The panel is at the same scroll place; the same button has focus |

</details>
<details>
<summary>L26. A change waiting in preview stays in preview after a redraw</summary>

**Why:** a background rescan could drop or double a change the person already put in the tray<br>
**Test:** `test_live_details.py::test_a_change_in_preview_stays`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the medium sample with the skill duo in ~/.claude/skills and ~/.cursor/skills | — |
| 2 | Open the Library's map with duo picked | **Copies in Cursor** lists .claude/skills |
| 3 | Press **Keep this one…** | The tray mentions duo |
| 4 | Setup: a new skill "other" is written to ~/.claude/skills; wait until the page draws the Details again | **Copies in Cursor** has exactly one **In preview** button; the tray text is the same as before |

</details>
<details>
<summary>L27. An open More and an open Technical details stay open after a redraw</summary>

**Why:** what the person opened would snap shut on every background rescan<br>
**Test:** `test_live_details.py::test_more_and_a_fold_stay_open`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the medium sample with the skill duo in ~/.claude/skills and ~/.cursor/skills | — |
| 2 | Open the Library's map with duo picked | **Copies in Cursor** lists .claude/skills |
| 3 | Press **More**; open **Technical details** | — |
| 4 | Setup: a new skill "other" is written to ~/.claude/skills; wait until the page draws the Details again | **More** is still open; **Technical details** is still open |

</details>
<details>
<summary>L28. A step in Details is not redrawn by a rescan, and Back shows the new state</summary>

**Why:** a rescan would throw the person out of a step they are filling in, or Back would show old facts<br>
**Test:** `test_live_details.py::test_a_step_waits_and_the_card_is_drawn_again_after_back`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the medium sample with the skill duo in ~/.claude/skills and ~/.cursor/skills | — |
| 2 | Open the Library's map with duo picked | **Copies in Cursor** lists .claude/skills |
| 3 | Press **Turn off in some projects…** | **Back** shows |
| 4 | Setup: duo's folder is moved out of ~/.claude/skills; wait 5 seconds | The step is not drawn again |
| 5 | Press **Back** | The Details no longer mention .claude/skills; no **Keep this one…** button |

</details>
<details>
<summary>L32. Details opened while an Undo ends show what the Undo brought back</summary>

**Why:** Details whose content still waited under the loading bars when the Undo's reads came in kept the old state ("Off") until the next rescan<br>
**Test:** `test_one_state.py::test_details_opened_as_an_undo_ends_show_its_result`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: same sample changes as L17; the page opened with `?slow=10`, so the loading bars stay 1.6 s | — |
| 2 | In the Library, turn superpowers off for all projects, then **Apply** in the tray | **Undo** shows |
| 3 | Close the Details, click **Undo**, and at once open superpowers' Details in the Library | Details say "In Claude Code's skill list: 2 skills" |

</details>

</details>

<details>
<summary><b>Keyboard focus</b> · 1</summary>

<details>
<summary>L30. Esc gives focus back to the card</summary>

**Why:** after closing Details a keyboard user would start again from the top<br>
**Test:** `test_lighter_page.py::test_escape_gives_focus_back_to_the_card`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | On the Library's map open **demo-market**; press the superpowers card | Details open |
| 2 | Press Esc | Details close; focus is on that card |

</details>

</details>

<details>
<summary><b>The add panel</b> · 1</summary>

<details>
<summary>L126. The add panel has no Kit entry</summary>

**Why:** a Kit would open in two places<br>
**Test:** `test_kits.py::test_the_add_panel_has_no_kit_entry`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | On a home with GitHub (not the demo), Library → **+ Add** → **On this computer** | **Add a marketplace…** shows; no **Open a Kit…**, no **Open a Kit link…** and no file field |

</details>

</details>

<details>
<summary><b>A Kit from another home</b> · 1</summary>

These run on two sandbox homes made from the test fixtures, with an offline catalog: A shares, B
compares.

<details>
<summary>L48. A Kit shared in one home is all here in another, and both stay the same</summary>

**Why:** sharing or comparing could write to either setup<br>
**Test:** `test_kits.py::test_a_kit_shared_in_one_home_is_all_here_in_another_and_both_stay_the_same`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | In A, on the Kits page, a **New Kit** of review and the private skill; **Download** | "1 of 2 included"; the file is saved |
| 2 | In B, Kits on api → **Open a Kit…**; pick the file; Codex | One row, review, "Already here" |
| 3 | Compare both homes with before | Both are the same byte for byte; no address asked holds the private skill's name |

</details>

</details>

<details>
<summary><b>Add a Kit's skills</b> · 3</summary>

On the sample served as `kitden open` serves a home, with GitHub answering from a table at one commit (tidy, and fmt with a script and a SKILL.md longer than the page is given). The sample's broken Cursor file is in another project and does not stop an add. The Kit is compared with Codex in atlas, whose `.agents/skills` folder is there already.

<details>
<summary>L53. A failed second step is put back and said as the engine says</summary>

**Why:** the bar could claim a change it did not make, or hide that a step failed<br>
**Test:** `test_kits.py::test_a_failed_second_step_is_put_back_and_said_as_the_engine_says`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Pick, check and preview tidy and fmt; writing fmt fails; **Apply all** | The change is "restored" and its error ends with "The original settings were restored."; the bar says "Nothing was changed", "… did not go through." and "Kitden put the files back."; **Try again**; the home is as before |

</details>
<details>
<summary>L54. Undo keeps a newer edit of the added skill</summary>

**Why:** Undo could delete what the person wrote after the add<br>
**Test:** `test_kits.py::test_undo_keeps_a_newer_edit_of_the_added_skill`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Apply tidy and fmt; add a line to tidy's SKILL.md; **Undo all** | The toast says "Undo stopped: " and why; the edited file keeps the line |

</details>
<details>
<summary>L109. A Kit with files adds a skill, and Undo takes it away</summary>

**Why:** a skill from a Kit file could overwrite a person's own copy, go online, or stay after Undo<br>
**Test:** `test_kits.py::test_a_kit_with_files_adds_a_skill_and_undo_takes_it_away`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K71; name the Kit Team Kit and download it with files | — |
| 2 | In B, Kits on api → **Open a Kit…**; pick the file; Codex | The title is "Team Kit"; the private skill has a plus; lint is "Yours differs" with none |
| 3 | Pick the private skill; **Check selected sources** | One check, no GitHub notice or **Check**; the row says "Checked"; its **Details** say "Kit file" and show the text; no **Open on GitHub** |
| 4 | **Preview (1)**; **Apply** | The skill's files are in api's `.agents/skills`; compared again by itself, the private skill says "Same files" |
| 5 | In Changes, **Undo** | `.agents/skills` is as before, byte for byte |

</details>

</details>

<details>
<summary><b>Compare two clients</b> · 8</summary>

<details>
<summary>L113. Two clients pressed keep only what they do not have the same</summary>

**Why:** the map and the server could disagree on what differs, or the map could ask for it before a person wants it<br>
**Test:** `test_library_compare.py::test_two_presses_keep_what_the_two_clients_do_not_share`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open **Library** on the map; press **Claude Code** | No `/api/library-list?show=diff` request yet |
| 2 | Press **Codex** | Both selected; Details show "Claude Code ↔ Codex" with a count or "Nothing differs."; the address has `compare=claude_code,codex` |
| 3 | Open every stack and page of the map | The item cards are the ids `/api/library-list?show=diff&hidden=cursor` gives, less the "From your Claude account" rows; fewer than the whole map |
| 4 | Press Escape | Details close; no `compare=`; neither client selected; every card is back |
| 5 | Steps 1–4 for Claude Code and Cursor, then Codex and Cursor | The same, each with the other client hidden |

</details>
<details>
<summary>L114. The pair is kept by the keyboard, a reload and Back</summary>

**Why:** a person on the keyboard could not compare, or a reload or Back would lose the pair<br>
**Test:** `test_library_compare.py::test_the_pair_is_kept_by_keys_reload_and_back`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open **Library** on the map; Tab to **Claude Code**, Enter; Tab to **Codex**, Enter | Both selected; Details show "Claude Code ↔ Codex" and have focus |
| 2 | Reload | Both still selected; the address has `compare=claude_code,codex` |
| 3 | Open the Overview; go Back | The Library shows with both selected |
| 4 | Tab to a card; Enter | Its Details open; both clients stay selected; `compare=` stays |
| 5 | Escape | Details show the pair again; `compare=` stays |
| 6 | Escape | Details close; no client selected; no `compare=` |

</details>
<details>
<summary>L115. A card leaves once the two clients have it</summary>

**Why:** after an Apply the map would keep an item the two now have the same, or Undo would not bring it back<br>
**Test:** `test_library_compare.py::test_a_card_leaves_once_the_two_clients_have_it`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open **Library** on the map; press **Claude Code**, then **Codex** | Details show "Only in Claude Code" with a count |
| 2 | Drag the superpowers card onto **Codex**; press **Apply** | **Undo** shows; the superpowers card leaves; "Only in Claude Code" is one less; both clients stay selected |
| 3 | Press **Undo** in the toast | The superpowers card is back; the count is as in step 1 |

</details>
<details>
<summary>L123. Add a missing plugin from the comparison</summary>

**Why** A comparison should add only the chosen items to the right client.<br>
**Test:** `test_library_compare.py::test_mirror_previews_one_plugin_and_undo_restores_the_gap`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Compare Claude Code and Codex and hold the answer | Both names and the comparison status appear. Preview is absent |
| 1a | Release the answer. Press Enter on the plus for superpowers in Codex | The two cells show the same name and plugin icon with a check between them |
| 2 | Press Space, then **Select all** and **Clear selection** | Preview waits for a choice |
| 3 | Choose superpowers and press **Preview (1)** | One item is checked. Cursor has no group |
| 4 | Press **Back** and **Show changes** | The selected copy stays in preview and the review opens again |
| 5 | Press **Apply**, then **Undo** | The gap goes away, then comes back |

</details>
<details>
<summary>L116. A narrow window fills a gap from the pair</summary>

**Why:** under 1024 px a person could not reach the pair's gaps and add what is missing<br>
**Test:** `test_library_compare.py::test_a_narrow_window_fills_a_gap_from_the_pair`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Make the window 390 px wide (then 1023 px); open **Library** on the map; press **Claude Code** | It is selected; Details stay closed; focus stays on it |
| 2 | Press **Codex** | The pair's Details open as a drawer inside the window; the page does not scroll sideways; the address has `compare=claude_code,codex` |
| 3 | Press **Add brandkit to Codex**, then **Preview (1)** | The review shows; nothing is written |
| 4 | Press **Apply** | brandkit is in `~/.agents/skills`; the pair's Details are back; "Only in Claude Code" is one less |
| 5 | Press **Undo** | The skill is gone; the count is as before |
| 6 | Press **Close** | Details close; no client selected; no `compare=`; focus is on Codex |
| 7 | Open the address with `compare=claude_code,codex` and reload | Both selected; fewer cards than the whole map; Details stay closed |

</details>
<details>
<summary>L153. From 1024 px the pair floats beside the map</summary>

**Why:** Details could cover the map where there is room for both<br>
**Test:** `test_library_compare.py::test_from_1024_px_the_pair_floats_beside_the_map`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Make the window 1024 px wide; open **Library** on the map; press **Claude Code**, then **Codex** | The pair's Details float beside the map and are not a dialog |

</details>
<details>
<summary>L154. A pair in a project says what does not go into it</summary>

**Why:** a gap filled in a project would go into every project, or would have no plus and no reason<br>
**Test:** `test_library_compare.py::test_a_pair_in_a_project_says_what_does_not_go`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the Library map on atlas; press **Claude Code**, then **Codex** | Details say "Codex plugins are for all projects."; superpowers is counted and has no plus |
| 2 | Press **Add brandkit to Codex**, **Preview (1)**, then **Apply** | brandkit is in atlas's `.agents/skills`, not in `~/.agents/skills`; "Only in Claude Code" is one less |
| 3 | Press **Undo** | It is in neither; the count is as before |

</details>
<details>
<summary>L155. A narrow window keeps the keyboard on the pair</summary>

**Why:** a person on the keyboard could not open, leave or let go of a pair in a narrow window<br>
**Test:** `test_library_compare.py::test_a_narrow_window_keeps_the_keyboard_on_the_pair`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Make the window 1000 px wide; open **Library** on the map; press **Claude Code**; Tab to **Codex**; Enter | Both selected; the pair's Details open and have focus |
| 2 | In a new tab open the address with `compare=claude_code,codex`; Tab to a card; Enter | Its Details open |
| 3 | Press **Close** | The pair's Details show; both clients stay selected; `compare=` stays |
| 4 | In another new tab open the same address; Tab to a client; Escape | No client selected; no `compare=`; Details stay closed |

</details>

</details>

<details>
<summary><b>Filter by kind of work</b> · 7</summary>

<details>
<summary>L117. Each kind keeps its own skills on every page</summary>

**Why:** the map could miss a skill on a later page or ask the server again on every press.<br>
**Test:** `test_library_filter.py::test_a_kind_keeps_its_skills`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the Library on the medium and large samples with extra skills for all five kinds; press **Filter** in the search box | A row for each of the five kinds, in order, then **Other** under a line; each row is a name and its count from `/api/library-list`; no icons |
| 2 | Choose each row, check every page of every group, then press the chip's **Remove filter** | The funnel looks pressed, the chip names the kind, the address has `task=` and the cards match the kind's skills (no kind, for **Other**). After ×: no chip, no `task=`, focus on the funnel |
| 3 | Choose the first kind, open the menu and press its row again | The row is marked; the filter goes off and all items return. No filter press sends a request |

</details>
<details>
<summary>L118. The filter narrows a comparison and survives reload and Back</summary>

**Why:** the counts could include hidden cards or the filter could get lost.<br>
**Test:** `test_library_filter.py::test_a_filter_narrows_a_pair_and_stays_by_keys_and_reload`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Tab to **Filter**, Enter, arrow to **UI & design**, Enter | Focus is back on the funnel; the chip says **UI & design** |
| 2 | Use Tab and Enter to select **Claude Code** and **Cursor** | Only design skills that differ remain |
| 3 | By keys, choose **Docs** with Space | Both map and Details say "Nothing differs" |
| 4 | Choose **UI & design**, reload, then open Overview and go Back | The filter, the pair and the same cards remain; the funnel is described by the chip's name |
| 5 | Press Escape on the map, then Shift+Tab to the chip's **Remove filter** and press Enter | Escape clears the pair and keeps the filter. Enter clears the filter; focus is on the funnel |

</details>
<details>
<summary>L119. "/" and Escape in the search box with a kind on</summary>

**Why:** the chip and the funnel in the search box could take the search keys away.<br>
**Test:** `test_library_filter.py::test_the_search_keys_with_a_kind_on`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | On the map choose **UI & design**; hover **Filter**, move away, then Tab to it | The tip says "Filter"; the funnel is still described by the chip's name |
| 2 | Press "/" and type "ui" | The "/" hint is hidden; the search box has focus and the text; the address has `q=ui` and the filter stays |
| 3 | Open **Filter** and press Escape | The menu closes, focus is on the funnel, the text and the filter stay |
| 4 | Press Escape in the search box | The text and `q=` go; the filter stays |
| 5 | Open **Gateway**; press "/", type "e", press Escape | No funnel and the "/" hint shows; the box has focus, then `q=e`, then no text |

</details>
<details>
<summary>L120. The filter fits a narrow window</summary>

**Why:** the menu could open past the window's edge, or the chip could squeeze out the search text.<br>
**Test:** `test_library_filter.py::test_the_filter_in_a_narrow_window`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Library at 1000 and 800 px wide; open **Filter** | The funnel and its menu are inside the window |
| 2 | Choose **UI & design** | Only the design skills remain |
| 3 | Type "ui" in the search box | The text box is at least three letters wide; it, the chip and the funnel do not overlap; the search box is inside the window |

</details>
<details>
<summary>L121. Correct a skill's tasks from the map</summary>

**Why:** a correction could change the counts but leave the cards out of date.<br>
**Test:** `test_library_filter.py::test_a_correction_moves_a_skill_into_a_task`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Choose **UI & design** in **Filter**; open the menu again | Note each kind's count |
| 2 | Open ui-polish and press **Docs** in **Tasks** | Docs becomes selected |
| 3 | Close Details and open **Filter** | Docs has one more; the other counts are the same |
| 4 | Choose **Docs** | The map includes ui-polish |
| 5 | Open ui-polish and press **Use automatic** | Its card leaves, Details close, focus is on the funnel and only the original Docs skills remain; every count is as in step 1 |
| 6 | After steps 3 and 5 | The clients' files, the Changes list and the preview tray are the same as in step 1 |

</details>
<details>
<summary>L122. The funnel is the map's, and Add is an icon</summary>

**Why:** the filter could show where it does nothing, or the head's icon could lose its name.<br>
**Test:** `test_library_filter.py::test_the_funnel_is_the_maps_and_add_is_an_icon`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the Library map | No line under the title |
| 2 | Press **+ Add**, then Escape | An icon named "Add plugins, skills or servers from the catalogs", no words; the add panel opens, then closes |
| 3 | Open Gateway, Overview, Context and Changes | None of them has the funnel |

</details>
<details>
<summary>L124. The Library's head has only Add</summary>

**Why:** a Kit would be built in two places, or a switch would lead to a view that is gone<br>
**Test:** `test_library_filter.py::test_the_library_head_has_only_add`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the Library map | The head has **+ Add** only |
| 2 | Choose **Docs** in **Filter** | The same |

</details>

</details>

<details>
<summary><b>An item in the address</b> · 21</summary>

<details>
<summary>L129. Leaving the map leaves Context its client</summary>

**Why:** a visit to the map, or a client pressed there, would change the client Context shows<br>
**Test:** `test_library_address.py::test_leaving_the_map_leaves_context_its_client`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context; press **Cursor**; open **Library** in the rail; press **Codex** | The address names Codex |
| 2 | Open **Context** in the rail | **Cursor** is pressed; the address names Cursor, not Codex |
| 3 | Go Back | The Library's address names Codex |
| 4 | Go Back again | Context's address names Cursor; **Cursor** is pressed |
| 5 | In a new browser, `/api/library-map` fails from the start. Open Context on Codex, then **Library** in the rail | **Retry** shows; the address names no item |
| 6 | Let the read work; press **Retry**; open superpowers; press **Show in Context** | Context opens on **Claude Code**, the client the link names |

</details>
<details>
<summary>L130. A followed address stays as it is</summary>

**Why:** Back would write the old item, pair or project into another entry, or leave its Details open<br>
**Test:** `test_library_address.py::test_a_followed_address_stays_as_it_is`, `test_library_address.py::test_a_review_closed_in_a_narrow_window_leaves_the_client_its_name`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | On the map press **Claude Code**, then **Codex** | The pair's Details open; the address has `compare=` |
| 2 | Edit the address to atlas's map; its reads are held, then let go | Details close at once; the address is atlas's while the reads are held and after |
| 3 | Press **Codex**; edit the address to an old List address with superpowers picked, its reads held, then let go | The same, and the address has its new form, `sel=` only; then superpowers' Details open |
| 4 | Go Back twice, then Forward, each with Details open and the reads held | The same for each entry |
| 5 | Edit the address to `#library`, then `#library?task=code-review`; open a card; go Back, then Forward | Each address is as it was; no card is open |
| 6 | On a new page put a change in the tray; make the window 900 px wide; press **Codex**, **Show changes**, then **Close** | **Codex** stays selected; the address names it |

</details>
<details>
<summary>L131. A redraw of the map keeps the focus</summary>

**Why:** a person on the keyboard would lose their place after a rescan<br>
**Test:** `test_library_address.py::test_a_redraw_of_the_map_keeps_the_focus`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | On the map press **Rescan**; the map's read is held; put the focus on **Codex** | — |
| 2 | Let the read answer | The map draws again; **Codex** has the focus |

</details>
<details>
<summary>L132. An address opens an item inside a folded stack</summary>

**Why:** a copied link would open the plain map, or a card out of sight<br>
**Test:** `test_library_address.py::test_an_address_opens_an_item_inside_a_folded_stack`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | In a 1280×500 window open the map's address with `sel=skill:zz-last`, a skill on the last page of a folded stack | Its Details open; its card is selected and all in sight; the demo-market stack stays folded |
| 2 | Press **Close** | The card has the focus |

</details>
<details>
<summary>L133. A press is kept by reload and Back</summary>

**Why:** a reload or Back would lose the open item, or each press would add a step to Back<br>
**Test:** `test_library_address.py::test_a_press_is_kept_by_reload_and_back`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open demo-market; press superpowers, its skill brainstorming, then **Codex**; reload after each | The address names each one; the reload opens the same Details; no history entry is added |
| 2 | Open **Overview** in the rail; go Back | Codex's Details open |
| 3 | Open **Overview**, then **Library** in the rail | The map with no Details; the address names no item |

</details>
<details>
<summary>L134. A name with no item leaves the plain map</summary>

**Why:** an old link would leave a wrong name in the address, or keep other Details open<br>
**Test:** `test_library_address.py::test_a_name_with_no_item_leaves_the_plain_map`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the map's address with `sel=skill:gone` | The plain map; the address names no item |
| 2 | Follow `sel=skill:zz-last`, then `sel=skill:zy-0` | Each one's Details open and take the focus |
| 3 | Follow `sel=skill:gone` | Details close; the focus is not left in them |
| 4 | Follow `sel=skill:zz-last`; press **Close** | Its card has the focus |

</details>
<details>
<summary>L135. A pair or a filter in the address wins over an item</summary>

**Why:** two things would be open at once, and the address would say a third<br>
**Test:** `test_library_address.py::test_a_pair_or_a_filter_in_the_address_wins_over_an_item`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the map's address with `compare=claude_code,codex` and an item; reload | Both clients are selected; no Details; the address keeps the pair and names no item |
| 2 | The same with `task=code-review` | The filter's chip shows; no Details; the address keeps the task and names no item |

</details>
<details>
<summary>L136. Back to another project never shows the old Details</summary>

**Why:** a switch in the old Details would act on the wrong project<br>
**Test:** `test_library_address.py::test_back_to_another_project_never_shows_the_old_details`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Follow four addresses: atlas with superpowers, website with zy-0, atlas with zy-0, website with no item | Each opens its item, the last none |
| 2 | Go Back through them, the map's read held each time | Details close at once; once the read is in, the entry's item opens |
| 3 | Open **Commands…** in superpowers' Details; go Forward through them, the read held | The same; the last entry shows no Details and names no item |
| 4 | In a new tab open atlas with superpowers; let the map's read fail; follow website with zy-0 | **Retry** shows; no Details; the address still names zy-0 |
| 5 | Let the read work; press **Retry** | zy-0's Details open |

</details>
<details>
<summary>L137. A Rescan neither drops nor reopens Details</summary>

**Why:** a rescan would close what the person reads, or open what they closed<br>
**Test:** `test_library_address.py::test_a_rescan_neither_drops_nor_reopens_details`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Follow `sel=skill:zz-last`; press **Rescan** | Its Details and its name stay |
| 2 | Press **Rescan** with `/api/context` held; follow `sel=skill:zy-0`; let the read answer | zy-0's Details open and stay |
| 3 | Press **Close**, then **Rescan** | Details stay closed; the address names no item |
| 4 | In a new tab the map's read fails on **Rescan**; follow `sel=skill:zz-last` | No Details; the address still names zz-last |
| 5 | Let the read work; press **Rescan** | zz-last's Details open |

</details>
<details>
<summary>L138. An old List address opens the map</summary>

**Why:** a saved link to the old List would open an empty page, or Back would need two presses<br>
**Test:** `test_library_address.py::test_an_old_list_address_opens_the_map`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | From the Overview follow `view=list`, then with `q` and a project, `kind=skill`, `show=diff&attention=1`, and `#map?only=problems` | The map; the address keeps only `project` and `q` |
| 2 | Follow `view=list` with superpowers, then the same with `task=testing` | superpowers' Details open; no filter; the address names only superpowers |
| 3 | Follow `view=list` with a skill that is gone | The map with no Details; the address names no item |
| 4 | After the ones with `q` and a project, with superpowers and with the skill that is gone: reload; open the Overview, wait until Details are closed and go **Back** | The same; every address was written in place |
| 5 | Load the page at each of these addresses; for the same three reload and go **Back** too | The same |
| 6 | Load `view=list&sel=skill:zz-last` with the map's read held; reload; let the read answer | The address has its new form with the item all the time; then zz-last's Details open |

</details>
<details>
<summary>L160. An old address of an account plugin opens Claude Code</summary>

**Why:** what the Claude account keeps has no card, so the saved link would open nothing<br>
**Test:** `test_library_address.py::test_an_old_account_address_opens_claude_code`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Follow `view=list` with "Claude account plugins and connectors" | Claude Code's Details open; the address names Claude Code |

</details>
<details>
<summary>L139. An item in a narrow window</summary>

**Why:** on a phone the focus would be lost, or the page would scroll sideways<br>
**Test:** `test_library_address.py::test_an_item_in_a_narrow_window`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | In a 390×800 window follow `sel=skill:zz-last`, then `sel=skill:zy-0`; press **Close** | Each opens in the drawer; then zy-0's card has the focus |
| 2 | Look at the page's width | It does not scroll sideways |

</details>
<details>
<summary>L156. A client's link opens its Details in a narrow window</summary>

**Why:** a link to a client would show no Details on a small screen, or a press would open them over the map and no second client could be pressed<br>
**Test:** `test_library_address.py::test_a_client_link_opens_details_in_a_narrow_window`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | In a window 390 px wide, then one of 1023, follow `sel=client:codex`; press **Close** | Codex's Details open in the drawer; then its card has the focus and the address names no item |
| 2 | Press **Claude Code**; press **Codex**; press **Close** | No Details, the address names Claude Code; then the pair's Details; then `compare=` goes |
| 3 | Press **Claude Code**; reload; press Escape | Its Details open after the reload; then its card has the focus |
| 4 | Follow `compare=codex,cursor`; press **Cursor** | Both selected, no Details; then **Codex** alone, no Details |
| 5 | Follow `sel=client:codex`, then `sel=client:cursor`; go **Back**, then **Forward** | Each opens its own client |
| 6 | At 1024 px follow `sel=client:codex`; press **Codex** twice | Its Details stand beside the map; they close; they open there again |

</details>
<details>
<summary>L140. Details do not cover the item an address opens</summary>

**Why:** the card the link is about would sit under its own Details<br>
**Test:** `test_library_address.py::test_details_do_not_cover_the_item_an_address_opens`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | In a 1024×800 window follow the address of superpowers' skill brainstorming | Its Details open; the map scrolls until they do not cover the card |
| 2 | Press **Close** | The map is back at its left edge |

</details>
<details>
<summary>L141. See it on the map in Changes opens the Library's map</summary>

**Why:** the person would land on a list, not on the card<br>
**Test:** `test_library_address.py::test_see_it_on_the_map_from_changes`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Turn superpowers off for all projects; **Apply**; open **Changes**; click the row; **See it on the map** | The map; superpowers is selected; its Details open |
| 2 | Go **Back** | Changes shows |

</details>
<details>
<summary>L142. A client on the Gateway opens on the Library's map</summary>

**Why:** the person would have to find the client again<br>
**Test:** `test_library_address.py::test_a_client_on_the_gateway_opens_on_the_library_map`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | On the Gateway's map press **Codex**, then **See what it loads in Library** | The Library's map; Codex is selected; its Library Details open |

</details>
<details>
<summary>L143. A link from a page opened first has the filter</summary>

**Why:** the filter would be missing until the next visit<br>
**Test:** `test_library_address.py::test_a_link_from_a_cold_context_has_the_filter`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Load the page on Context; press superpowers' name | The Library's map; superpowers is selected; its Details open; **Filter** shows |

</details>
<details>
<summary>L144. A slow link does not pull the person back</summary>

**Why:** a late answer would take the person off the page they went to<br>
**Test:** `test_library_address.py::test_a_slow_link_does_not_pull_the_person_back`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | The Library's rows are held back; press **Keep one…** on the zz-last card; go to Changes at once | Changes shows |
| 2 | Let the rows come | Still Changes |

</details>
<details>
<summary>L145. A change to Codex's own skill opens the built-in card</summary>

**Why:** the project's own skill of the same name would open instead<br>
**Test:** `test_library_links.py::test_a_change_to_a_built_in_skill_opens_the_built_in_card`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the project atlas has its own skill-installer; Codex has one built in | — |
| 2 | Turn the built-in one **Off** for all projects; **Apply**; pick atlas; open **Changes**; click the row; **See it on the map** | The built-in card is selected; its Details open; the address says `sel=built_in:skill-installer` |
| 3 | Press the project's card; reload | The project's card is selected, with its own Details; the address says `sel=skill:skill-installer` |

</details>
<details>
<summary>L157. A skill's name opens the right plugin</summary>

**Why:** two plugins have a folder of that name, and the wrong one would open<br>
**Test:** `test_library_links.py::test_a_skills_name_opens_the_right_plugin`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: as O14, and Claude Code's settings can be read | — |
| 2 | Follow `sel=skill:brainstorming`, then the same with the old `view=list` | superpowers' brainstorming is selected; its Details open; the address names it, written in place |
| 3 | Reload; open the Overview and go **Back** | The same each time |
| 4 | Follow `sel=skill:different-skill`, which is in a folder with another name | No Details; the address names no item |

</details>
<details>
<summary>L158. A project's own skill comes before Codex's own</summary>

**Why:** a link to the project's skill would open the one built into Codex<br>
**Test:** `test_library_links.py::test_a_projects_own_skill_comes_before_codexs`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the project atlas has its own skill-installer; Codex has one built in | — |
| 2 | Follow `sel=skill:skill-installer` with atlas picked, then the same with the old `view=list`; reload | The project's card is open each time |
| 3 | Follow `sel=built_in:skill-installer`, with and without `view=list` | The one built into Codex is open |

</details>

</details>

<details>
<summary><b>The map says what is so</b> · 5</summary>

<details>
<summary>L146. A card with a warning has an amber lamp</summary>

**Why:** the map would show a skill as fine when it needs a review<br>
**Test:** `test_library_says.py::test_a_card_with_a_warning_has_an_amber_lamp`, `test_library_says.py::test_a_skill_that_needs_a_review_is_amber_on_the_map`, `test_library_says.py::test_a_warning_is_said_once_wherever_details_open`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: release-notes in `~/.claude/skills`, `~/.cursor/skills` and `~/.agents/skills`, each with other text | — |
| 2 | Open the Library map; open **Your skills** | The lamp of release-notes is amber; a screen reader hears "Cursor loads it 3 times, Needs review in Codex"; brandkit's lamp is not amber |
| 3 | Press release-notes | Details start with "Cursor loads it 3 times. Same name, another source.", then Cursor's three copies; State says "On in Claude Code, Cursor · Needs review in Codex" |
| 4 | Put another brainstorming in `~/.agents/skills`; **Rescan**; press its card | Its lamp is amber; Details start with "Same name, another source."; State says "Needs review in Codex, Cursor" |
| 5 | Close Details; press **Claude Code**, then **Codex** | brainstorming stays, amber, and says "Needs review in Codex" |
| 6 | Open release-notes by an address in the Library, then from Context | Both times its Details say the warning once, above Cursor's copies |

</details>

<details>
<summary>L147. A folded stack shows its warned card</summary>

**Why:** a warning inside a folded stack would stay unseen until the stack is opened<br>
**Test:** `test_library_says.py::test_a_folded_stack_shows_its_warned_card`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: release-notes in `~/.claude/skills`, `~/.cursor/skills` and `~/.agents/skills`, each with other text | — |
| 2 | Open the Library map | The stack **Your skills** shows brandkit, code-review and, whole, release-notes with an amber lamp; a screen reader hears "release-notes: Cursor loads it 3 times, Needs review in Codex" |
| 3 | Press **Claude Code** | Its own cards are in front, release-notes last; the stack's pill counts all of them |
| 4 | Press Escape | The stack is as before, release-notes whole |

</details>

<details>
<summary>L148. A client says which file could not be read</summary>

**Why:** with a broken settings file the map would say a client loads nothing, or count what it does not load<br>
**Test:** `test_library_says.py::test_a_client_says_which_file_could_not_be_read`, `test_library_unread.py::test_a_file_broken_from_the_start_claims_nothing`, `test_library_unread.py::test_two_long_places_fit_in_details`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the Library map; write `= broken` in `~/.codex/config.toml`; **Rescan** | Codex's card says "Could not read config.toml" with an amber lamp; no other client's lamp is amber |
| 2 | Press **Codex** | Details start with "Could not read config.toml."; there is no count under the name |
| 3 | Put the file back; **Rescan** | The counts and the green lamp are back |
| 4 | Write `{` in `~/.claude/settings.json`; **Rescan**; open Claude Code's Details, then Cursor's | Both cards are amber; no Details say "On:", "Nothing loaded", "Nothing yet" or "Loads in"; Cursor's rows are there: ui-kit is, pr-review is not |
| 5 | The same with atlas picked | The same |
| 6 | All projects, in a window 390 px wide; press **Cursor** | The card says "Could not read settings.json"; no Details open |
| 7 | Wide again; put the file back; **Rescan**; press **Cursor** | "Loads in every project" with two plugins, superpowers and ui-kit |
| 8 | Break `~/.claude/settings.json` before Kitden starts; open both Details | As in step 4 |
| 9 | Break the settings of a project whose folder has a long name too; pick it at 1024 px; press **Claude Code** | The card says "Could not read settings.json and 1 more"; Details name both places, and nothing runs out of them |

</details>

<details>
<summary>L149. Claude Code lists the account's plugins</summary>

**Why:** what the Claude account adds has no card, so the map would not say that it exists<br>
**Test:** `test_library_says.py::test_claude_code_lists_the_accounts_plugins`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the Library map; press **Claude Code** | Under "From your Claude account": "Claude account plugins and connectors", "Unknown · Stored in your Claude account." |
| 2 | Look at the map | No card has that name |

</details>

<details>
<summary>L150. A search counts every match</summary>

**Why:** the count would leave out the matches on other pages, and a stack would not say that it holds some<br>
**Test:** `test_library_search.py::test_a_search_counts_every_match`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the Library map on the large sample; type bench-skill in the search box | The chip says "120 matches"; five cards are lit; the stack below says "115 matches", and the name on its first strip ends before that |
| 2 | Point at **Claude Code**, then away | The stack says the same, also to a screen reader |
| 3 | Press the stack | The chip still says "120 matches"; the lit cards and the stacks' counts make 120 |
| 4 | Clear the search box | No chip; the stacks say "+N" again |

</details>

</details>

<details>
<summary><b>Add into a project</b> · 3</summary>

<details>
<summary>L151. An add in a project goes into it</summary>

**Why:** a skill asked for one project would go into every project<br>
**Test:** `test_library_project_adds.py::test_an_add_in_a_project_goes_into_it`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the Library map on atlas with brandkit; press **Add to Codex…**, tick **Codex**, then **Show changes** | The review says "Adds to atlas only."; nothing is written |
| 2 | Press **Apply** | brandkit is in atlas's `.agents/skills`, not in `~/.agents/skills` |
| 3 | Press **Undo** | It is in neither |
| 4 | Open superpowers on atlas | Details say "Codex plugins are for all projects."; no **Add to** button |

</details>
<details>
<summary>L152. A plugin's skills go to a client that cannot install it</summary>

**Why:** a person could not give Claude Code or Codex the skills of a plugin only Cursor can install, or they would land in the wrong place<br>
**Test:** `test_library_project_adds.py::test_a_plugins_skills_go_to_a_client_that_cannot_install_it`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the Library map on ui-kit; press **Add skills to Claude Code or Codex…**, tick **Claude Code**, then **Apply** | ui-components is in `~/.claude/skills`, not in `~/.agents/skills` |
| 2 | Press **Undo** | It is gone |
| 3 | Open ui-kit on atlas; press the same button, tick both, then **Show changes** | The review says "Adds to atlas only."; nothing is written |
| 4 | Press **Apply all** | ui-components is in atlas's `.claude/skills` and `.agents/skills`, in no user folder |
| 5 | Undo both | It is in neither |
| 6 | Press ui-components on the map; press **Add to Claude Code or Codex…**, tick **Codex**, then **Apply** | It is in atlas's `.agents/skills` only |

</details>
<details>
<summary>L159. An add says when the client has the plugin from another marketplace</summary>

**Why:** the client would load two plugins of one name with no warning<br>
**Test:** `test_library_links.py::test_an_add_says_the_second_source`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: Codex has superpowers from other-market | — |
| 2 | Open superpowers from demo-market; press **Add to Codex…**, tick **Codex**, then **Show changes** | The review says "Codex already has superpowers from other-market. It will load both." |
| 3 | Press **Cancel**; drag superpowers onto Codex; press **Show changes** | The same words |

</details>

</details>

<details>
<summary><b>No test yet</b> · 6</summary>

- What a comparison's adds write: [check 13](development.md#checks-against-the-real-clients); in Cursor: by hand H5
- What an add into a project writes: [check 12](development.md#checks-against-the-real-clients)
- **+ Add → On this computer → Add a marketplace…**
- A server with a `${VAR}` header added into Codex reaches it in a new session: by hand H6
- The map link's **×**
- What your organization turns off in Claude Code shows **Off** with its reason and no switch

</details>

## Kits

260 cases with a test · 0 with no test yet.

<details>
<summary><b>The shelf</b> · 6</summary>

<details>
<summary>K1. The shelf lists each kind of work with its count</summary>

**Why:** a person could not see what they can make a Kit from<br>
**Test:** `test_kits_page.py::test_the_shelf_lists_kinds_with_counts`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the medium sample with frontend-design, a11y-check, ui-review, design-tokens, pr-review, test-plan, webapp-testing, write-docs and changelog in ~/.claude/skills. Open Kits in atlas | **From your skills** with **UI & design**, 4 skills, and **New Kit**; the client pill holds Claude Code (pressed), Codex and Cursor |
| 2 | Click **Codex** | Codex is pressed; no UI & design card, **New Kit** stays; no question |

</details>
<details>
<summary>K2. All projects asks for a project</summary>

**Why:** cards of no project would start a Kit that cannot be made<br>
**Test:** `test_kits_page.py::test_all_projects_asks_for_a_project`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Kits with All projects | "Choose a project." and no card |

</details>
<details>
<summary>K3. A direct load shows empty places, then the cards</summary>

**Why:** the page would ask for a project that the address already names<br>
**Test:** `test_kits_page.py::test_a_direct_load_shows_empty_places_until_the_cards_come`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Load the page at Kits in atlas while the list of projects is held back | **From your skills** over three empty places; no "Choose a project." |
| 2 | Let the list of projects through | The cards show, no empty place is left |

</details>
<details>
<summary>K4. A failed read says so and tries again</summary>

**Why:** an error would look like a project with no skills<br>
**Test:** `test_kits_page.py::test_a_failed_read_says_so_and_tries_again`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1. Pick website while the read of its items fails | "Could not read the items." |
| 2 | Let reads work and click **Try again** | **New Kit** shows |

</details>
<details>
<summary>K5. The cards stand in one column in a narrow window</summary>

**Why:** a card could stick out of a phone-wide window<br>
**Test:** `test_kits_page.py::test_the_cards_stand_in_one_column_in_a_narrow_window`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1, 390 px wide | All cards start at one left edge and stay inside the window |

</details>
<details>
<summary>K74. A client whose skills need their own press still offers New Kit</summary>

**Why:** the page would say there is nothing, and hide the way to those skills<br>
**Test:** `test_kits_page.py::test_a_client_whose_skills_need_their_own_press_still_offers_new_kit`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1, with no plugin and one skill whose name another source has too | Only **New Kit** and **Open a Kit…**; no "No plugins or skills here." |
| 2 | Click **New Kit** and the skill's plus | The row says why no group press takes it; the Kit counts 1 |
| 3 | Take it out, click **Kits** over the title, take the skill away and click **Rescan** | "No plugins or skills here." and only **Open a Kit…** |

</details>

</details>

<details>
<summary><b>One Kit at a time</b> · 11</summary>

<details>
<summary>K6. Another project asks before it clears a Kit</summary>

**Why:** a person would lose the picks, or carry them into another project<br>
**Test:** `test_kits_page.py::test_another_project_asks_before_clearing_a_kit`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1. Click **UI & design**, then **Kits** over the title | The Kit's card says UI & design, 4 items |
| 2 | Pick website in the top bar | "Clear this Kit and switch?" in place of the cards |
| 3 | Click **Cancel** | atlas is back, and the Kit's card with 4 items |
| 4 | Pick website again and click **Clear and switch** | website's shelf shows, with no Kit card |

</details>
<details>
<summary>K7. The question shows over an open Kit too</summary>

**Why:** a Kit left open would stay on screen for the wrong project<br>
**Test:** `test_kits_page.py::test_the_question_shows_over_the_build_screen_too`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1. Click **UI & design**, then pick website | "Clear this Kit and switch?" |
| 2 | Click **Cancel** | The question goes; the title is still UI & design |

</details>
<details>
<summary>K8. Another client, card or New Kit asks first</summary>

**Why:** a press on the shelf would drop the picks without a word<br>
**Test:** `test_kits_page.py::test_another_client_or_card_asks_before_clearing_a_kit`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1. Click **UI & design**, then **Kits** over the title | The Kit's card shows |
| 2 | Click **Codex**, **Testing** and **New Kit**, with **Cancel** after each | Each asks, with focus on **Clear and switch**; **Cancel** gives focus to the Kit's card, and Claude Code stays pressed |
| 3 | Click **Codex**, then **Clear and switch** | Codex is pressed and has the focus; no Kit card |

</details>
<details>
<summary>K9. An empty Kit goes without a question</summary>

**Why:** a person would be asked to clear nothing<br>
**Test:** `test_kits_page.py::test_an_empty_kit_goes_without_a_question`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1. Click **New Kit** | The title is empty |
| 2 | Click **Kits** over the title | The shelf shows, focus on **New Kit**, no Kit card |

</details>
<details>
<summary>K232. A shared Kit stays on the shelf</summary>

**Why:** the way to update it would be lost<br>
**Test:** `test_kits_page.py::test_a_shared_kit_stays_on_the_shelf`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K217. Name it Team Kit, click **Update**, then **Kits** | Its card has the name and the date |
| 2 | Open it, take the one item out | "A Kit needs one item."; **Update** is off |
| 3 | Go back, open it, go back | Each time the card is there with "Changes not sent" and the focus |
| 4 | Click **New Kit**, then **Cancel** | "Clear this Kit and switch?"; the focus is back on the card |

</details>
<details>
<summary>K233. A shared Kit with no changes goes without a question</summary>

**Why:** a question would come with nothing to lose<br>
**Test:** `test_kits_page.py::test_a_clean_shared_kit_goes_without_a_question`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K217. Click **Kits**, then **Codex** | Codex is chosen and the card is gone, with no question |

</details>
<details>
<summary>K208. A new Kit never takes the folder's name</summary>

**Why:** a project's private name could go out with a Kit<br>
**Test:** `test_kits_page.py::test_a_new_kit_never_takes_the_folders_name`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: sandbox A of K22 with one more project folder, acme-merger. Open Kits in it and click **New Kit** | The title is empty and shows "Kitden Kit" in grey |
| 2 | Add review and the private skill; turn **Include files** on; click **Download** | No request and no file holds "acme-merger" or "Kitden Kit"; the file is kitden-kit.json |
| 3 | Click **Kits** over the title | The Kit's card says Kitden Kit, 2 items |

</details>
<details>
<summary>K10. A Kit whose client is gone offers only Clear Kit</summary>

**Why:** a Kit that can no longer be made would look ready<br>
**Test:** `test_kits_page.py::test_a_kit_whose_client_is_gone_offers_only_clear`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1. Click **UI & design**, then **Kits** over the title | The Kit's card shows |
| 2 | Turn Claude Code off (the clients' answer is changed in the test) and click **Rescan** | "Its project or client is not here any more." with **Clear Kit** as the only button |
| 3 | Click **Clear Kit** | The shelf shows, on Codex |

</details>
<details>
<summary>K11. The shelf posts nothing</summary>

**Why:** a look at the shelf could send or change something<br>
**Test:** `test_kits_page.py::test_the_shelf_posts_nothing`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1. Click **New Kit**, then **Kits** over the title | Only GET requests were sent |

</details>
<details>
<summary>K12. The client pill names the client in force while a project is read</summary>

**Why:** the pill could name a client the cards are not for<br>
**Test:** `test_kits_page.py::test_the_pill_keeps_the_client_in_force_while_a_project_is_read`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1. Pick website and hold the read of the projects | The page waits, faded |
| 2 | Focus **Codex** and press Enter | Claude Code stays pressed |

</details>
<details>
<summary>K69. Leaving Kits and a reload keep nothing</summary>

**Why:** a Kit's names would stay in the address or the browser<br>
**Test:** `test_kits_page.py::test_leaving_kits_and_a_reload_keep_nothing`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1. In a **New Kit** with its own name and **Include files** on add brandkit, then open the Library | Nothing new in the address, the history, cookies or storage holds the skill's id, the names or the Kit's text; the page sent only the question to Kitden on this computer |
| 2 | Reload the page and open Kits | No Kit on the shelf; a **New Kit** is empty |

</details>

</details>

<details>
<summary><b>The builder</b> · 10</summary>

<details>
<summary>K13. A plus puts a skill in the Kit, a second press takes it out</summary>

**Why:** a pick could not be made or undone<br>
**Test:** `test_kits_page.py::test_a_plus_puts_a_skill_in_the_kit_and_a_second_press_takes_it_out`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1. Click **New Kit**, then the plus beside design-tokens | The skill stands in the Kit's column; the Kit counts 1 |
| 2 | Click it again | The plus is back; the Kit counts 0 |

</details>
<details>
<summary>K14. A card opens the builder with its skills in</summary>

**Why:** a person would pick the card's skills once more<br>
**Test:** `test_kits_page.py::test_a_card_opens_the_builder_with_its_skills_in`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1. Click **UI & design** | Claude Code on the left, Kit on the right with 4; the group's four skills are in |

</details>
<details>
<summary>K15. A failed read keeps the picks, and empty rows stand while it runs again</summary>

**Why:** a failed read would cost the picks<br>
**Test:** `test_kits_page.py::test_a_failed_read_keeps_the_picks_and_empty_rows_stand_while_it_runs_again`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1. Click **UI & design**, then **Rescan** while the read of the items fails | "Could not read the items." and no rows |
| 2 | Click **Try again** and hold the read | Three empty rows |
| 3 | Let the read end | The rows show, the four skills still in |

</details>
<details>
<summary>K16. A group's button and Select all take their rows in and out</summary>

**Why:** a person would press every row<br>
**Test:** `test_kits_page.py::test_a_group_button_and_select_all`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1. Click **New Kit**, then the button beside UI & design | The Kit counts 4; the button now removes the group |
| 2 | Click it again | The Kit counts 0 |
| 3 | Click **Select all** | Every row is in; the words are **Clear selection** |
| 4 | Click **Clear selection** | No row is in; the words are **Select all** |

</details>
<details>
<summary>K17. A skill of two kinds turns in both groups</summary>

**Why:** one skill could look both in and out, or count twice<br>
**Test:** `test_kits_page.py::test_a_skill_with_two_kinds_turns_in_both_groups`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1, with design-tokens corrected to UI & design and Testing. Click **New Kit**, then its plus in the first group | Both of its rows are in; the Kit counts 1 |
| 2 | Click its cell in the second group | Both are out; the Kit counts 0 |

</details>
<details>
<summary>K18. A pick keeps the other rows and the focus</summary>

**Why:** a pick would draw the page again and lose the focus<br>
**Test:** `test_kits_page.py::test_a_pick_keeps_the_other_rows_nodes`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1. Click **New Kit**, focus the plus beside design-tokens and press Enter | Its arrow turns into a check; the title and the other rows are the same nodes; the focus stays on it |
| 2 | Click **Rescan** | Still the same nodes, and the skill is in |

</details>
<details>
<summary>K78. A row pressed while the page gets new data goes in</summary>

**Why:** the page would draw again under the mouse, and the press would do nothing<br>
**Test:** `test_kits_page.py::test_a_row_pressed_while_a_read_ends_goes_in`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1. Click **New Kit**, then **Rescan** with the read of the map held back | — |
| 2 | Hold the mouse button down on the plus beside design-tokens and let the read end | The page does not draw |
| 3 | Release the mouse button | The skill is in; then the page draws with the new data, and it is still in |

</details>
<details>
<summary>K19. The Kit stays after a visit to the Library</summary>

**Why:** a look elsewhere would cost the picks<br>
**Test:** `test_kits_page.py::test_the_kit_stays_after_a_visit_to_the_library`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1. Click **New Kit**, the plus beside design-tokens, and **Library** at once | The Library shows |
| 2 | Click **Kits**, the answer held | The skill is in, with a whole check; the Kit counts 1 |
| 3 | Let the answer in | The amber mark: this skill is left out |

</details>
<details>
<summary>K20. Past fifty a press adds none and says why</summary>

**Why:** a Kit would be cut short without a word<br>
**Test:** `test_kits_page.py::TestPastFifty::test_past_fifty_a_bulk_press_adds_none`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: 51 skills of one kind in ~/.claude/skills. Open Kits in atlas and click **Testing**, 51 skills | None is in; the foot says "0 selected. Choose up to 50 more." |
| 2 | Add one and take it out | The foot's words go |
| 3 | Click **Select all**, and later the button beside Testing | None is added; the words are back each time |
| 4 | Add 50, then press one more plus | It stays out; the foot says "50 selected, the most a Kit holds." |
| 5 | Press it again | A screen reader hears the same words again |

</details>
<details>
<summary>K21. A row says why it cannot go in</summary>

**Why:** a skill would be missing from the Kit with no reason<br>
**Test:** `test_kits_page.py::test_a_row_says_why_it_cannot_go_in`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1; the read of the items is changed: design-tokens has a second source, frontend-design is off. Click **New Kit** | Words under both rows; frontend-design has no plus |
| 2 | Click the button beside UI & design | The Kit counts 2: neither is in |
| 3 | Click the plus beside design-tokens | The Kit counts 3; its words go |

</details>

</details>

<details>
<summary><b>The Kit's file</b> · 128</summary>

<details>
<summary>K22. A card and Download make a Kit file</summary>

**Why:** a Kit would take more than two presses, or the file would not be what the server made<br>
**Test:** `test_kits_page.py::test_a_card_and_download_make_a_kit_file`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: sandbox A, a sender's home with a public skill (review), a hand copy of one (lint), a private skill and a public plugin. Open Kits in website and click **Other** | The builder shows; **Download** comes on |
| 2 | Click **Download** | kitden-kit-other.json holds the server's text, byte for byte, and names no task |
| 3 | — | The clients' files and the Changes list are the same as before step 1; nothing is in preview |

</details>
<details>
<summary>K23. A private skill is left out with its reason</summary>

**Why:** a person would think the skill went along<br>
**Test:** `test_kits_page.py::test_a_private_skill_is_left_out_with_its_reason`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22. In a **New Kit** add review and the private skill | The private skill says "Left out · Source unknown"; the foot says "1 of 2 included"; no row moved |
| 2 | Click **Download** | The file holds review only |
| 3 | Take review out | "None of these items can be shared."; **Download** is off |

</details>
<details>
<summary>K24. Include files marks what goes as files before Download</summary>

**Why:** a private text could leave without a word<br>
**Test:** `test_kits_page.py::test_include_files_marks_what_goes_as_files_before_download`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22. Add review and the private skill, turn **Include files** on and hold the answer | **Download** is off |
| 2 | Let the answer in | The row says "Files included · 1 file", the foot "2 of 2 included · 1 as files"; **Download** is on |
| 3 | Start another **New Kit** | The switch is off |

</details>
<details>
<summary>K25. A copy that is not on this computer goes as files and says so</summary>

**Why:** the row would name a public copy while the file holds the text<br>
**Test:** `test_kits_page.py::test_a_copy_not_on_this_computer_goes_as_files_and_says_so`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22. Add lint and choose its public copy in its Details | "Left out · This public copy is not on this computer yet" |
| 2 | Turn **Include files** on | "Files included · 1 file"; **Download** is on |

</details>
<details>
<summary>K26. Nothing leaves this computer before Download from GitHub</summary>

**Why:** a pick could contact GitHub with no yes<br>
**Test:** `test_kits_page.py::test_no_request_leaves_this_computer_before_the_github_button`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K25, step 1 | **Download from GitHub** comes only with the copy; **Download** is off |
| 2 | Add review | The page says Kitden will contact GitHub; no address outside was asked |
| 3 | Press **Download from GitHub** | lint says "Matches this public copy"; the button goes and **Download** has the focus |

</details>
<details>
<summary>K70. A public skill and a plugin go, a private skill stays</summary>

**Why:** a private skill could reach the file, or the file could differ from what the server made<br>
**Test:** `test_kits_page.py::test_share_a_public_skill_and_plugin_and_leave_a_private_skill_out`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22. In a **New Kit** add review, team-tools and the private skill | "1 of 3 included"; the request holds only the project, the client, the item ids and an empty name |
| 2 | In team-tools' Details choose its public copy | The request adds the choice, with no yes to download; "2 of 3 included" |
| 3 | Click **Download** | kitden-kit.json holds the server's text, byte for byte: review and team-tools, nothing of the private skill |
| 4 | The client shows the plugin as Team Studio. Click **Rescan** and open its **Technical details** | Its repository and the Kit file's name |

</details>
<details>
<summary>K71. Include files packs your own skills and leaves a secret out</summary>

**Why:** a skill with a token could leave the computer<br>
**Test:** `test_kits_page.py::test_include_files_packs_an_own_skill_and_leaves_a_secret_out`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22, with lint changed by hand and a skill tok whose notes hold a token. Add review, lint, the private skill and tok; turn **Include files** on | The request adds the switch, and the name is empty; "3 of 4 included · 2 as files"; tok says "Left out · May hold a secret" |
| 2 | Click **Download** | kitden-kit.json holds the server's text, byte for byte, with no name, without the token |

</details>
<details>
<summary>K72. A second press while asking sends nothing, and a late answer shows nothing</summary>

**Why:** a double press could ask GitHub twice, or an old answer could stay after a rescan<br>
**Test:** `test_kits_page.py::test_a_second_press_while_asking_sends_nothing_and_a_late_answer_leaves_no_rows`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K25, step 1. Hold the answer, press **Download from GitHub**, then press it again | One request, with the yes; the button is off, and Details offer no **Choose a public copy…** |
| 2 | Click **Rescan**, then let the answer in | No count and no words on the row; **Download** is off |
| 3 | Let the rescan end | One more request, without the yes; lint says "Matches this public copy"; **Download** is on |

</details>
<details>
<summary>K27. Ten quick picks send one request</summary>

**Why:** each press would make the server work again<br>
**Test:** `test_kits_page.py::test_ten_quick_picks_send_one_export_request`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1. In a **New Kit** press ten pluses at once | One request with ten items |

</details>
<details>
<summary>K28. A new name asks nothing without files, and once with them</summary>

**Why:** a file with files could carry the old name<br>
**Test:** `test_kits_page.py::test_a_rename_without_files_asks_nothing_and_with_files_asks_once`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22. Change the name of a Kit | Nothing is asked; the file is named from the new name |
| 2 | Turn **Include files** on and change the name again | One more request; the file holds the new name |

</details>
<details>
<summary>K29. A refused name says so and names no file</summary>

**Why:** a name would be dropped without a word<br>
**Test:** `test_kits_page.py::test_a_refused_name_says_so_and_names_no_file`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22. Give a name of 61 letters, then one like a password | "This name cannot be used.", then "This name may hold a secret."; the file is kitden-kit.json, and **Share link** is off |
| 2 | Clear the name | No words; the file is kitden-kit.json; **Share link** is on |

</details>
<details>
<summary>K210. A refused name sends nothing to GitHub</summary>

**Why:** a name that may hold a secret could reach GitHub<br>
**Test:** `test_kits_page.py::test_a_refused_name_sends_nothing_to_github`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K56 with review in. Give a name of 61 letters, then one like a password; each time click **Share link**, then press Enter on it | **Share link** is off; no request to share, and `gh` does not run |
| 2 | Name it Good and press Enter on **Share link** | One request; `gh` runs |

</details>
<details>
<summary>K30. No request starts during a rescan</summary>

**Why:** the file would be made from the old setup<br>
**Test:** `test_kits_page.py::test_no_export_starts_during_a_rescan`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with review in. Click **Rescan** and hold it; add the private skill and turn **Include files** on | No request goes; **Download** is off |
| 2 | Let the scan end | One request, after the page read its rows; **Download** is on |

</details>
<details>
<summary>K31. An answer from before a scan never turns Download on</summary>

**Why:** an old file could be saved<br>
**Test:** `test_kits_page.py::test_an_answer_from_before_a_scan_never_enables_download`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22. Add review, hold the answer, click **Rescan** and hold it; let the answer in | **Download** stays off |
| 2 | Let the scan end | A new request; **Download** is on |

</details>
<details>
<summary>K32. A read from before a scan does not end the wait</summary>

**Why:** two reads at once could let an old file through<br>
**Test:** `test_kits_page.py::test_a_read_from_before_a_scan_does_not_end_the_wait`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with review in. While the page reads the setup, a scan starts; the read ends; add lint | No request goes; **Download** is off |
| 2 | The scan ends | **Download** is on |

</details>
<details>
<summary>K33. A failed read keeps the Kit waiting until it works</summary>

**Why:** **Download** could stay off for good<br>
**Test:** `test_kits_page.py::test_a_failed_read_of_the_rows_keeps_the_kit_waiting_until_it_works`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with review in. Click **Rescan** while the read of the items fails | "Could not read the items."; no request goes |
| 2 | Click **Try again** | The rows are back; one request; **Download** is on |

</details>
<details>
<summary>K34. A scan seen from another page ends the wait on the way back</summary>

**Why:** **Download** could stay off for good<br>
**Test:** `test_kits_page.py::test_a_scan_seen_from_another_page_lets_the_kit_go_on_its_return`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with review in. Go to Changes and click **Rescan**, then **Kits** | **Download** is on |

</details>
<details>
<summary>K35. No Kit starts from the cards of before a scan</summary>

**Why:** a Kit could hold items that are not there<br>
**Test:** `test_kits_page.py::test_no_kit_starts_from_the_cards_of_before_a_scan`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1, with a Kit. Click **Testing**; while the question shows click **Rescan** and hold it; click **Clear and switch** | The Kit is gone; the cards take no press |
| 2 | Let the scan end and click **Testing** | The Kit opens |

</details>
<details>
<summary>K36. A direct load reads the items once</summary>

**Why:** the page would be slower than it needs to be<br>
**Test:** `test_kits_page.py::test_a_direct_load_reads_the_items_once`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1. Reload the page | The items were asked for once |

</details>
<details>
<summary>K37. A picked skill that is gone says so</summary>

**Why:** the Kit would hold an item nobody can see or take out<br>
**Test:** `test_kits_page.py::test_a_picked_skill_that_is_gone_says_so`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with review, lint and the private skill in. Delete the two and click **Rescan** | Both keep their place in the Kit's column, with "Left out · Not in this project and client" |
| 2 | Press Enter on lint | The Kit counts 2; the row has no button; the focus is on another one |
| 3 | Click **Select all**, then **Clear selection** | The Kit counts 0 |

</details>
<details>
<summary>K38. An answer keeps the focus and a name being typed</summary>

**Why:** letters would be lost<br>
**Test:** `test_kits_page.py::test_an_answer_keeps_focus_and_a_name_being_typed`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22. Add review, hold the answer, type three letters in the name, let the answer in | One more request, with the three letters; the late answer shows nothing; the letters and the focus are still there |
| 2 | Let the second answer in | "1 of 1 included"; the letters and the focus are still there |

</details>
<details>
<summary>K209. Letters typed slowly ask once, with the whole name</summary>

**Why:** each pause in the typing would send half a name<br>
**Test:** `test_kits_page.py::test_letters_typed_slowly_ask_once_with_the_whole_name`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with the private skill in and **Include files** on. Type a, b and c in the name, 200 ms apart | No request |
| 2 | Wait 100 ms more | One request, with the name abc |

</details>
<details>
<summary>K39. A failed request offers Try again, a lost place only Clear Kit</summary>

**Why:** a person would have no way on<br>
**Test:** `test_kits_page.py::test_a_failed_export_offers_try_again_and_a_lost_place_only_clear`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22. The request fails | The server's words and **Try again**; **Download** is off |
| 2 | Press **Try again** | "1 of 1 included"; **Download** has the focus |
| 3 | The next request says the place is gone | The server's words and only **Clear Kit** |
| 4 | Click it | The shelf |

</details>
<details>
<summary>K40. Presses while an answer is out end in the last state</summary>

**Why:** the rows and the file would not match<br>
**Test:** `test_kits_page.py::test_presses_while_an_answer_is_out_end_in_the_last_state`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22. Add review, hold the answer and press lint's plus three times; let the answer in while the next one is held | No words on the rows and no count; **Download** is off |
| 2 | Let the next answer in | review and lint are in; one more request went |

</details>
<details>
<summary>K41. The demo builds a Kit and offers no GitHub button</summary>

**Why:** the demo could contact GitHub<br>
**Test:** `test_kits_page.py::test_the_demo_builds_a_kit_and_offers_no_github_button`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1. Pick **Cursor**, click **New Kit**, add code-review and ui-polish | "1 of 2 included"; no **Download from GitHub** |
| 2 | Open ui-polish's Details | "Left out · Source unknown" and "Kitden hasn't matched this item to a public source."; no **Choose a public copy…** there or on the row, which has the amber mark |
| 3 | Click **Download** | The file names code-review |

</details>
<details>
<summary>K193. A demo that answers late shows no Share link</summary>

**Why:** the demo would offer to send a file to GitHub<br>
**Test:** `test_kits_page.py::test_a_demo_that_answers_late_shows_no_share_link`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K41; the page's start read of `/api/about` is held. Pick **Cursor**, click **New Kit**, add code-review | **Download** is on; no **Share link** and no line about it |
| 2 | Let the read answer | The same |

</details>
<details>
<summary>K194. Share link comes with a late start</summary>

**Why:** outside the demo it would stay away after a slow start<br>
**Test:** `test_kits_page.py::test_share_link_comes_with_a_late_start`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22; the page's start read of `/api/about` is held. In a **New Kit** add review; the focus on **Download** | **Download** is on; no **Share link** |
| 2 | Let the read answer, or fail | **Share link** and its line come; the focus stays |

</details>
<details>
<summary>K42. A read that starts in a scan does not end the wait</summary>

**Why:** a file made from the old setup could be saved<br>
**Test:** `test_kits_page.py::test_a_read_that_starts_in_a_scan_does_not_end_the_wait`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with review in. A scan starts, and the gateway's tools make the page read everything meanwhile | No request goes; **Download** is off |
| 2 | The scan ends | **Download** is on |

</details>
<details>
<summary>K43. A break in the event stream during a scan does not hold the Kit</summary>

**Why:** **Download** could stay off for good<br>
**Test:** `test_kits_page.py::test_a_stream_that_breaks_in_a_scan_does_not_hold_the_kit`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with review in. A scan starts and the page's event stream breaks | **Download** is off |
| 2 | The stream opens again | The page reads everything; **Download** is on |

</details>
<details>
<summary>K44. A Rescan with no answer does not hold the Kit</summary>

**Why:** **Download** and **New Kit** could stay off for good<br>
**Test:** `test_kits_page.py::test_a_rescan_with_no_answer_does_not_hold_the_kit`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with review in. Click **Rescan** while its request fails | The scan line says "error" until the page draws its new rows; **Download** comes back on |
| 2 | Click **Kits** over the title | **New Kit** can be pressed |

</details>
<details>
<summary>K45. A pick that can no longer go in keeps its row and says why</summary>

**Why:** the page would say that an installed skill is not installed<br>
**Test:** `test_kits_page.py::test_a_pick_that_can_no_longer_go_in_keeps_its_row_and_says_why`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with review and lint in. Turn lint off for Claude Code and click **Rescan** | lint has one row, still in the Kit, with "Turned off here" and "Left out · Source unknown" |
| 2 | Press Enter on it | The Kit counts 1; the row keeps its words and has no button; the focus is on the next one |

</details>
<details>
<summary>K46. A pick hidden by a second copy stays on its one row</summary>

**Why:** the page would say that an installed skill is not installed, and show it twice<br>
**Test:** `test_kits_page.py::test_a_pick_hidden_by_a_second_copy_stays_on_its_one_row`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with a skill of the project in. Add a skill with the same name to the home folder and click **Rescan** | One row, in the Kit, with "Left out · Another copy with this name loads instead" |
| 2 | Click it | The Kit counts 0 |
| 3 | Click it again | The Kit counts 1: the copy that loads now, and only that one |

</details>
<details>
<summary>K47. The all presses count a pick hidden by a second copy once</summary>

**Why:** both copies could end up in the Kit<br>
**Test:** `test_kits_page.py::test_all_presses_count_a_pick_hidden_by_a_second_copy_once`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K46. Click **Select all** | Each row is in the Kit once; the picked copy stays |
| 2 | Click **Clear selection** | The Kit counts 0 |

</details>
<details>
<summary>K48. A file's text can be read in Details before Download</summary>

**Why:** a private text could leave unread<br>
**Test:** `test_kits_page.py::test_a_file_text_can_be_read_in_details_before_download`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22. Add review and the private skill, turn **Include files** on and click "Files included · 1 file" under the private skill | Its Details show the file's name, size and exact text, spaces and empty lines too; no row moved |
| 2 | Click **Close** | The focus is back on the words |
| 3 | Open review's Details by keys, then **Technical details**; press Escape | Its repository, commit and folder, no other item's, and the Kit file's name; the focus is back on its words |
| 4 | Click **Download** | The file holds the text that was shown |

</details>
<details>
<summary>K49. Open Details follow the new answer</summary>

**Why:** the text on screen would not be the text in the file<br>
**Test:** `test_kits_page.py::test_open_details_follow_the_new_answer`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K48, the private skill's Details open. Turn **Include files** off and hold the answer | The text is gone and a wait shows; **Download** is off |
| 2 | Let the answer in | "Left out · Source unknown", with "Kitden hasn't matched this item to a public source." and "Include files can add eligible skills as text." |
| 3 | Turn the switch on, then click **Rescan** and hold it | The wait again, and the text only after the scan |
| 4 | Take the skill out of the Kit by keys | Its Details close; the focus stays on its plus |

</details>
<details>
<summary>K50. Choosing a public copy sends the name only on Search</summary>

**Why:** a private name could leave without a press<br>
**Test:** `test_kits_page.py::test_choosing_a_public_copy_sends_the_name_only_on_search`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K23. On the private skill's row click **Choose a public copy…**, then **Back**; again, then **Close** | The catalog with the name in the box; then the row, the focus on its button; no search went |
| 2 | Open it from the row again and take the skill out of the Kit | The panel closes |
| 3 | Put the skill in. In its Details click **Choose a public copy…**, then a source and a filter | The name is in the search box; no **Sources**; no search went |
| 4 | Click **Search** | One search, with that name |
| 5 | Click **Back** | The Details again, the focus on their button; the Kit was not asked for again |
| 6 | Open the catalog again and take the skill out of the Kit | The panel closes; the Kit is asked for again with review alone and no chosen copy |

</details>
<details>
<summary>K207. A late catalog leaves the focus where the person put it</summary>

**Why:** the search box would take the focus, and the next Enter would send a private name<br>
**Test:** `test_kits_page.py::test_a_late_catalog_leaves_the_focus_where_the_person_put_it`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K23. In the private skill's Details click **Choose a public copy…**, with the read of the catalogs held. Focus the Kit's name, let the read end, press Enter | The name is in the search box; the focus stays on the Kit's name; no search went |
| 2 | **Back**; the same with the focus on the panel's **Close** | The focus stays on **Close**; Enter closes the panel; no search went |
| 3 | Open the Details again; press **Choose a public copy…** with Enter and hold it | The search box has the focus; no search went |
| 4 | Let go, press Enter | One search, with that name |

</details>
<details>
<summary>K51. A chosen copy reads as the server says</summary>

**Why:** the page would name a copy nobody checked<br>
**Test:** `test_kits_page.py::test_a_chosen_copy_reads_as_the_server_says`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with lint in. Choose its public copy | "Left out · This public copy is not on this computer yet" on the row and in Details; **Download from GitHub** shows |
| 2 | Turn **Include files** on, then off | "Files included · 1 file" with the text in Details, then as before |
| 3 | Click **Download from GitHub** | "Matches this public copy", and its fields under **Technical details** |

</details>
<details>
<summary>K52. A copy chosen during a Rescan waits for it</summary>

**Why:** the file would be made from the setup before the scan<br>
**Test:** `test_kits_page.py::test_a_copy_chosen_during_a_rescan_waits_for_it`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with lint in and its public copy found. Click **Rescan**, hold it, click **Use for lint** | A wait in Details; no request goes |
| 2 | Let the scan end | One request, with the chosen copy |

</details>
<details>
<summary>K53. A chosen public copy stays after a later pick</summary>

**Why:** a yes to GitHub would be asked for again, or the copy lost<br>
**Test:** `test_kits_page.py::test_a_chosen_public_copy_stays_after_a_later_pick`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K51 after **Download from GitHub**. Add review | lint still says "Matches this public copy"; its reference in the file is the same text; no address outside was asked |

</details>
<details>
<summary>K54. Details of a held or gone pick are of the picked copy</summary>

**Why:** Details would show another copy's text<br>
**Test:** `test_kits_page.py::test_details_of_a_held_or_gone_pick_show_the_answer_for_the_picked_copy`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K46. Open its Details and turn **Include files** on | "Left out · Another copy with this name loads instead"; no text |
| 2 | Delete both copies and click **Rescan** | The row and its Details say "Left out · Not in this project and client" |

</details>
<details>
<summary>K55. The files of a pick turned off since can be read too</summary>

**Why:** its text would go into the file with no way to read it<br>
**Test:** `test_kits_page.py::test_the_files_of_a_pick_turned_off_since_can_be_read_too`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with review and lint in and **Include files** on. Turn lint off for Claude Code and click **Rescan** | "Turned off here" and "Files included · 1 file"; its Details show the text |

</details>
<details>
<summary>K56. Share link copies a gist address or says why</summary>

**Why:** a link could fail with no reason<br>
**Test:** `test_kits_page.py::test_share_link_copies_a_gist_address_or_says_why`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K208 with a fake GitHub whose `gh` cannot make gists. In acme-merger start a **New Kit** | **Share link** is off |
| 2 | Add review and click **Share link** | The request holds the file and an empty name. "The GitHub CLI cannot make gists yet.", the command behind **Details**; **Download** is on |
| 3 | Let the fake `gh` make gists and click **Share link** | "Link copied"; the clipboard holds the gist's address with no revision; the gist is called "Kitden Kit", and nothing sent holds "acme-merger". **Update** stands for **Share link**, off, with the focus; **Details** show the address |
| 4 | Add lint | "Link copied" is gone |
| 5 | Click **Copy link** | "Link to shared version copied"; the same address |

</details>
<details>
<summary>K211. A link never stands for an earlier name</summary>

**Why:** a person would send a Kit under a name they had changed<br>
**Test:** `test_kits_page.py::test_a_link_never_stands_for_an_earlier_name`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K217 with nothing shared. Name the Kit Team Kit, click **Share link**, hold the fake `gh`, name it Other, let it answer | "Link to shared version copied"; the gist is called "Kitden Kit: Team Kit" |
| 2 | Name it Team Kit again and click **Copy link** | "Link copied" |
| 3 | Add a space to the name, then name it Third | The line stays, then goes |
| 4 | Hold the mouse down on **Update**, change the name to Fourth, let the mouse go | Nothing is sent |
| 5 | Click **Update**, then **Copy link** | The same gist is called "Kitden Kit: Fourth"; the clipboard holds the same address |

</details>
<details>
<summary>K212. A gist that came out public stays named</summary>

**Why:** a scan would take away the only word of a public gist<br>
**Test:** `test_kits_page.py::test_a_gist_that_came_out_public_stays_named`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K217 with nothing shared; GitHub says the new gist is public. Click **Share link** | "Another change was detected. Review on GitHub." and **Open on GitHub**; no **Copy again** |
| 2 | Click **Rescan**, then name the Kit Other | Both stay |
| 3 | Click **Share link** | "Link copied" |
| 4 | Click **Rescan** | No line |

</details>
<details>
<summary>K213. A link with no name does not stand under a refused one</summary>

**Why:** the title would show a name the link does not have<br>
**Test:** `test_kits_page.py::test_a_link_with_no_name_does_not_stand_under_a_refused_one`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K217 with nothing shared. Click **Share link**, hold the fake `gh`, type "..." as the name, let it answer | "This name cannot be used."; "Link to shared version copied"; **Update** is off |
| 2 | Clear the name and click **Copy link** | "Link copied" |
| 3 | Type "..." again | "Link copied" goes |

</details>
<details>
<summary>K214. Share link sends the checked name</summary>

**Why:** the gist's name would differ from the one that was checked<br>
**Test:** `test_kits_page.py::test_share_link_sends_the_checked_name`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K217 with nothing shared. Name the Kit Team Kit with spaces around it and click **Share link** | The request's name is "Team Kit"; the gist is called "Kitden Kit: Team Kit" |

</details>
<details>
<summary>K217. A changed Kit updates the same gist</summary>

**Why:** each change would leave another gist and another link<br>
**Test:** `test_kits_page.py::test_a_changed_kit_updates_the_same_gist`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with a fake GitHub. In a **New Kit** add review and click **Share link** | "1 of 1 included · Shared"; **Update** is off |
| 2 | Turn **Include files** on, add lint and click **Update** | "2 of 2 included · 1 as files · Updated"; one gist with two versions, the newest with lint's text |
| 3 | Click **Copy link** | The clipboard holds the same address, which gives the new text |
| 4 | Take review out and put it back | "2 of 2 included · 1 as files · No local changes" |

</details>
<details>
<summary>K218. A Kit shared without one of its items</summary>

**Why:** the item left out would look sent<br>
**Test:** `test_kits_page.py::test_a_partial_share_keeps_update_off`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K217, with a private skill beside review. Click **Share link** | "1 of 2 included · Shared"; **Update** is off, as the file is the same |
| 2 | Click **Kits** | The card says "Changes not sent" |
| 3 | Click **Codex** | "Clear this Kit and switch?" |

</details>
<details>
<summary>K219. A new name goes to the same gist</summary>

**Why:** a rename would need another link, or read the files again<br>
**Test:** `test_kits_page.py::test_a_rename_updates_the_gist_without_files`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K217. Name the Kit Team Kit | **Update** is on; no file is asked for |
| 2 | Click **Update** | "Updated"; the gist is called "Kitden Kit: Team Kit"; one file is asked for |

</details>
<details>
<summary>K220. A title typed just before the press is sent</summary>

**Why:** the gist would get the name before<br>
**Test:** `test_kits_page.py::test_a_title_typed_just_before_the_press_is_sent`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | In a new Kit with review type One as the name and click **Share link** at once | One gist, called "Kitden Kit: One" |
| 2 | Type Two and click **Update** at once | One update; the gist is called "Kitden Kit: Two" |

</details>
<details>
<summary>K221. Nothing moves while an update runs</summary>

**Why:** the page would show a Kit that is not the one sent<br>
**Test:** `test_kits_page.py::test_nothing_moves_while_an_update_runs`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K217. Add lint as files, click **Update** and hold the fake `gh` | The rows, the group button, **Select all** and **Include files** are off; a press on them does nothing |
| 2 | Add a skill on disk and rescan | Its row does not come; the focus stays on **Update** |
| 3 | Let `gh` answer | "Updated"; the new row is there; the controls are on; the focus is still on **Update** |

</details>
<details>
<summary>K222. The name can be typed while an update runs</summary>

**Why:** typed letters or the caret would be lost<br>
**Test:** `test_kits_page.py::test_the_name_can_be_typed_while_an_update_runs`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K217. Rename it, click **Update**, hold the fake `gh`, and type in the title | The title takes the letters |
| 2 | Let `gh` answer | The focus and the caret are where they were; the gist has the name from the press; **Update** is on |

</details>
<details>
<summary>K223. Enter held down never writes after a check</summary>

**Why:** a press that began as a check would change the gist<br>
**Test:** `test_kits_page.py::test_a_held_enter_never_writes_after_a_check`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K217. GitHub did not say what the new gist is. Add lint, then hold Enter on **Update** | Kitden only reads the gist |
| 2 | Let Enter go and press it again | One update; "Updated" |
| 3 | Hold the mouse down on **Update** while it is off, let a rename turn it on, let the mouse go | Nothing is sent |
| 4 | The same with a second rename while the mouse is down | Nothing is sent |

</details>
<details>
<summary>K224. Each press is sent once</summary>

**Why:** a double click would make two gists<br>
**Test:** `test_kits_page.py::test_each_press_is_sent_once`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | In a new Kit with review double-click **Share link**, rename the Kit, double-click **Update** | One gist and one update |
| 2 | The same with Enter held down | The same |
| 3 | The same with Enter pressed while the mouse is down on the button | The same |

</details>
<details>
<summary>K225. An item lost in a rescan stays in the shared Kit</summary>

**Why:** a teammate would lose a skill that the person only moved<br>
**Test:** `test_kits_page.py::test_an_item_lost_in_a_rescan_stays_in_the_shared_kit`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K217 with review, and lint as files, shared. Delete lint's folder and rescan | lint stands under "Kept from this Kit": "Kept as shared · Not in this project and client"; the focus went with it. The reason stays after another scan |
| 2 | Click its words | Its Details show its text |
| 3 | Rename the Kit and click **Update** | The gist has the new name, and lint as it was |

</details>
<details>
<summary>K226. A press on a row that went to its shared form takes it out</summary>

**Why:** the press would put this computer's copy in<br>
**Test:** `test_kits_page.py::test_a_press_on_a_row_that_went_to_its_shared_form_takes_it_out`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K225. Hold the mouse down on lint in the Kit while a file that may hold a secret comes into its folder | "Kept as shared" |
| 2 | Let the mouse go | lint is out; the focus is on its cell |

</details>
<details>
<summary>K227. A share that ends after the page was left is still this Kit</summary>

**Why:** the person would share again and have two gists<br>
**Test:** `test_kits_page.py::test_a_share_that_ends_after_the_page_was_left_is_still_this_kit`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | In a new Kit with review click **Share link**, hold the fake `gh`, go to the Library, let it answer | — |
| 2 | Go back to Kits | "1 of 1 included · Shared" and **Update**; the clipboard is as before; one gist |

</details>
<details>
<summary>K228. A Kit cleared while it is shared says and copies nothing</summary>

**Why:** a link for a Kit that is gone would come out of nowhere<br>
**Test:** `test_kits_page.py::test_a_kit_cleared_while_it_is_shared_says_and_copies_nothing`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | In a new Kit with review click **Share link**, hold the fake `gh`, go back, click **Codex** and **Clear and switch** | The card is gone |
| 2 | Let `gh` answer | No card and no words; the clipboard is as before |

</details>
<details>
<summary>K229. The sign-in command is copied from a button</summary>

**Why:** the person would have to find and type it<br>
**Test:** `test_kits_page.py::test_the_sign_in_command_is_copied_from_a_button`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | In a new Kit with review click **Share link** while `gh` is not signed in | "The GitHub CLI is not signed in."; the command is only in **Details**, which are closed |
| 2 | Click **Copy sign-in command** | The clipboard holds it; "Run this in your terminal, then try again." |
| 3 | The same when the browser refuses the clipboard | "Could not copy"; **Details** open with the command |
| 4 | Sign in and click **Share link** | **Update** shows; the button is gone |

</details>
<details>
<summary>K230. A Kit changed on GitHub is not overwritten</summary>

**Why:** someone else's change would be lost<br>
**Test:** `test_kits_page.py::test_a_kit_changed_on_github_is_not_overwritten`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K217. Change the gist on GitHub, add lint here and click **Update** | "Changed on GitHub since you opened it. No changes made."; the gist holds the other text; the Kit here is as it was |

</details>
<details>
<summary>K231. An update that is not certain is checked first</summary>

**Why:** a second press could write over what is there<br>
**Test:** `test_kits_page.py::test_an_update_that_is_not_certain_is_checked_first`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K217. Add lint and click **Update**; the fake `gh` writes and then fails | "Could not tell whether the update was saved."; the rows and **Update** are off |
| 2 | Go to the Library and back | The same |
| 3 | Click **Check on GitHub** while GitHub does not answer | "GitHub did not answer." comes after it; the rest is the same |
| 4 | Click it again | "Updated"; one update in all; the focus is on **Update** |

</details>
<details>
<summary>K234. A shared Kit in a narrow window</summary>

**Why:** a button would be out of sight<br>
**Test:** `test_kits_page.py::test_a_shared_kit_in_a_narrow_window`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K217. Give it a long name. In a window 1280 px wide | **Copy link** ends where the Kit's column ends |
| 2 | In a window 390 px wide | **Copy link**, the count, **Download** and **Update** are in the window; nothing scrolls sideways, also with **Details** open |

</details>
<details>
<summary>K235. A Kit of kept items alone works whole</summary>

**Why:** a Kit whose skills left this computer could not be used<br>
**Test:** `test_kits_page.py::test_a_kit_of_kept_items_alone_works_whole`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K217 with lint shared as files. Delete every skill and plugin of the client and click **Rescan** | lint stands alone under "Kept from this Kit" |
| 2 | **…** by **Copy link**, then **Open again** | "No local changes", with no question |
| 3 | Name it Team Kit and click **Download** | The file has the name and lint's text |
| 4 | Take lint out, go to the shelf and back | The card says "Changes not sent"; then "A Kit needs one item." |
| 5 | **Open again**, then **Open again** in the question | lint is back, with the saved name |

</details>
<details>
<summary>K236. This computer's copy is sent only after two presses</summary>

**Why:** a changed file would go to GitHub unseen<br>
**Test:** `test_kits_page.py::test_this_computers_copy_is_sent_only_after_two_presses`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K235, opened again. Change lint on disk and click **Rescan** | "Kept as shared · Local copy differs"; **Update** is off |
| 2 | Take lint out, turn **Include files** on, put lint in | "Files included"; the gist is as it was |
| 3 | Click **Update** | The gist holds the new text |

</details>
<details>
<summary>K237. A Kit changed on GitHub has two ways out</summary>

**Why:** the Kit could go nowhere<br>
**Test:** `test_kits_page.py::test_a_kit_changed_on_github_has_two_ways_out`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K230. Press **Share as new Kit** | "Link copied"; a second gist holds this Kit, the first is as it was |
| 2 | In another run press **Open again**, then **Cancel** | "Your changes here will be lost."; nothing was read; the focus is back on **Open again** |
| 3 | Press it again, then **Open again** in the question | The Kit is the one on GitHub, its name too |

</details>
<details>
<summary>K238. An update that cannot be checked leaves the draft</summary>

**Why:** the work here would be lost<br>
**Test:** `test_kits_page.py::test_an_update_that_cannot_be_checked_leaves_the_draft`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K231, and the check fails too. Open **…** | It has **Open on GitHub** only |
| 2 | Press **Keep editing** | "Could not tell whether the update was saved." stays; the focus is on **Open again** |
| 3 | Add lint and rename; go to the shelf and back | The card says "Changes not sent"; the draft is the same; **Update** is off |
| 4 | **Open again**, yes, and its read fails | The draft, **Open again** and **Share as new Kit** are there |
| 5 | Press **Share as new Kit** | A second gist holds the draft; nothing was written to the first |

</details>
<details>
<summary>K239. Keep editing during a second check brings the ways out back</summary>

**Why:** the two buttons would stay off<br>
**Test:** `test_kits_page.py::test_keep_editing_during_a_second_check_brings_the_ways_out_back`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K238. Press **Check on GitHub**, hold the fake `gh`, and press **Keep editing** | **Open again** and **Share as new Kit** are off; the rows take presses |
| 2 | Let `gh` answer | Both are on; the focus is still on **Open again** |

</details>
<details>
<summary>K240. Another account is said before a new share</summary>

**Why:** a Kit would go to an account nobody meant<br>
**Test:** `test_kits_page.py::test_another_account_is_said_before_a_new_share`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K217. Rename, sign `gh` in to another account, click **Update** | "The GitHub account changed. No changes made." and "A new Kit will use the current GitHub account." |
| 2 | Click **Share as new Kit** | The new gist is the other account's; the first is as it was |
| 3 | Sign in to the first account again. In a **New Kit** add review and click **Share link** | The same two sentences; no gist is made |
| 4 | Click **Share as new Kit** | The gist is the first account's |

</details>
<details>
<summary>K241. A name cannot be typed while Open again reads</summary>

**Why:** the letters would be lost<br>
**Test:** `test_kits_page.py::test_a_name_cannot_be_typed_while_open_again_reads`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K217. Rename, press **Open again** and yes, hold the fake `gh`, and type in the title | Nothing changes; the title is dim; the focus stays in the title |
| 2 | Let `gh` answer, then type | The title has the saved name, and takes the letters |

</details>
<details>
<summary>K242. The … menu works by keys</summary>

**Why:** a keyboard user could not open the gist<br>
**Test:** `test_kits_page.py::test_the_more_menu_by_keys`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K217. Press Enter on **…**, then Down, then Escape | **Open on GitHub** and **Open again**; after Escape the focus is on **…** |
| 2 | Enter twice | A new tab has the gist's address |
| 3 | Hold Enter on **…** | The menu opens, and nothing else |
| 4 | End, then Space | The Kit is opened again; the focus is on **…** |

</details>
<details>
<summary>K243. A Kit with no items can be opened again</summary>

**Why:** the shared Kit would be out of reach<br>
**Test:** `test_kits_page.py::test_a_kit_with_no_items_can_be_opened_again`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K217. Take the one item out | "A Kit needs one item." and **Open again**; **…** stays |
| 2 | Click **Open again**, then yes | The item is back; the button is gone |

</details>
<details>
<summary>K244. Each way out is pressed once</summary>

**Why:** one press would make two gists, or answer its own question<br>
**Test:** `test_kits_page.py::test_each_way_out_is_pressed_once`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K238 after **Keep editing**. Double click **Open again** | The question stands; nothing was read |
| 2 | Double click **Open again** in it | One read |
| 3 | Double click **Share as new Kit** | One new gist; the others are as they were |
| 4 | All again with Enter held down | The same |

</details>
<details>
<summary>K245. A kept item's words and the … menu in a narrow window</summary>

**Why:** the words would be cut, the menu out of the window<br>
**Test:** `test_kits_page.py::test_kept_words_and_the_menu_in_a_narrow_window`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K236 in a window 390 px wide | "Kept as shared · Local copy differs" is whole |
| 2 | Open **…** with a short name and a long one, 390 and 1280 px wide | The menu is in the window; nothing scrolls sideways |

</details>
<details>
<summary>K250. A gist that is not the Kit's is said before the Kit goes</summary>

**Why:** a gist that may be public would be forgotten unseen<br>
**Test:** `test_kits_page.py::test_a_gist_that_is_not_the_kits_is_said_before_the_kit_goes`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | In a new Kit with review click **Share link**, hold the fake `gh`, go back; the new gist comes out public | The card says "1 item" |
| 2 | Click **New Kit** | "Another change was detected. Review on GitHub." and **Open on GitHub** stand over "Clear this Kit and switch?" |
| 3 | Click **Cancel**, open the Kit, take review out, go back, click **New Kit** | The same |
| 4 | Click **Clear and switch** | An empty new Kit, with no such line |

</details>
<details>
<summary>K251. The head waits while a question stands</summary>

**Why:** a press there would drop the question, or say nothing<br>
**Test:** `test_kits_page.py::test_the_head_waits_while_a_question_stands`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K217. Rename, pick another project, press **Copy link** and **…** by mouse and by keys | Both are off; no menu; the question stays |
| 2 | Click **Cancel** | Both are on |
| 3 | **…**, **Open again**, then the same presses | The same under "Your changes here will be lost."; after **Cancel** the focus is on **…** |

</details>
<details>
<summary>K252. Copy link works while an answer comes under the press</summary>

**Why:** the press would do nothing and say nothing<br>
**Test:** `test_kits_page.py::test_copy_link_works_while_an_answer_comes_under_the_press`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K217 with lint added. Take lint out, hold the answer, hold the mouse down on **Copy link**, let the answer come, let the mouse go | "Link copied" |

</details>
<details>
<summary>K253. An open catalog closes when a share begins</summary>

**Why:** a public copy chosen then would be dropped with no word<br>
**Test:** `test_kits_page.py::test_an_open_catalog_closes_when_a_share_begins`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | In a new Kit with review and the private skill open **Choose a public copy…** from its row, then click **Share link** | The catalog closes; the focus is on **Share link** |
| 2 | The same from its Details | The same |

</details>
<details>
<summary>K254. Cancel after a mouse press gives the focus back</summary>

**Why:** in Safari the focus would be lost<br>
**Test:** `test_kits_page.py::test_cancel_after_a_mouse_press_gives_the_focus_back`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K230. Click **Open again**, then **Cancel** | The focus is on **Open again** |

</details>
<details>
<summary>K255. A new Kit's long name has the page's width</summary>

**Why:** the title would be cut with room beside it<br>
**Test:** `test_kits_page.py::test_a_new_kits_long_name_has_the_pages_width`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | In a new Kit with review type a name of 57 letters, in a window 1280 px wide | It is whole |
| 2 | Click **Share link** | It ends over the Kit's column |

</details>
<details>
<summary>K256. A long skill name wraps in the foot of a narrow window</summary>

**Why:** the reason would run out of the window<br>
**Test:** `test_kits_page.py::test_a_long_skill_name_wraps_in_the_foot_of_a_narrow_window`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | In a window 390 px wide share a skill whose name is 54 letters with no hyphen; the server refuses it | "… cannot be sent. Take it out." is whole |
| 2 | Rename the Kit | The count line says it, whole |

</details>
<details>
<summary>K257. A skill that came back does not say that it is away</summary>

**Why:** the row would say something that is not true any more<br>
**Test:** `test_kits_page.py::test_a_skill_that_came_back_does_not_say_that_it_is_away`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Share a Kit with lint as files. Delete lint's folder and rescan | "Kept as shared · Not in this project and client" |
| 2 | Put the folder back and rescan | lint is on its own row: "Kept as shared" |

</details>
<details>
<summary>K258. Another local copy is said before the reason</summary>

**Why:** the person would not know that theirs is another one<br>
**Test:** `test_kits_page.py::test_another_local_copy_is_said_before_the_reason`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Share a Kit with lint as files. Put a file with a token in lint's folder and rescan | "Kept as shared · Local copy differs"; **Update** is off |

</details>
<details>
<summary>K259. The head is off while only Clear Kit is offered</summary>

**Why:** a press there would say and do nothing<br>
**Test:** `test_kits_page.py::test_the_head_is_off_while_only_clear_kit_is_offered`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K217. Rename the Kit; Claude Code goes from this computer; rescan | **Clear Kit**; **Copy link** and **…** are off |
| 2 | Press both by mouse and by keys | No menu, and nothing is read from GitHub |

</details>
<details>
<summary>K260. A gist that is not the Kit's is said over Clear Kit</summary>

**Why:** a gist that may be public would be forgotten unseen<br>
**Test:** `test_kits_page.py::test_a_gist_that_is_not_the_kits_is_said_over_clear_kit`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | In a new Kit with review click **Share link**; the new gist comes out public. Claude Code goes from this computer; rescan | "Another change was detected. Review on GitHub." and **Open on GitHub** stand over **Clear Kit** |
| 2 | Click **Clear Kit** | The line goes |

</details>
<details>
<summary>K261. An open menu does nothing once a question stands</summary>

**Why:** the press would drop the question, or do what is not on screen<br>
**Test:** `test_kits_page.py::test_an_open_menu_does_nothing_once_a_question_stands`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K217. Rename the Kit, open **…**, go to another project by the address | "Clear this Kit and switch?" |
| 2 | Click **Open again** in the menu | The question stays; nothing is read from GitHub |
| 3 | The same with **Open on GitHub** | No page opens |

</details>
<details>
<summary>K58. A left-out pick turned off since still opens its Details</summary>

**Why:** the real reason and **Choose a public copy…** would be nowhere on the page<br>
**Test:** `test_kits_page.py::test_a_left_out_pick_turned_off_since_still_opens_its_details`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K23. Turn the private skill off for Claude Code and click **Rescan** | "Turned off here" and, beside it, "Left out · Source unknown"; no row moved |
| 2 | Click the second | Its Details offer **Choose a public copy…** |
| 3 | Click **Close**, then open them again | The focus was back on the words; they open |

</details>
<details>
<summary>K59. New rows after a read keep the focus</summary>

**Why:** a keyboard user would start again from the top<br>
**Test:** `test_kits_page.py::test_new_rows_after_a_read_keep_the_focus`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with review in and the focus on its cell. Add a skill to the home folder and rescan from another tab | The new row shows; the focus is still on review's cell |

</details>
<details>
<summary>K215. A kept item that moves in a read keeps the focus</summary>

**Why:** a keyboard user would start again from the top<br>
**Test:** `test_kits_page.py::test_a_kept_item_that_moves_in_a_read_keeps_the_focus`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22, lint kept from a shared Kit on its row, the focus on its cell or on its words. Delete lint's folder, or add a second lint, and rescan from another tab | lint stands under "Kept from this Kit"; the focus is on the same control there |
| 2 | The same with a kept skill that is not here, the focus on it under the heading; install it and rescan | It stands on its row; the focus is on the same control there |

</details>
<details>
<summary>K246. Details of a kept item that moves close to its new place</summary>

**Why:** Close would go to the top of the page<br>
**Test:** `test_kits_page.py::test_details_of_a_kept_item_that_moves_close_to_its_new_place`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K215. Open lint's Details, delete lint's folder and rescan from another tab | Details stay, with the focus |
| 2 | Press **Close** | The focus is on lint's words under "Kept from this Kit" |

</details>
<details>
<summary>K247. Details of a pick that goes back give the focus to its row</summary>

**Why:** the focus would go to the top of the page<br>
**Test:** `test_kits_page.py::test_details_of_a_pick_that_goes_back_give_the_focus_to_its_row`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K235, lint's Details open with the focus in them. Delete lint's folder and rescan from another tab | Details close; the focus is on lint's words under "Kept from this Kit" |

</details>
<details>
<summary>K248. A kept item beside a new pick moves the focus once</summary>

**Why:** a screen reader would first say the wrong item<br>
**Test:** `test_kits_page.py::test_a_kept_item_beside_a_new_pick_moves_the_focus_once`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K215, the focus on lint's cell. This computer's lint goes in too (by the test: no press does it) | The focus goes to the kept lint under "Kept from this Kit", and nowhere else on its way |

</details>
<details>
<summary>K249. A mouse held through a read keeps the focus</summary>

**Why:** the focus would be lost<br>
**Test:** `test_kits_page.py::test_a_mouse_held_through_a_read_keeps_the_focus`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K215. Hold the mouse down on lint's cell, delete its folder and rescan from another tab; let go | lint is out; the focus is on it under "Kept from this Kit" |
| 2 | The same, but let go beside it | lint is still in; the focus is on it there |
| 3 | The same on its words, then **Close** | The focus is on its words there |

</details>
<details>
<summary>K216. A group's button with nothing left gives the focus to the way back</summary>

**Why:** the focus would go with the button<br>
**Test:** `test_kits_page.py::test_a_groups_button_with_nothing_left_gives_the_focus_to_the_way_back`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22, every skill of **Other** kept from a shared Kit, and this computer's lint in beside the kept one. Press the button of **Other** by keys | This computer's lint is out; the button is gone; the focus is on **Kits** over the title |

</details>
<details>
<summary>K60. A row whose hidden copy was taken out keeps the focus</summary>

**Why:** the focus would be lost at the next read<br>
**Test:** `test_kits_page.py::test_a_held_row_taken_out_keeps_the_focus_after_a_read`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K46. Take the pick out by keys, add another skill to the home folder and rescan from another tab | The focus is still on the same cell |

</details>
<details>
<summary>K61. Include files takes the words of a refused press away</summary>

**Why:** the foot would not say what goes in as files<br>
**Test:** `test_kits_page.py::TestPastFifty::test_include_files_takes_the_words_of_a_refused_press_away`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K20 with one skill in. Click the button beside Testing | "1 selected. Choose up to 49 more." |
| 2 | Turn **Include files** on | "1 of 1 included · 1 as files" |

</details>
<details>
<summary>K62. The page never scrolls sideways</summary>

**Why:** a part of the page would be out of sight<br>
**Test:** `test_kits_page.py::TestLongName::test_no_sideways_scroll`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: a skill with a name of 60 letters. Open Kits at 390, 520, 1024 and 1280 px | No sideways scroll |
| 2 | Open its card, give the Kit a name of 60 letters, the same widths | No sideways scroll; the hover words of the cell are the full name |

</details>
<details>
<summary>K63. The foot stays in view in a long list</summary>

**Why:** **Download**, or the row in focus, would be out of sight<br>
**Test:** `test_kits_page.py::TestLongList::test_the_foot_stays_in_view_in_a_long_list`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: 40 skills of one kind. Open their card at 390 and at 1280 px, scroll to the end | **Download** is in view at the top and at the end |
| 2 | Go down the rows with Tab, then up with Shift+Tab | The control in focus is never under the foot or the top bar |

</details>
<details>
<summary>K190. A scan keeps the scroll away from the row in focus</summary>

**Why:** the page would jump back while a person reads another part of the list<br>
**Test:** `test_kits_page.py::TestLongList::test_a_scan_keeps_the_scroll_away_from_the_row_in_focus`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K63. Tab to a row, then scroll to the middle | The row is out of view |
| 2 | Let a scan end | The page is drawn again; the row still has the focus and the page does not scroll |

</details>
<details>
<summary>K181. A press at the page's end counts as a toast goes</summary>

**Why:** the page would move under the pointer and the press would be lost<br>
**Test:** `test_kits_page.py::TestPageEnd::test_a_press_at_the_pages_end_counts_as_a_toast_goes`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K63. **New Kit**; a toast shows; scroll to the end. Hold the mouse down near the top of the last plus until the toast has gone; let go | The item is in the Kit |

</details>
<details>
<summary>K64. A Kit is built and saved by keys only</summary>

**Why:** a person without a pointer could not make one<br>
**Test:** `test_kits_page.py::test_keys_only_build_and_download`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22. With Tab and Enter only: **Kits**, **New Kit**, review, the private skill | After each plus the focus is still on it |
| 2 | Open the private skill's Details, press Escape | The focus is back on its words |
| 3 | **Include files**, then **Download** | The file holds both |

</details>
<details>
<summary>K65. With reduced motion a pick changes at once</summary>

**Why:** the page would move for a person who asked for no motion<br>
**Test:** `test_kits_page.py::test_reduced_motion_changes_at_once`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K1 with reduced motion on. Start a **New Kit** and add a skill | Nothing on the page is animated; the check and the count are there |

</details>
<details>
<summary>K66. The foot has two rows in a narrow window</summary>

**Why:** **Download** would stand alone, the count in a column of single words<br>
**Test:** `test_kits_page.py::test_the_foot_has_two_rows_in_a_narrow_window`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K23 at 390 px | The count and **Select all**, then **Include files**, **Share link** and **Download** |

</details>
<details>
<summary>K67. What stands under a row is easy to press</summary>

**Why:** a line of 16 px is easy to miss<br>
**Test:** `test_kits_page.py::test_what_stands_under_a_row_takes_a_press_of_24_px`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K23, at 1280 and at 390 px. Press just over or under the words of the private skill, and its **Choose a public copy…** | Each takes the press over 24 px, and they do not overlap; rows still stand 62 px apart |

</details>
<details>
<summary>K195. A copy chosen from the row leaves the focus on it</summary>

**Why:** the focus would go with the button<br>
**Test:** `test_kits_page.py::test_a_copy_chosen_from_the_row_leaves_the_focus_on_it`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with lint in. On its row click **Choose a public copy…**, search and use the public lint | The panel closes; the request holds the choice; the row says "Left out · This public copy is not on this computer yet" |
| 2 | Look at the row | The button is gone, the focus is on lint's cell, still in the Kit, and the amber mark stands |

</details>
<details>
<summary>K196. A copy chosen after a rescan gave the row another one is not taken</summary>

**Why:** the choice would be for a copy the row no longer shows<br>
**Test:** `test_kits_page.py::test_a_copy_chosen_after_a_rescan_gave_the_row_another_one_is_not_taken`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with the project's own lint in. Find a public copy from its row; add a lint to the home folder and rescan | "Left out · Another copy with this name loads instead" |
| 2 | Click **Use for lint** | The panel closes; the choice is not sent; the row says the same |

</details>
<details>
<summary>K197. A rescan moves the focus from the row's button to its cell</summary>

**Why:** the focus would be lost<br>
**Test:** `test_kits_page.py::test_a_rescan_moves_the_focus_from_the_rows_button_to_its_cell`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K23, the focus on the row's **Choose a public copy…**. Rescan and hold it | The button goes; the focus is on the row's cell; no row moved |
| 2 | Let the scan end | The button is back; the focus stays; no row moved |

</details>
<details>
<summary>K198. Back during a rescan gives the focus to the row's cell</summary>

**Why:** the button that opened the catalog is not there then<br>
**Test:** `test_kits_page.py::test_back_during_a_rescan_gives_the_focus_to_the_rows_cell`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K23. Open the catalog from the row, rescan and hold it, press **Back** | The panel closes; the focus is on the row's cell |

</details>
<details>
<summary>K199. The mark between the cells follows the answer</summary>

**Why:** a check would say that a left-out skill goes<br>
**Test:** `test_kits_page.py::test_the_mark_between_the_cells_follows_the_answer`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22, the answer held. Add review and the private skill | A check on each |
| 2 | Let the answer in | The amber warning on the private skill, a check on review |
| 3 | Turn **Include files** on and hold the answer | The plain arrow on the private skill; no count |
| 4 | Let the answer in | A check |
| 5 | Turn it off, hold the answer, then let it in | The check, then the warning; both are still in the Kit |

</details>
<details>
<summary>K200. A failed answer marks nothing as in the file</summary>

**Why:** a check would say more than Kitden knows<br>
**Test:** `test_kits_page.py::test_a_failed_answer_marks_nothing_as_in_the_file`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K23. Make the next answer fail and turn **Include files** on | The server's words; the plain arrow on both rows; no count and no **Choose a public copy…** |

</details>
<details>
<summary>K201. A held row keeps a line for its button in a narrow window</summary>

**Why:** the rows under it would jump, or two presses overlap<br>
**Test:** `test_kits_page.py::test_a_held_row_keeps_a_line_for_its_button_in_a_narrow_window`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K23 at 390 px. Turn the private skill off for Claude Code, hold the export and click **Rescan** | "Turned off here"; no button; the plain arrow |
| 2 | Let the answer in | The button stands under both reasons; no row moved; it and the server's words each take a press over 24 px and overlap nothing |
| 3 | Turn **Include files** on | "Files included · 1 file"; no row moved |

</details>
<details>
<summary>K202. A press that closes the row's catalog keeps its own focus</summary>

**Why:** a second Enter would put the item back in the Kit<br>
**Test:** `test_kits_page.py::test_a_press_that_closes_the_rows_catalog_keeps_its_own_focus`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22. In a **New Kit** click **Select all** and open the catalog from the private skill's row | The catalog floats beside the page |
| 2 | By keys press **Clear selection**; the same again with the button of the group Other | The skill is out, the catalog closes, and the focus stays on the button that was pressed |

</details>
<details>
<summary>K203. Details name Include files only while it is off</summary>

**Why:** the words would point to a switch that is already on<br>
**Test:** `test_kits_page.py::test_details_name_include_files_only_while_it_is_off`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K23, the private skill's Details open | "Include files can add eligible skills as text." |
| 2 | Turn **Include files** on, with an answer that still leaves the skill out | "Left out · Source unknown" and "Kitden hasn't matched this item to a public source.", without that sentence |
| 3 | Turn it off | The sentence is back |

</details>
<details>
<summary>K204. Another pick does not restart the arrow of a fresh one</summary>

**Why:** the mark would jump or be drawn twice<br>
**Test:** `test_kits_page.py::test_another_pick_does_not_restart_the_arrow_of_a_fresh_one`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22, the answer held. Add review, and lint while review's arrow is on its way | review's arrow goes on from where it was and ends as a check |

</details>
<details>
<summary>K205. A press beside the catalog gives the focus to the row's cell</summary>

**Why:** the focus would be lost<br>
**Test:** `test_kits_page.py::test_a_press_beside_the_catalog_gives_the_focus_to_the_rows_cell`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K23 at 900 px. Open the catalog from the row, then rescan and hold it | The catalog stands over the page; the row's button is away |
| 2 | Press the shade beside the catalog | The catalog closes; the focus is on the row's cell |

</details>
<details>
<summary>K206. A file refused as a whole has no check</summary>

**Why:** a check would say that they are in a file<br>
**Test:** `test_kits_page.py::test_a_file_refused_as_a_whole_has_no_check`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K23. Add lint, with the answer for kept items that are too large by themselves: no item has a reason | "Too large for one Kit"; the plain arrow on review, lint and the private skill; no count |

</details>
<details>
<summary>K68. A row's own reason is whole in a narrow window</summary>

**Why:** a cut reason could be read only with a pointer<br>
**Test:** `test_kits_page.py::test_a_rows_own_reason_is_whole_in_a_narrow_window`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K46 at 390 px, both copies off, with a long reason | The reason wraps; none of it is cut |
| 2 | Take the pick out | No row moves |

</details>
<details>
<summary>K73. A picked plugin turned off since says what the server does</summary>

**Why:** the row would say a plugin on this computer is not installed<br>
**Test:** `test_kits_page.py::test_a_picked_plugin_turned_off_since_says_what_the_server_does`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with review and team-tools in. Turn the plugin off for Claude Code, hold the export and click **Rescan** | team-tools keeps its place in the Kit's column, with no words |
| 2 | Let the export go and click the row's words | The row never says "Not installed"; its Details say the same words and "Kitden hasn't matched this item to a public source.", with nothing about **Include files** |

</details>
<details>
<summary>K75. A scan that still runs when the event stream opens again keeps the Kit waiting</summary>

**Why:** a file made from the old setup could be saved or shared<br>
**Test:** `test_kits_page.py::test_a_stream_opened_again_in_a_scan_keeps_the_kit_waiting`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with review in. A scan starts outside this tab; the page's event stream breaks and opens again, or the tab was hidden for over a minute and comes back | No request goes; **Download** and **Share link** are off |
| 2 | The scan ends | One new request; both are on |

</details>
<details>
<summary>K76. A failed Rescan says so</summary>

**Why:** the old setup would look like the result of the scan<br>
**Test:** `test_kits_page.py::test_a_failed_rescan_says_so`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with review in. Click **Rescan** and answer it with an error; no scan failed on the server | "The scan failed. Showing the setup from before."; **Download** comes back on |
| 2 | Add lint | "1 of 2 included" |
| 3 | Click **Rescan** again; the scan works | No such words |

</details>
<details>
<summary>K77. Details name the file before Download</summary>

**Why:** a person would see the file's name only after saving it<br>
**Test:** `test_kits_page.py::test_details_name_the_file_before_download`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with review and the private skill in. Open the private skill's Details | Left out, with no **Technical details** |
| 2 | Open review's **Technical details** | The file's name, kitden-kit.json |
| 3 | Name the Kit Team Kit, then give a name of 61 letters | The fields stay open; kitden-kit-team-kit.json, then kitden-kit.json, as **Download** saves it |
| 4 | Name it Second and turn **Include files** on | Both items' Details show kitden-kit-second.json |
| 5 | Take review out and name the Kit Third | The private skill's Details show kitden-kit-third.json, as **Download** saves it |

</details>
<details>
<summary>K79. The first press after a return never takes the old file</summary>

**Why:** a text removed while the tab was away could be saved or shared<br>
**Test:** `test_kits_page.py::test_the_first_press_after_a_return_never_takes_the_old_file`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with review and lint in and **Include files** on, focus in the Kit's name. Hide the tab for over a minute, or break its event stream; change lint's text meanwhile, so that a scan runs; come back | The focus is still in the name |
| 2 | Press **Download**, or **Share link**, at once | Nothing is saved or sent |
| 3 | Press again when it is on | The file has lint's new text |

</details>
<details>
<summary>K80. A scan that fails elsewhere says so and keeps the file back</summary>

**Why:** a file could hold what the person just removed<br>
**Test:** `test_kits_page.py::test_a_scan_that_fails_elsewhere_says_so_and_keeps_the_file_back`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K79, lint's Details open. A scan this tab did not ask for fails | "The scan failed. Showing the setup from before.", once; **Download** and **Share link** are off |
| 2 | Wait until the toast is gone | The foot and lint's Details say the same words; no progress bar |
| 3 | Add the private skill, then take it out | Both stay off |
| 4 | Change lint's text; the scan works | **Download** saves the new text; the words are gone |

</details>
<details>
<summary>K81. Each tab says a failed scan once</summary>

**Why:** the tab that pressed **Rescan** would say it twice, and another tab not at all<br>
**Test:** `test_kits_page.py::test_each_tab_says_a_failed_scan_once`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Two tabs, one with a Kit of review. Click **Rescan** there while the scan fails | Each tab says so once; **Download** and **Share link** are off |
| 2 | Reload the other tab | It says so again |
| 3 | Click **Rescan** again; the scan works | **Download** is on |

</details>
<details>
<summary>K82. A scan the event stream did not tell of keeps the file back</summary>

**Why:** a file made from the old setup could be saved while a scan runs<br>
**Test:** `test_kits_page.py::test_a_scan_the_stream_did_not_tell_of_keeps_the_file_back`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K79. Hide the tab for over a minute, start a slow scan and come back while the new event stream is held | **Download** and **Share link** are off, also after the reads end |
| 2 | Let the stream open: in the scan, after it, or after it but before the Kit's answer comes | When the scan is over, **Download** saves lint's new text |

</details>
<details>
<summary>K83. A press held while the file changes takes nothing</summary>

**Why:** the person has not seen the text that came under the press<br>
**Test:** `test_kits_page.py::test_a_press_held_while_the_file_changes_takes_nothing`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K79. Hold the mouse down on **Download**, or on **Share link**; change lint's text and wait until the button is on again | — |
| 2 | Let the mouse go | Nothing is saved or sent |
| 3 | Press again | The file has the new text |

</details>
<details>
<summary>K84. Rescan brings the file back when the event stream is dead</summary>

**Why:** both buttons would stay off until a reload, which ends the Kit<br>
**Test:** `test_kits_page.py::test_rescan_brings_the_file_back_when_the_stream_is_dead`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with review in. A scan starts, and the event stream ends for good | **Download** is off |
| 2 | Click **Rescan** | **Download** and **Share link** are on; the line under the top bar stops |

</details>
<details>
<summary>K85. A press on a row's words opens Details when a read begins under it</summary>

**Why:** the press would do nothing<br>
**Test:** `test_kits_page.py::test_a_press_on_a_rows_words_opens_details_when_a_read_begins_under_it`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with review and lint in. Hold the mouse down on lint's words while a slow scan starts, then let go | lint's Details open and wait; they do not say the old words |
| 2 | Close them and press where the words were | Nothing opens |
| 3 | The scan ends; click lint's words | Its Details say the words |

</details>

</details>

<details>
<summary><b>An opened Kit</b> · 105</summary>

<details>
<summary>K86. An opened Kit keeps every row in file order</summary>

**Why:** a person would read a shorter or reordered list than the file holds<br>
**Test:** `test_kits_opened.py::test_an_opened_kit_keeps_every_row_in_file_order`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the medium sample with a second brandkit in atlas, and a Kit file of four skills, a plugin and a server. Open Kits in atlas, click **Open a Kit…** and pick the file | "Compare a Kit" with six rows in file order; brandkit says "Multiple copies" and why, the plugin "Review separately", the server "Check access"; each has the icon of its kind, which says the kind aloud; focus on **Kits** over the title |
| 2 | Look at the requests and the rows | One comparison was sent, as JSON, with the file's text as written; nothing in the rows can be pressed, no Add, Preview or Install button, nothing in preview; their words can be selected |

</details>
<details>
<summary>K87. Each status has its look</summary>

**Why:** a different skill would look the same as yours, or a doubt like a fact<br>
**Test:** `test_kits_opened.py::test_each_status_has_its_look`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86; the answer holds a row of each status and one the page does not know | Already here and Same files have an equal sign; Different source, Local edits and Yours differs a not-equal sign with amber words; Multiple copies, Off and Cannot verify a warning mark with amber words; each other one, the unknown too, only words. Each sign and mark says its status aloud. A name with HTML in it, the Kit's or a row's, shows as text |

</details>
<details>
<summary>K88. A place that cannot be read says so on every row</summary>

**Why:** rows would look missing where nothing was compared<br>
**Test:** `test_kits_opened.py::test_an_unavailable_place_says_so_on_every_row`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86; the answer says that Codex's files could not be read | Each of the six rows says "Unavailable" and why; no sign |

</details>
<details>
<summary>K89. Another client compares again and leaves the shelf's client</summary>

**Why:** a look at another client would change what the shelf shows<br>
**Test:** `test_kits_opened.py::test_another_client_compares_again_and_leaves_the_shelfs_client`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86, the file open. Click **Codex** while the answer is held back | Three empty rows; Codex is pressed and keeps the focus |
| 2 | The answer comes | Six rows for Codex; the column says Codex |
| 3 | Click **Kits** over the title | The shelf is on Claude Code; focus on **Open a Kit…** |

</details>
<details>
<summary>K90. An opened Kit does not clear the one being built</summary>

**Why:** a person would lose their picks by reading a file<br>
**Test:** `test_kits_opened.py::test_an_opened_kit_does_not_clear_the_one_being_built`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86. Click **New Kit**, put two items in, click **Kits** over the title | The Kit's card says 2 items |
| 2 | Open the file, click **Codex**, go back | The card still says 2 items; no question; the shelf is on Claude Code |

</details>
<details>
<summary>K91. A cancelled pick leaves the shelf</summary>

**Why:** closing the file picker would open an empty page<br>
**Test:** `test_kits_opened.py::test_a_cancelled_pick_leaves_the_shelf`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86. Click **Open a Kit…** and pick no file | The shelf stays; nothing is sent |

</details>
<details>
<summary>K92. A file over 2 MiB is refused before it is sent</summary>

**Why:** a wrong file would be read whole and sent<br>
**Test:** `test_kits_opened.py::test_a_file_over_2_mib_is_refused_before_it_is_sent`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86. Open a file of more than 2 MiB | "The file is larger than 2 MiB." in amber, no rows; nothing is sent |

</details>
<details>
<summary>K93. A slow file opens only where it was picked</summary>

**Why:** a file would open over other work, or for another project<br>
**Test:** `test_kits_opened.py::test_a_slow_file_opens_only_where_it_was_picked`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86. Pick the file; its read waits. Then one of: pick another file; go to the Library and back; **New Kit** and back; another project and back; another client and back | The shelf shows |
| 2 | The first file's read ends, once well and once badly | The shelf stays, the focus does not move, nothing is sent |
| 3 | After another pick: that file's read ends | That file opens |

</details>
<details>
<summary>K94. Leaving an opened Kit keeps nothing</summary>

**Why:** what someone sent would stay in the browser<br>
**Test:** `test_kits_opened.py::test_leaving_an_opened_kit_keeps_nothing`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86, the file open. Click **Kits** over the title | The shelf; no word of the Kit in the address, the history or the browser's storage |
| 2 | Open the file again, go to the Library and back to Kits | The same |

</details>
<details>
<summary>K95. A client with nothing can still open a Kit</summary>

**Why:** the person who needs a Kit most could not open one<br>
**Test:** `test_kits_opened.py::test_a_client_with_nothing_can_still_open_a_kit`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86, with no plugin or skill in the client | "No plugins or skills here." and only **Open a Kit…** |
| 2 | Open the file | Six rows |

</details>
<details>
<summary>K96. A rescan compares again by itself</summary>

**Why:** an opened Kit would go on showing yesterday's setup<br>
**Test:** `test_kits_opened.py::test_a_rescan_compares_again_by_itself`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86, the file open. Click **Rescan** | The rows are compared again with no press and end up not faded, as the last answer gives them; the same rows were not drawn again |

</details>
<details>
<summary>K97. A comparison from before a scan is never current</summary>

**Why:** an answer of the old setup would look like one of now<br>
**Test:** `test_kits_opened.py::test_a_comparison_from_before_a_scan_is_never_current`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: a sandbox home, the file open in website. Click **Codex** and hold its answer; a slow scan starts; the answer comes | Six rows, faded, as long as the scan runs |
| 2 | The scan ends | The rows are compared again and are not faded |

</details>
<details>
<summary>K98. A scan the event stream did not tell of keeps the rows old</summary>

**Why:** a comparison made in a scan would look current<br>
**Test:** `test_kits_opened.py::test_a_scan_the_stream_did_not_tell_of_keeps_the_rows_old`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K97, with no event stream. A slow scan runs; click **Compare again** | The rows are faded and stay so |
| 2 | The scan ends; click **Compare again** | The rows are not faded; the button keeps the focus |

</details>
<details>
<summary>K99. A tab that comes back marks the rows old at once</summary>

**Why:** a person who returns would act on rows of an hour ago<br>
**Test:** `test_kits_opened.py::test_a_tab_that_comes_back_marks_the_rows_old_at_once`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K97. Hide the tab for over a minute; a skill of the Kit is added by hand. Show the tab, once while the scan runs and once after it, with the event stream held | The rows fade in the same moment; in the scan they stay faded |
| 2 | The scan is over and the page has read again | The rows are not faded; the skill is not Missing any more |

</details>
<details>
<summary>K100. A failed scan is said until a good one</summary>

**Why:** a person would think the rows are of now<br>
**Test:** `test_kits_opened.py::test_a_failed_scan_is_said_until_a_good_one`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K97. A scan fails | A toast, and by the title "The scan failed. Showing the setup from before.", which stays when the toast is gone; six faded rows, no progress bar |
| 2 | Click **Compare again** | The words stay |
| 3 | Click **Rescan**; the scan is good | The words go; the rows are not faded |

</details>
<details>
<summary>K101. An older answer never replaces the newer rows</summary>

**Why:** one client's rows would show under another's name<br>
**Test:** `test_kits_opened.py::test_an_older_answer_never_replaces_the_newer_rows`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86. Open the file while the first answer is held; click **Codex** | Three empty rows, then six rows for Codex |
| 2 | The first answer comes; click **Cursor** | No row of the first answer ever shows; six rows for Cursor |

</details>
<details>
<summary>K102. Replace file takes the old rows at once</summary>

**Why:** one Kit's rows would show under another Kit's name<br>
**Test:** `test_kits_opened.py::test_replace_file_takes_the_old_rows_at_once`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86, with a named Kit open. Click **Replace file…** and pick no file | Nothing changes |
| 2 | Pick a file with a repeated field; its read waits | The rows, the name and **Compare again** go at once; focus stays on **Replace file…** |
| 3 | The read ends | "The top level repeats a field." in amber, no rows |
| 4 | Pick a file with bad bytes | "The file is not valid UTF-8." in amber; nothing is sent |
| 5 | Pick the named Kit, then one with no name | Six rows each time; the title is the name, then "Compare a Kit" |

</details>
<details>
<summary>K103. A slow replacement does not follow another project</summary>

**Why:** a late file would open for a project it was not picked for<br>
**Test:** `test_kits_opened.py::test_a_slow_replacement_does_not_follow_another_project`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86, the file open. Pick another with **Replace file…**; its read waits. Go to another project and back, or to another client and back | The first Kit's rows come back each time |
| 2 | The late read ends, once well and once badly | The first Kit's rows stay; the late file is never sent |

</details>
<details>
<summary>K104. Another project is followed and a built Kit waits</summary>

**Why:** a change of project would lose the picks, or show rows of the old project<br>
**Test:** `test_kits_opened.py::test_another_project_is_followed_and_a_built_kit_waits`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86. Put two items in a New Kit, go back, open the file, pick the project web | The rows are web's; no question and no toast |
| 2 | Pick **All projects** | "Choose a project.", no rows; nothing is sent |
| 3 | Click **Kits** over the title | "Clear this Kit and switch?" with the focus on its first button |
| 4 | Click **Cancel** | The project is atlas; the Kit's card says 2 items |

</details>
<details>
<summary>K105. Back with All projects keeps the focus on the page</summary>

**Why:** a person on keys would start again from the top of the window<br>
**Test:** `test_kits_opened.py::test_back_with_all_projects_keeps_the_focus_on_the_page`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86, the file open. Pick **All projects**, click **Kits** over the title | "Choose a project." with no cards; the focus is on the page's content |

</details>
<details>
<summary>K106. A lost client says the server's words and another can be chosen</summary>

**Why:** one client that is off would end the comparison with no reason<br>
**Test:** `test_kits_opened.py::test_a_lost_client_says_the_servers_words_and_another_can_be_chosen`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86, the file open; the server refuses Codex. Click **Codex** | "Codex is turned off in Kitden." in amber, no rows |
| 2 | Click **Compare again** | The same words; there is no **Try again** |
| 3 | Click **Cursor** | Six rows |

</details>
<details>
<summary>K107. A file read while the question shows is dropped</summary>

**Why:** the question would go away with no answer<br>
**Test:** `test_kits_opened.py::test_a_file_read_while_the_question_shows_is_dropped`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86. Put two items in a New Kit, go back, pick the file; its read waits. Click **Codex** | "Clear this Kit and switch?" |
| 2 | The read ends | The question stays with the focus; nothing is sent |
| 3 | Click **Cancel** | The shelf, with the Kit's 2 items; the file does not open |

</details>
<details>
<summary>K108. A file read during a press waits for it</summary>

**Why:** the press would be lost, or the file would open over a new Kit<br>
**Test:** `test_kits_opened.py::test_a_file_read_during_a_press_waits_for_it`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86. Pick the file; its read waits. Hold the mouse down on the title; the read ends | The shelf stays; nothing is sent |
| 2 | Let the mouse go | The file opens |
| 3 | The same with the mouse on **New Kit** | A new Kit starts and the file does not open |

</details>
<details>
<summary>K109. A comparison that ends during a press is drawn after it</summary>

**Why:** a button under the mouse would be replaced and its press lost<br>
**Test:** `test_kits_opened.py::test_a_comparison_that_ends_during_a_press_is_drawn_after_it`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86, the file open. Click **Codex** while the answer is held; hold the mouse down; the answer comes | Three empty rows stay |
| 2 | Let the mouse go | Six rows for Codex |

</details>
<details>
<summary>K110. A failed scan stays said while another client or project is compared</summary>

**Why:** the warning would go away while the setup is still old<br>
**Test:** `test_kits_opened.py::test_a_failed_scan_stays_said_while_another_place_is_compared`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: sandbox A, a Kit file open in website; a scan fails | "The scan failed. Showing the setup from before." |
| 2 | Click **Codex**, or pick api in the top bar, while the answer is held; the answer comes | Three empty rows, then faded rows; the words never go |

</details>
<details>
<summary>K111. A read after a failed scan is busy at once</summary>

**Why:** a screen reader would not hear that new rows are on their way<br>
**Test:** `test_kits_opened.py::test_a_read_after_a_failed_scan_is_busy_at_once`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K110, the scan failed | The rows are faded and not busy |
| 2 | The page reads the setup | The rows are busy in the same moment, and not busy after it |

</details>
<details>
<summary>K112. A Kit that comes back keeps its name</summary>

**Why:** the Kit on screen would look like one with no name<br>
**Test:** `test_kits_opened.py::test_a_kit_that_comes_back_keeps_its_name`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86 with a file named Ours. Click **Replace file…** and pick another; its read waits | "Compare a Kit" |
| 2 | Pick **All projects**, then web | The title is Ours both times |

</details>
<details>
<summary>K113. Only Missing skills have a plus and a pick asks nothing</summary>

**Why:** a person could pick what cannot be added<br>
**Test:** `test_kits_opened.py::test_only_missing_skills_have_a_plus_and_a_pick_asks_nothing`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the medium sample and a Kit of two public skills (tidy, fmt), a plugin and a server; GitHub answers from a table. Open the file in atlas on Codex; the file also has a skill with the same files here and one with two copies here | A plus for tidy and fmt only; **Check selected sources** is off |
| 2 | Click tidy's plus | It is pressed and the arrow is a check; **Check selected sources** is on; nothing is sent |
| 3 | Click it again | Not pressed; the button is off |

</details>
<details>
<summary>K114. The notice comes before GitHub and Cancel sends nothing</summary>

**Why:** Kitden would go online with no yes<br>
**Test:** `test_kits_opened.py::test_the_notice_comes_before_github_and_cancel_sends_nothing`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the medium sample and a Kit of two public skills (tidy, fmt), a plugin and a server; GitHub answers from a table. Open the file in atlas on Codex, pick tidy and fmt, click **Check selected sources** | "2 sources to check. Kitden will contact GitHub to check the selected public revisions."; Technical details hold the repository, the commit and both paths |
| 2 | Click **Cancel** | The notice goes; nothing is sent; both stay picked |
| 3 | Click **Check selected sources**, then **Check** | One request with rows 1 and 2; GitHub is asked only for these two; both say Checked |

</details>
<details>
<summary>K115. Select all picks only the Missing skills</summary>

**Why:** a person would check too much or too little<br>
**Test:** `test_kits_opened.py::test_select_all_picks_only_the_missing_skills`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K113, with one more skill that the file carries. Click **Select all** | Three are picked; the button says **Clear selection** |
| 2 | Click it, click **Select all** again, then **Check selected sources** and **Check** | The notice counts 2 sources; the request has the three rows |
| 3 | Put the third skill in the project by hand and click **Rescan** | Its row has no plus; the other two stay picked |
| 4 | Replace the file with one that has nothing Missing | **Select all** and **Check selected sources** are off |

</details>
<details>
<summary>K116. Only the picked reference is asked from GitHub</summary>

**Why:** GitHub would hear of a skill nobody picked<br>
**Test:** `test_kits_opened.py::test_only_the_picked_reference_is_asked_from_github`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the medium sample and a Kit of two public skills (tidy, fmt), a plugin and a server; GitHub answers from a table. Open the file in atlas on Codex, pick tidy, check it | "1 source to check."; GitHub is asked for tidy only; fmt's row does not change |

</details>
<details>
<summary>K117. A checked row's Details show what would be added</summary>

**Why:** a person would add files they have not seen<br>
**Test:** `test_kits_opened.py::test_a_checked_rows_details_show_what_would_be_added`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the medium sample and a Kit of two public skills (tidy, fmt), a plugin and a server; GitHub answers from a table. Open the file in atlas on Codex, **Select all**, check them | "A check shows which files would be added, not whether they are safe."; Details are folded |
| 2 | Open both Details | Each starts with the skill's name, then where it is added, who reads it and a link to its commit; fmt lists "run.sh · Script" and says that only the start of SKILL.md is shown |

</details>
<details>
<summary>K118. A skill the file carries is checked at once, offline</summary>

**Why:** a person would be asked about GitHub for no reason<br>
**Test:** `test_kits_opened.py::test_a_skill_the_file_carries_is_checked_at_once_offline`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114 with a file that only carries two skills. **Select all**, **Check selected sources** | Both say Checked; no word of GitHub shows and GitHub is not asked |
| 2 | Open both Details | The file's exact text, "Kit file" as the source; the one with a command says that Claude Code can run commands from it by itself |

</details>
<details>
<summary>K119. A failed check beside a passed one says why</summary>

**Why:** a person would not know which skill stops the add<br>
**Test:** `test_kits_opened.py::test_a_failed_check_beside_a_passed_one_says_why`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, but fmt's commit is not on GitHub. Check both | tidy says Checked; fmt says "GitHub has no public copy of this skill at this commit."; no **Preview** |
| 2 | Click fmt's plus and check again | Only tidy is asked for, and says Checked |
| 3 | **Preview (1)** | Only tidy is in preview |

</details>
<details>
<summary>K120. A read that a newer one overtook is ignored</summary>

**Why:** a good check would be lost for nothing<br>
**Test:** `test_kits_opened.py::test_a_read_that_a_newer_one_overtook_is_ignored`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, tidy picked. A read of the setup waits; a second one ends; check tidy | Checked |
| 2 | The first read ends | Checked stays; the Kit is not compared again |

</details>
<details>
<summary>K121. A read ends the notice and drops a check on its way</summary>

**Why:** an old answer would stand on new rows<br>
**Test:** `test_kits_opened.py::test_a_read_ends_the_notice_and_drops_a_check_on_its_way`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, tidy picked, the notice up. Click **Rescan** | The notice goes; nothing is sent; tidy stays picked |
| 2 | Click **Check selected sources** and **Check** while the answer is held; click **Rescan**; the answer comes | No Checked; tidy stays picked |

</details>
<details>
<summary>K122. A scan the page did not hear of stops the check</summary>

**Why:** GitHub would be asked for a comparison that is already old<br>
**Test:** `test_kits_opened.py::test_a_scan_the_page_did_not_hear_of_stops_the_check`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: sandbox B, the Kit open on Codex, tidy picked, the notice up, the event stream held; a scan starts | The notice stays: the page does not know |
| 2 | Click **Check** | One request, which says that a scan runs; GitHub is not asked; the rows fade; tidy stays picked |
| 3 | The scan ends. Click **Compare again**, **Check selected sources**, **Check** | GitHub is asked for tidy, which says Checked |

</details>
<details>
<summary>K123. A press that a read crosses</summary>

**Why:** a press would act on rows the person has not seen<br>
**Test:** `test_kits_opened.py::test_a_press_that_a_read_crosses`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, and a skill the file carries. Hold the mouse, or Space, down on its plus; the setup is read; let go | It is picked |
| 2 | The same on **Check selected sources** | Nothing is sent |
| 3 | Pick tidy instead; with the notice up, the same on **Check** | Nothing is sent; the notice is gone; the next press works |

</details>
<details>
<summary>K124. A step that was off at the press does nothing</summary>

**Why:** a button that turns on under the mouse would act<br>
**Test:** `test_kits_opened.py::test_a_step_that_was_off_at_the_press_does_nothing`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, tidy picked. Click **Compare again** while the answer is held; mouse down on **Check selected sources**; the answer comes; mouse up | No notice |
| 2 | Click it | The notice |

</details>
<details>
<summary>K125. A held Enter stops at the notice</summary>

**Why:** one long press would go past the notice to GitHub<br>
**Test:** `test_kits_opened.py::test_a_held_enter_stops_at_the_notice`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, tidy picked. Hold Enter down on **Check selected sources** | The notice, focus on **Check**; nothing is sent |
| 2 | Let go and press Enter | tidy says Checked |

</details>
<details>
<summary>K126. A double click stops at the notice</summary>

**Why:** the second click would land on Check before the notice is read<br>
**Test:** `test_kits_opened.py::test_a_double_click_stops_at_the_notice`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114 in a low window, tidy picked. Double-click **Check selected sources** where **Check** comes | The notice; nothing is sent |
| 2 | Click **Check** | tidy says Checked |

</details>
<details>
<summary>K127. A filled tray keeps the Kit out</summary>

**Why:** a Kit's skills would mix with another change<br>
**Test:** `test_kits_opened.py::test_a_filled_tray_keeps_the_kit_out`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, tidy picked. Another change joins the preview: before the file is opened, under the notice, under a held press on **Check**, or while the check is out | "Apply or cancel the changes in preview first." and no step button; no new request; the other change stays as it was |
| 2 | Click **Cancel** in the preview | The step, or what the check said, is back; once tidy is checked, **Preview (1)** can be pressed |

</details>
<details>
<summary>K128. A slow check hands the focus to the preview</summary>

**Why:** a person on keys would lose their place<br>
**Test:** `test_kits_opened.py::test_a_slow_check_hands_the_focus_to_the_preview`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, tidy picked. By keys: **Check selected sources**, **Check**; the answer is held | **Check** and **Cancel** take no press; the focus stays on **Check**; Enter sends nothing more |
| 2 | The answer comes | tidy says Checked; the focus is on **Preview (1)** |

</details>
<details>
<summary>K129. Two long names can be told apart at 390 px</summary>

**Why:** a person would pick the wrong skill of two<br>
**Test:** `test_kits_opened.py::test_two_long_names_can_be_told_apart_at_390`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114 with two skills whose names differ only at the end and a server with a long name, on a touch screen 390 px wide | Each name shows whole in its cell; no sideways scroll |
| 2 | Tap **Select all**, **Check selected sources** | The same under the notice; the words stand over the buttons |
| 3 | Tap **Check** and open both Details | The same; each starts with the whole name |

</details>
<details>
<summary>K130. The project changes at 390 px while a Kit is open</summary>

**Why:** a phone-wide window could not follow another project<br>
**Test:** `test_kits_opened.py::test_the_project_changes_at_390_while_a_kit_is_open`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86 at 390 px, the file open. Pick web in the top bar | web's rows; the Kit stays open; no sideways scroll |

</details>
<details>
<summary>K131. A pick keeps the focus and the other rows</summary>

**Why:** a person on keys would start over after each pick<br>
**Test:** `test_kits_opened.py::test_a_pick_keeps_focus_and_the_other_rows_nodes`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114. Press Space on fmt's plus | Picked; the focus stays; no row is drawn again |
| 2 | The setup is read | The same |

</details>
<details>
<summary>K132. A focused row that is here now hands the focus on</summary>

**Why:** the focus would fall to the top of the page<br>
**Test:** `test_kits_opened.py::test_a_focused_row_that_is_here_now_hands_the_focus_on`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, focus on tidy's plus. The setup is read and tidy is here now | The focus is on fmt's plus |

</details>
<details>
<summary>K133. The demo never checks a source</summary>

**Why:** the demo would go online<br>
**Test:** `test_kits_opened.py::test_the_demo_never_checks_a_source`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86, the file open | No plus, no foot, no word of GitHub; nothing is sent |

</details>
<details>
<summary>K134. A held Enter keeps what an offline check said</summary>

**Why:** one long press would drop the result and change the picks<br>
**Test:** `test_kits_opened.py::test_a_held_enter_keeps_what_an_offline_check_said`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, and a skill the file carries, picked. Hold Enter down on **Check selected sources** | The skill says Checked and stays the only one picked; one request, and GitHub is not asked |
| 2 | Let go and press Enter on **Preview (1)** | The skill says In preview |

</details>
<details>
<summary>K135. A held key presses a plus once</summary>

**Why:** a skill would be picked and let go again and again<br>
**Test:** `test_kits_opened.py::test_a_held_key_presses_a_plus_once`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114. Hold Enter, or Space, down on tidy's plus; let go | It is pressed once: tidy is picked |
| 2 | Press the key again | tidy is not picked |

</details>
<details>
<summary>K136. A held Enter stops before Apply</summary>

**Why:** one long press would write a client's settings unseen<br>
**Test:** `test_kits_opened.py::test_a_held_enter_stops_before_apply`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, one skill, or two, picked and checked. Hold Enter down on **Preview (N)** | The preview comes and the focus is on **Apply** (**Apply all**); nothing is written |
| 2 | Let go and press Enter | One Apply; **Undo** |

</details>
<details>
<summary>K137. Check, Preview, Apply and Undo</summary>

**Why:** the skills of a Kit would not arrive, or not go away again<br>
**Test:** `test_kits_opened.py::test_check_preview_apply_and_undo`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, both skills picked and checked. Click **Preview (2)** | Both rows say In preview; focus on **Apply all**; no file is written |
| 2 | Press Enter | Only the files of the two skills are added; both rows turn to Already here by themselves; the preview never says that it went stale; the focus is never lost |
| 3 | In **Changes** click **Undo** | The home is as it was, byte for byte |

</details>
<details>
<summary>K138. Cancel in the preview writes nothing</summary>

**Why:** a person would have to check the sources again<br>
**Test:** `test_kits_opened.py::test_cancel_in_the_tray_writes_nothing_and_the_rows_stay_checked`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, both skills picked, checked and in preview. Click **Cancel all** | Both rows say Checked; **Preview (2)** is back; no second check; no file is written |

</details>
<details>
<summary>K139. Undo from the toast makes the row Missing again</summary>

**Why:** the page would show a skill that is gone<br>
**Test:** `test_kits_opened.py::test_undo_from_the_toast_makes_the_rows_missing_again`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, tidy picked and checked. **Preview (1)**, **Apply**, then **Undo** in the toast | tidy has its plus again and is not picked; the home is as it was |

</details>
<details>
<summary>K140. A press on Preview that a read crosses adds nothing</summary>

**Why:** a change would be prepared for a setup the person has not seen<br>
**Test:** `test_kits_opened.py::test_a_preview_held_while_the_setup_is_read_adds_nothing`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, tidy picked and checked. Hold the mouse, or Space, down on **Preview (1)**; a scan runs to its end; let go | Nothing is asked and nothing is in preview; tidy stays picked; **Check selected sources** is back |

</details>
<details>
<summary>K141. A slow preview keeps its button and the focus</summary>

**Why:** a person on keys would lose their place or ask twice<br>
**Test:** `test_kits_opened.py::test_a_slow_preview_keeps_its_button_and_the_focus`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, tidy picked and checked. Press Enter on **Preview (1)** while the answer is held; press Enter and click again | The button stays, takes no press and keeps the focus; one request |
| 2 | The answer comes | Focus on **Apply**; after a refusal its words show and the focus is on **Check selected sources** |

</details>
<details>
<summary>K142. A late preview answer does not take the focus</summary>

**Why:** an Enter meant for another place would apply a change<br>
**Test:** `test_kits_opened.py::test_a_late_preview_answer_does_not_take_the_focus`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, tidy picked and checked. Click **Preview (1)** while the answer is held; choose another file, or another project, or go back to the shelf; the answer comes | The preview names tidy, Codex and atlas; the focus stays where the person put it |

</details>
<details>
<summary>K143. A preview goes only for the comparison on screen</summary>

**Why:** an old check would be used for another place<br>
**Test:** `test_kits_opened.py::test_a_preview_goes_only_for_the_comparison_on_screen`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, tidy picked and checked. Click **Rescan**, or choose another client, or another file | **Preview (1)** is gone; after **Rescan** tidy stays picked |
| 2 | Pick tidy if it is not picked, and check it | **Preview (1)** is back |

</details>
<details>
<summary>K144. The preview keeps the first Kit's adds when another file comes</summary>

**Why:** two Kits would mix in one change<br>
**Test:** `test_kits_opened.py::test_the_tray_keeps_the_first_kits_adds_when_another_file_comes`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, tidy picked and checked and in preview. Choose another file and pick its fmt | "Add tidy to Codex" stays; the foot says "Apply or cancel the changes in preview first." |
| 2 | Click **Apply** | Only tidy is added, for Codex in atlas; fmt can be checked |

</details>
<details>
<summary>K145. An Apply after the place changed writes nothing</summary>

**Why:** a skill would be added beside one of the same name<br>
**Test:** `test_kits_opened.py::test_an_apply_after_the_place_changed_writes_nothing`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, both skills picked, checked and in preview. Another tidy is put in the project by hand. Click **Apply all** | "Nothing was changed" and why; both changes stay, with **Preview again**; both skills stay picked, with no **Preview**; no file is written |

</details>
<details>
<summary>K146. A row refused at the preview says so on that row</summary>

**Why:** a person would not know which skill stops the add<br>
**Test:** `test_kits_opened.py::test_a_row_refused_at_preview_says_so_on_that_row`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, both skills picked and checked. Kitden's copy of tidy goes. Click **Preview (2)** | tidy says "Check this skill's source again."; fmt says Checked; nothing is in preview |
| 2 | Check both again; or let tidy go and check fmt | **Preview (2)**; or **Preview (1)** and "Add fmt to Codex" |

</details>
<details>
<summary>K147. An opened Kit works by keys only</summary>

**Why:** a person without a mouse could not add a skill<br>
**Test:** `test_kits_opened.py::test_an_opened_kit_works_by_keys_only`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114 on All projects. By keys: pick atlas in the top bar, **Open a Kit…**, the file, **Codex**, tidy's plus | **Open a Kit…** comes only with the project; the focus stays on the plus |
| 2 | **Check selected sources**, **Cancel**, again, **Check**, **Preview (1)** | The focus goes to each next button, at last to **Apply** |
| 3 | Shift+Tab to **Cancel**, Enter; then the back link | Nothing is in preview; tidy says Checked; focus on **Open a Kit…** |

</details>
<details>
<summary>K148. Select all does nothing when its rows changed under the press</summary>

**Why:** the press would let the picks go instead<br>
**Test:** `test_kits_opened.py::test_select_all_does_nothing_when_its_rows_changed_under_the_press`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, tidy picked. Hold the mouse down on **Select all**; the setup is read and fmt is here now; let go | tidy stays picked; the button says **Clear selection** |
| 2 | The same again, with a read that changes no row | Nothing is picked |

</details>
<details>
<summary>K149. A click with no press before it counts</summary>

**Why:** a screen reader could not press the steps<br>
**Test:** `test_kits_opened.py::test_a_click_with_no_press_before_it_goes_by_what_is_on_screen`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114. Click **Check selected sources** as a screen reader does, with nothing picked | Nothing happens |
| 2 | **Select all**, a read of the setup, then **Check selected sources**, the same way | Both are picked; the notice shows |

</details>
<details>
<summary>K150. A held Space presses Select all once</summary>

**Why:** the picks would come and go<br>
**Test:** `test_kits_opened.py::test_a_held_space_presses_select_all_once`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114. Hold Space down on **Select all**; let go | Both Missing skills are picked |

</details>
<details>
<summary>K151. A held Enter compares again once</summary>

**Why:** one long press would ask again and again<br>
**Test:** `test_kits_opened.py::test_a_held_enter_compares_again_once`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86, the file open. Hold Enter down on **Compare again**; let go | One comparison |

</details>
<details>
<summary>K152. A slow preview leaves the focus where the person moved it</summary>

**Why:** an Enter meant for another control would apply a change<br>
**Test:** `test_kits_opened.py::test_a_slow_preview_leaves_the_focus_where_the_person_moved_it`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, tidy picked and checked. Press Enter on **Preview (1)** while the answer is held; move the focus to **Replace file…**, the client or the button before the words; the answer comes | tidy says In preview; the focus stays |
| 2 | Press Enter | Nothing is applied |
| 3 | The same, with the focus on nothing, or on the page itself, when the answer comes | Focus on **Apply** |

</details>
<details>
<summary>K153. A double click on Preview stops before Apply</summary>

**Why:** the second click would write a client's settings unseen<br>
**Test:** `test_kits_opened.py::test_a_double_click_on_preview_stops_before_apply`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114 at 390 px, one skill, or two, picked and checked. Double-click **Preview (N)** where the preview's **Apply** comes | One preview; nothing is applied; no file is written |
| 2 | Click **Apply** | One Apply; **Undo** |

</details>
<details>
<summary>K154. A held key opens the file chooser once</summary>

**Why:** one long press would open it again and again<br>
**Test:** `test_kits_opened.py::test_a_held_key_opens_the_file_chooser_once`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86, the file open. Hold Enter, or Space, down on **Replace file…**; let go | The file chooser opens once |

</details>
<details>
<summary>K155. A gist link from the start address waits for Open</summary>

**Why:** a link could be read before the person agreed, reach another address, or stay in the page's address<br>
**Test:** `test_kits_opened.py::test_a_gist_link_from_the_start_address_waits_for_open`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Save a Kit called Team Kit of review, lint, a private skill and one with a secret in A, with **Include files**; that file is the gist's file at its revision, served from a table | — |
| 2 | Open B's start link with `#kit=someone/<id>/<revision>`, as `kitden open <link>` does | Kits; the address says `#kits`; **Kit link** holds the gist's address and has the focus; "Kitden will contact GitHub to read this Kit." by **Open** |
| 3 | Codex; api in the top bar; edit the link and put it back | No request to read the link |
| 4 | **Open** | One request with the link alone; one read, of the gist's `kitden-kit.json` at that revision; the title says Team Kit; the private skill has a plus, lint says "Yours differs" |
| 5 | Edit the link | The rows, the name and **Compare again** go at once; no request |
| 6 | Put `#kit=someone/<id>` in the page's address | The address says Kits on api; **Kit link** holds that gist's address; no request |

</details>
<details>
<summary>K156. A link put in the address while the page starts wins</summary>

**Why:** the start link could replace a newer one, or the browser's two events for one change could drop it<br>
**Test:** `test_kits_opened.py::test_a_link_put_in_the_address_while_the_page_starts_wins`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K155; the page's start read of `/api/about` is held. Open B's start link with `#kit=someone/<id>` | — |
| 2 | Put `#kit=other/<another id>` in the page's address | The address says `#kits`; no link field yet |
| 3 | Let the start read answer | **Kit link** holds the second gist's address; no request to read a link |

</details>
<details>
<summary>K157. A link in the address keeps the project and the built Kit</summary>

**Why:** a link from someone would take the person's own work or place away<br>
**Test:** `test_kits_opened.py::test_a_link_in_the_address_keeps_the_project_and_the_built_kit`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114; atlas; a **New Kit** with two items; back on the shelf. Put `#kit=someone/<id>` in the address | Kits on atlas; **Kit link** holds the link and has the focus |
| 2 | Back | The focus is on **Open a Kit link…**; the built Kit has its 2 items |
| 3 | The same with a Kit file open, and from the Library with a search | The same; the file's rows are gone, and the address has no search |

</details>
<details>
<summary>K158. The link card says GitHub before Open</summary>

**Why:** GitHub would be asked before the person knew<br>
**Test:** `test_kits_opened.py::test_the_link_card_says_github_before_open`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | B on api. **Open a Kit link…** | An empty **Kit link** with the focus; the words about GitHub are there before any key |
| 2 | Type a link | No request |
| 3 | Enter | One request, with the link; its rows |
| 4 | Back; **Open a Kit link…** again | The focus was on the card; the field is empty; no request |

</details>
<details>
<summary>K159. A held Enter reads a link once</summary>

**Why:** one long press would ask GitHub again and again<br>
**Test:** `test_kits_opened.py::test_a_held_enter_reads_a_link_once`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K158. Hold Enter down on **Open a Kit link…** | The field has the focus; the empty link is not tried |
| 2 | Type a link; hold Enter down in the field, then on **Open** | One request for each hold |

</details>
<details>
<summary>K160. Replace file takes the link field away</summary>

**Why:** the field would name a Kit that is not the one on screen<br>
**Test:** `test_kits_opened.py::test_replace_file_takes_the_link_field_away`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K158, a link's rows in. **Replace file…**, with the file's read held | The field still holds the link |
| 2 | Focus the field; let the file be read | The file's rows; the field, the link in it and the words about GitHub are gone; the focus is on **Replace file…** |

</details>
<details>
<summary>K161. An edit while a link is read drops its text</summary>

**Why:** a Kit the person no longer asked for would show<br>
**Test:** `test_kits_opened.py::test_an_edit_while_a_link_is_read_drops_its_text`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K158. Open a link, with its read held; edit the field, or go to the Library and back | — |
| 2 | Let the read end, with a Kit or a failure | No rows, no words, no comparison; the focus stays; after an edit **Open** is on |

</details>
<details>
<summary>K162. A second link waits until the first read ends</summary>

**Why:** one press after another would send GitHub many reads<br>
**Test:** `test_kits_opened.py::test_a_second_link_waits_until_the_first_read_ends`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K158. Open a link, with its read held; Enter again | **Open** is off; one request |
| 2 | Back; **Open a Kit link…**; a link; Enter | **Open** is off; still one request |
| 3 | Let the first read end | No rows, no comparison; **Open** is on |
| 4 | **Open** | The second request; its rows |

</details>
<details>
<summary>K163. A slow link does not follow another project</summary>

**Why:** an answer asked for one project would show in another<br>
**Test:** `test_kits_opened.py::test_a_slow_link_does_not_follow_another_project`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K158, with a second project. Open a link, with its read held; pick the second project, then api | — |
| 2 | Let the read end, with a Kit or a failure | No rows, no words, no comparison; the field keeps the link |
| 3 | **Open** | Read again: the rows for api, or "No Kit at this link." |

</details>
<details>
<summary>K164. A rescan while a link is read cancels nothing</summary>

**Why:** a scan would lose the Kit the person asked for<br>
**Test:** `test_kits_opened.py::test_a_rescan_while_a_link_is_read_cancels_nothing`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K158. Open a link, with its read held; **Rescan** | No comparison yet |
| 2 | Let the read end | The Kit's rows, not faded; one request to read the link |

</details>
<details>
<summary>K165. Compare again alone brings the check back</summary>

**Why:** with the focus in the field the page's own read waits, and the check would stay off<br>
**Test:** `test_kits_opened.py::test_compare_again_alone_brings_the_check_back`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K158, a link's rows in, the focus in the field; a scan runs elsewhere and ends | The rows stay faded |
| 2 | The page's own reads are held. **Compare again** | One comparison; the rows are current |
| 3 | Pick a skill; **Check selected sources** | The notice about GitHub shows, with the reads still held |

</details>
<details>
<summary>K166. A tab that comes back with the focus in the field</summary>

**Why:** rows of an old setup would look current<br>
**Test:** `test_kits_opened.py::test_a_tab_that_comes_back_with_the_focus_in_the_field`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K158, a link's rows in, the focus in the field; the tab is hidden for over a minute; the Kit's first skill is added by hand and scanned | — |
| 2 | The tab comes back, its event stream late | The rows are faded at once, and stay so while the focus is in the field |
| 3 | Move the focus to **Replace file…** | The rows are current; the first is not Missing any more |

</details>
<details>
<summary>K167. The demo has no link card</summary>

**Why:** the demo never goes online<br>
**Test:** `test_kits_opened.py::test_the_demo_has_no_link_card`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | The demo on atlas | **Open a Kit…**, and no **Open a Kit link…** |
| 2 | Put `#kit=someone/<id>` in the address | The link leaves the address; no link field |

</details>
<details>
<summary>K168. A late start link takes the focus only from nothing</summary>

**Why:** an Enter meant for another control would contact GitHub<br>
**Test:** `test_kits_opened.py::test_a_late_start_link_takes_the_focus_only_from_nothing`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K156, one start link; the start read is let go with the focus untouched | **Kit link** holds the link and has the focus; no request to read it |
| 2 | The same, with the focus moved to **Appearance** first | The link screen opens; the focus stays on **Appearance** |
| 3 | Enter | The theme changes; no request to read the link |

</details>
<details>
<summary>K169. A waiting link goes when the person opens another page</summary>

**Why:** the link would pull the person back from the page they chose<br>
**Test:** `test_kits_opened.py::test_a_waiting_link_goes_when_the_person_opens_another_page`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K156, one start link. Open the Library; let the start read answer | The Library stays; no link screen; Enter sends no request to read the link; back on Kits, the shelf |
| 2 | The same, with a search that opens the Library | The same |
| 3 | The same, there and back to Kits first | The shelf, and no link screen |
| 4 | The same, with the answer during the press on **Library** | The Library opens; no link screen shows, not even for a moment |

</details>
<details>
<summary>K170. An older file that ends last does not replace the newer one</summary>

**Why:** a person would read, and add from, a file they no longer want<br>
**Test:** `test_kits_opened.py::test_an_older_file_that_ends_last_does_not_replace_the_newer_one`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86. Pick the file, then another; both reads wait. The newer one's read ends | The newer file opens |
| 2 | The older one's read ends, once well and once badly | The newer file stays; only it was compared; no message |

</details>
<details>
<summary>K171. An opened Kit fits every width</summary>

**Why:** names and buttons would go past the window's edge<br>
**Test:** `test_kits_opened.py::test_an_opened_kit_fits_every_width`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, with two skills and a server of long names, on Codex. Make the window 390, 520, 1024 and 1280 px wide | No sideways scroll |
| 2 | Pick both; **Check selected sources**; open **Technical details**. The same widths | The same |
| 3 | **Check**; open both rows' **Details**. The same widths | The same |

</details>
<details>
<summary>K172. The opened Kit's foot stays in view</summary>

**Why:** in a long Kit a person could not find the next step, or see the row the keys are on<br>
**Test:** `test_kits_opened.py::test_the_opened_kits_foot_stays_in_view`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114 with 50 skills, on Codex, at 390 and at 1280 px. Scroll to the top, then to the end | **Check selected sources** is whole in the window at both |
| 2 | From the first row, Tab 30 times, then Shift+Tab 30 times | The row with the focus is never under the foot or the top bar |

</details>
<details>
<summary>K191. A scan keeps the scroll of an opened Kit</summary>

**Why:** the page would jump back while a person reads another part of the Kit<br>
**Test:** `test_kits_opened.py::test_a_scan_keeps_the_scroll_away_from_the_opened_kits_row_in_focus`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K172, at 1280 px. Tab to a row, then scroll to the middle | The row is out of view |
| 2 | Let a scan end | The page is drawn again; the row still has the focus and the page does not scroll |

</details>
<details>
<summary>K173. Reduced motion changes an opened Kit at once</summary>

**Why:** a person who asked for less motion would still get it<br>
**Test:** `test_kits_opened.py::test_reduced_motion_changes_an_opened_kit_at_once`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, on Codex, with reduced motion on. Press a skill's plus | The arrow is a check at once; nothing animates |

</details>
<details>
<summary>K174. Only an opened Kit wraps a long name</summary>

**Why:** two names that differ at the end would look the same, or the short lists would grow<br>
**Test:** `test_kits_opened.py::test_only_an_opened_kit_wraps_a_long_name`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114 with one skill whose name has 60 letters, also in Claude Code. Open the Kit on Codex | The name is whole, on two lines |
| 2 | Back; Claude Code; **New Kit** | The name is on one line and ends in "…" |
| 3 | Library: press Claude Code, then Codex | The same in the comparison |

</details>
<details>
<summary>K175. The open tray leaves the foot free</summary>

**Why:** the tray would hide the foot's words and **Select all**<br>
**Test:** `test_kits_opened.py::test_the_open_tray_leaves_the_foot_free`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114 with 2 and with 30 skills, at 390 × 844 and 1280 × 800. Check tidy and fmt; **Preview (2)**. Scroll to the top, then to the end | The foot stands whole above the tray at both; no piece of a row shows under it |
| 2 | Tab through the rows, then to **Select all** | The row with the focus is never under the foot or the tray |
| 3 | Click **Select all** (**Clear selection** with 2 skills) | It works |

</details>
<details>
<summary>K176. A link in the address closes the built Kit's Details</summary>

**Why:** Details of another Kit would stand beside the link<br>
**Test:** `test_kits_opened.py::test_a_link_in_the_address_closes_the_built_kits_details`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K22 with a private skill in the Kit and its Details open. Put `#kit=someone/<id>` in the address | **Kit link** has the focus; the Details are closed |
| 2 | **Kits** | The built Kit waits on the shelf with its item |

</details>
<details>
<summary>K177. A double click on Open reads a link once</summary>

**Why:** one double click would contact GitHub twice<br>
**Test:** `test_kits_opened.py::test_a_double_click_on_open_reads_a_link_once`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K158, a link in the field. Double-click **Open**; the answer comes between the clicks | One request to read the link |
| 2 | Click **Open** again | It is read again |

</details>
<details>
<summary>K178. A file that cannot be read leaves the link field</summary>

**Why:** a person would lose the link though no file took its place<br>
**Test:** `test_kits_opened.py::test_a_file_that_cannot_be_read_leaves_the_link_field`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K158, a link's rows in. **Replace file…** with a file that cannot be read | "Could not read this file."; **Kit link** still holds the link |
| 2 | **Open** | The link is read again |

</details>
<details>
<summary>K179. A plus pressed as the tray comes is picked</summary>

**Why:** the foot would move under the pointer and the press would be lost<br>
**Test:** `test_kits_opened.py::test_a_plus_pressed_as_the_tray_comes_is_picked`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114 with 30 skills, at 1280 × 844. Check two; **Preview (2)**, with its answer held. Hold the mouse down on a plus right over the foot; let the answer in | The tray comes; the foot does not move |
| 2 | Let the mouse go | The skill is picked; then the foot stands above the tray |

</details>
<details>
<summary>K180. Select all pressed as the toast goes selects</summary>

**Why:** the foot would move under the pointer and nothing would be picked<br>
**Test:** `test_kits_opened.py::test_select_all_pressed_as_the_toast_goes_selects`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K179. Add one skill with **Apply**. Hold the mouse down on **Select all** until the toast has gone; let go | The 29 Missing skills are picked |

</details>
<details>
<summary>K192. A plus held while a change lands is picked</summary>

**Why:** a skill picked right after **Apply** or **Undo** would be lost<br>
**Test:** `test_kits_opened.py::test_a_plus_held_while_a_change_lands_is_picked`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K179, one skill in the tray. **Apply**, with its answer held. Hold the mouse down on a plus; let the answer in; when the toast is there, let the mouse go | That skill is picked; the added one says "Already here" |
| 2 | The same with the toast's **Undo** | That skill is picked; the added one has its plus again |

</details>
<details>
<summary>K182. The foot asks for nothing while an Apply runs</summary>

**Why:** it would ask a person to apply what they just applied, and a screen reader would say it<br>
**Test:** `test_kits_opened.py::test_the_foot_asks_for_nothing_while_an_apply_runs`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114. Add one skill with **Apply**; read every word the foot says until the toast is there | Never "Apply or cancel the changes in preview first." |

</details>
<details>
<summary>K183. The second click of a double click picks nothing</summary>

**Why:** a double click on **Cancel** would pick a skill nobody chose, and drop the check<br>
**Test:** `test_kits_opened.py::test_the_second_click_of_a_double_click_picks_nothing`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K179, at 390 × 844, one skill in the tray. Double click the tray's **Cancel**, so that a plus is under the second click | Only the first skill is picked, and it still says "Checked" |
| 2 | The second click of a double click on **Select all**; then a click of its own there and on a plus | Nothing changes; then each counts |

</details>
<details>
<summary>K184. A held Enter on back opens no file chooser</summary>

**Why:** one long press would open a file chooser nobody asked for<br>
**Test:** `test_kits_opened.py::test_a_held_enter_on_back_opens_no_file_chooser`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86, the file open. Hold Enter down on **Kits** over the title; let go | The shelf, with the focus on **Open a Kit…**; no file chooser |
| 2 | Enter | The file chooser opens |

</details>
<details>
<summary>K185. An Apply that was off at the press writes nothing</summary>

**Why:** a change would be written from a preview nobody has seen<br>
**Test:** `test_kits_opened.py::test_an_apply_that_was_off_at_the_press_writes_nothing`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, tidy in the tray. Cursor gets a tidy of its own; **Apply**; take that tidy away; **Rescan** | The bar says **Preview again** |
| 2 | **Preview again**, with its answer held. Hold the mouse, or Space, down on **Apply** while it is off; let the answer in; let go | **Apply** is on; nothing is written |
| 3 | Press **Apply** again | One write; **Undo** shows |

</details>
<details>
<summary>K186. An Open that was off at the press reads nothing</summary>

**Why:** a press on a button that is off would contact GitHub again<br>
**Test:** `test_kits_opened.py::test_an_open_that_was_off_at_the_press_reads_nothing`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K158. Open a link, with its read held. Hold the mouse, or Space, down on **Open** while it is off; let the read end; let go | One request to read the link; **Open** is on |
| 2 | Enter in the field, with its read held. Hold the mouse down on **Open** and let go beside it; let the read end; Enter in the field | That Enter reads the link |
| 3 | Press **Open** again | It reads the link |

</details>
<details>
<summary>K187. A demo that answers late offers nothing online</summary>

**Why:** the demo would offer to read a link from GitHub and to add skills<br>
**Test:** `test_kits_opened.py::test_a_demo_that_answers_late_offers_nothing_online`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K86; the page's start read of `/api/about` is held. The shelf; **Open a Kit…**, the file | No **Open a Kit link…**; the Missing skill has no plus, and there is no foot |
| 2 | Let the read answer | The same |
| 3 | **Kits** | The shelf, with no **Open a Kit link…** |

</details>
<details>
<summary>K188. The link card and the pluses come with a late start</summary>

**Why:** outside the demo they would stay away after a slow start<br>
**Test:** `test_kits_opened.py::test_the_link_card_and_the_pluses_come_with_a_late_start`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K158; the page's start read of `/api/about` is held. The shelf, the focus on **Open a Kit…** | No **Open a Kit link…** |
| 2 | Let the read answer, or fail | **Open a Kit link…** comes; the focus stays |
| 3 | The same with the Kit file open | The Missing skill's plus comes in place, and a press picks it |

</details>
<details>
<summary>K189. The client choice follows the clients Kitden reads</summary>

**Why:** a client just turned on could not be chosen until the file was opened again<br>
**Test:** `test_kits_opened.py::test_the_client_choice_follows_the_clients_kitden_reads`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup as K114, Cursor turned off under **Clients**. Open the Kit on Codex | The choice has Claude Code and Codex |
| 2 | Turn Cursor on | Cursor joins the choice; the Kit is still compared with Codex |
| 3 | **Cursor**; turn Cursor off | "Cursor is turned off in Kitden."; no client is chosen in its place |
| 4 | **Codex** | Its rows |
| 5 | **Open a Kit link…**, the focus on **Codex**; Cursor is turned on elsewhere | Cursor joins the choice; the focus stays |

</details>

</details>

## Context

94 cases with a test · 2 with no test yet.

<details>
<summary><b>The limit line</b> · 16</summary>

<details>
<summary>C1. The limit flag opens Details, Set to 1.1% applies, and Undo brings the first state back</summary>

**Why:** A person could not raise the skill list limit from its Details, or could not take the change back.<br>
**Test:** `test_limit_line.py::test_the_flag_opens_details_and_set_to_applies_then_undo_brings_the_first_state_back`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code (medium sample). | The **Skill list limit** handle shows; the limit flag reads "Limit: 8,000 characters · 1%"; the handle has a grab cursor |
| 2 | Hover the handle. | Hover words say "Drag the line to set the limit" |
| 3 | Click the limit flag. | Details show "Skill list limit", Now "The default", Suggested "1.1%: all 20 skills fit", Cost "About 650 more characters in every chat" |
| 4 | Click **Set to 1.1%** in Details. | The Changes tray says "Set the skill list limit of Claude Code to 1.1%" |
| 5 | Click **Apply**. | **Undo** shows; Claude Code's settings file holds skillListingBudgetFraction 0.011; the page says "The limit was changed after this chat: it is 1.1% now." and "Estimate: On a 200K window, every skill would keep"; the limit flag still reads "Limit: 8,000 characters · 1%"; the next-chats tag reads "Next chats: 8,800 characters" |
| 6 | Click **Undo**. | The settings file is as before; "The limit was changed after this chat" is gone; the next-chats tag is gone |

</details>
<details>
<summary>C2. A drag goes place by place, snaps to the suggested place, and dragging back removes the change</summary>

**Why:** A person dragging the limit would skip places, miss the suggested one, or be left with a change they took back.<br>
**Test:** `test_limit_line.py::test_a_drag_moves_place_by_place_snaps_and_a_release_adds_the_row_with_no_read`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code. | The **Skill list limit** handle shows |
| 2 | Press the handle and drag slowly to the right end of the bar. | The readout starts at "1% now · 4 of 20 show only a name" or "1.1% · all 20 fit · about 650 more characters per chat"; it shows "1.1% · all 20 fit · about 650 more characters per chat" on the way; past 1% the places come in this order: 1.1%, 1.2%, 1.3%, 1.4%, 1.5%, 1.7%, 2%, 2.5%, 3%, 3.5%, 4%; the page asks the server for nothing during the drag |
| 3 | Still holding, move back to a little past the suggested-place mark. | The readout snaps to "1.1% · all 20 fit · about 650 more characters per chat" |
| 4 | Let go. | The Changes tray says "Set the skill list limit of Claude Code to 1.1%" |
| 5 | Drag the handle back onto the chat's limit line. | The readout says "1% now · 4 of 20 show only a name" |
| 6 | Let go. | **Apply** is gone from the Changes tray |

</details>
<details>
<summary>C3. A short drag passes 1%, 1.1%, 1.2% and lets go on 1.2%, which applies</summary>

**Why:** A person could not set a limit just above the suggested one by dragging.<br>
**Test:** `test_limit_line.py::test_a_drag_through_the_first_three_places_releases_on_the_third`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code. | The **Skill list limit** handle shows |
| 2 | Press the handle and move it a little to the right. | — |
| 3 | Keep dragging to 3% of the bar past the suggested-place mark. | The readout goes through "1% now", "1.1%", "1.2%" and no other place; the last reads "1.2% · all 20 fit · about 650 more characters per chat"; the page asks the server for nothing during the drag |
| 4 | Let go. | The Changes tray says "Set the skill list limit of Claude Code to 1.2%"; the next-chats tag reads "Next chats: 9,600 characters" |
| 5 | Click **Apply**. | **Undo** shows; Claude Code's settings file holds skillListingBudgetFraction 0.012 |

</details>
<details>
<summary>C4. After a drag the hover words stay away until the pointer leaves and comes back</summary>

**Why:** Hover words would cover the new next-chats tag right after a drag.<br>
**Test:** `test_limit_line.py::test_the_hover_words_stay_off_the_tag_after_a_drag_until_the_pointer_comes_back`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code. | The **Skill list limit** handle shows |
| 2 | Drag the handle right, then back onto the suggested-place mark, pointer still on the handle. | The readout says "1.1% · all 20 fit · about 650 more characters per chat" |
| 3 | Let go and keep the pointer still for a second. | The next-chats tag reads "Next chats: 8,800 characters"; no hover words show |
| 4 | Move the pointer away and back onto the handle. | Hover words say "Drag the line to set the limit" |

</details>
<details>
<summary>C5. After a key move the hover words stay away until the pointer leaves and comes back</summary>

**Why:** Hover words would cover the new next-chats tag after a person sets the limit with keys.<br>
**Test:** `test_limit_line.py::test_the_hover_words_stay_off_the_tag_after_a_key_move_until_the_pointer_comes_back`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code and hover the handle. | The **Skill list limit** handle shows; hover words say "Drag the line to set the limit" |
| 2 | With the pointer resting there, focus the handle, press Right arrow, then Enter; wait a second. | The next-chats tag reads "Next chats: 8,800 characters"; no hover words show |
| 3 | Move the pointer away and back onto the handle. | Hover words say "Drag the line to set the limit" |

</details>
<details>
<summary>C6. Escape during a drag changes nothing</summary>

**Why:** A person who wants to call off a drag would still get a limit change.<br>
**Test:** `test_limit_line.py::test_escape_during_a_drag_changes_nothing`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code. | The **Skill list limit** handle shows |
| 2 | Drag the handle near the right end of the bar, button still down. | The readout shows |
| 3 | Press Escape. | The readout is gone |
| 4 | Let go. | No **Apply** in the Changes tray; the handle reads "1% now · 4 of 20 show only a name" |

</details>
<details>
<summary>C7. With keys only, a person reaches the handle, moves it, sets it, takes it back and opens Details</summary>

**Why:** A keyboard user could not set the skill list limit.<br>
**Test:** `test_limit_line.py::test_keys_only_tab_to_the_handle_move_commit_take_back_and_open_details`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code, click an empty corner, and press Tab until the handle has focus. | Tab reaches the **Skill list limit** handle (within 80 presses) |
| 2 | Press Right arrow, then Right arrow again. | After the first: the handle reads "1.1% · all 20 fit · about 650 more characters per chat"; after the second: it reads "1.2% · all 20 fit…" |
| 3 | Press Enter. | The Changes tray says "Set the skill list limit of Claude Code to 1.2%"; the page says "After Apply, estimate"; the handle keeps focus |
| 4 | Press Left arrow twice. | After the first: the handle reads "1.1% …"; after the second: "1% now · 4 of 20 show only a name" |
| 5 | Press Enter. | **Apply** is gone from the Changes tray; the handle keeps focus |
| 6 | Press Enter again, with no move. | Details open with "Skill list limit" |
| 7 | Click **Close** in Details. | Focus is back on the handle |

</details>
<details>
<summary>C8. A limit of 1.5% drags back to 1%, and Apply takes the setting out</summary>

**Why:** A person could not go back to Claude Code's default limit.<br>
**Test:** `test_limit_line.py::TestBackToTheDefault::test_the_line_drags_back_to_one_percent_and_apply_takes_the_key_out`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: Claude Code's settings file sets the limit to 1.5%. Open Context on Claude Code. | The **Skill list limit** handle shows; the page says "The limit was changed after this chat: it is 1.5% now."; the handle reads "1.5% now · all 20 fit" |
| 2 | Drag the handle onto the chat's limit line. | The readout starts "1%, the default · 4 of 20 show only a name" |
| 3 | Let go. | The Changes tray says "Set the skill list limit of Claude Code back to 1%" |
| 4 | Click **Apply**. | **Undo** shows; skillListingBudgetFraction is gone from the settings file |

</details>
<details>
<summary>C9. When Kitden cannot rebuild the chat's list, it counts all descriptions and the suggested 1.1% still applies</summary>

**Why:** A person whose chat Kitden cannot rebuild would get no working fix for cut skills.<br>
**Test:** `test_limit_line.py::TestCounted::test_the_line_drags_to_the_share_that_fits_the_count_and_the_page_after_apply`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the sample's skill use counts are turned round, so the chat's list cannot be rebuilt. Open Context on Claude Code. | The **Skill list limit** handle shows and reads "1% now · 4 of 20 show only a name"; the page says "4 of 20 skills showed only a name" |
| 2 | Click the limit flag. | Details say Suggested "1.1%: all 20 skills fit" and "Kitden could not rebuild this chat's list exactly, so it counts what all descriptions need." |
| 3 | Click **Close**, then drag the handle to the right end of the bar. | The page asks the server for nothing during the drag; a place reading "1.1% · all 20 fit · about …" came on the way |
| 4 | Still holding, move onto the suggested-place mark. | The readout shows that same 1.1% text |
| 5 | Let go. | The Changes tray says "Set the skill list limit of Claude Code to 1.1%"; the page says "After Apply, estimate: On a 200K window, every skill would keep its description." |
| 6 | Click **Apply**. | **Undo** shows; the settings file holds skillListingBudgetFraction 0.011; the page says "The limit was changed after this chat: it is 1.1% now." and "Estimate: On a 200K window, every skill would keep"; the limit flag reads "Limit: 8,000 characters · 1%"; the next-chats tag reads "Next chats: 8,800 characters"; the handle reads "1.1% now · all 20 fit" |
| 7 | Click **Undo**. | The settings file is as before; "The limit was changed after this chat" is gone |

</details>
<details>
<summary>C10. From 1.3% the line drags down to 1.2%, stays put while waiting, applies, and Undo puts 1.3% back</summary>

**Why:** A person with a raised limit could not lower it, or the bar would jump while the change waits.<br>
**Test:** `test_limit_line.py::TestLowerPlace::test_a_drag_down_to_1_2_percent_applies_and_undo_puts_1_3_back`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: Claude Code's settings file sets the limit to 1.3%. Open Context on Claude Code. | The **Skill list limit** handle shows and reads "1.3% now · all 20 fit" |
| 2 | Drag the handle from its place down to the chat's limit line. | The page asks the server for nothing during the drag; the places come in this order: "1.3% now", "1.2%", "1.1%", "1%, the default" |
| 3 | Still holding, move back a third of the way toward 1.3%. | The readout says "1.2% · all 20 fit" |
| 4 | Let go. | The Changes tray says "Set the skill list limit of Claude Code to 1.2%"; the next-chats tag reads "Next chats: 9,600 characters"; the handle stays where it was let go and the chat's limit line where it was (within 1 px) |
| 5 | Click **Apply**. | **Undo** shows; the settings file holds skillListingBudgetFraction 0.012 |
| 6 | Click **Undo**. | The settings file is as before, with 0.013 |

</details>
<details>
<summary>C11. From 1.3% two Left arrows and Enter set 1.1%, which applies and undoes</summary>

**Why:** A keyboard user could not lower a raised limit.<br>
**Test:** `test_limit_line.py::TestLowerPlace::test_keys_down_to_1_1_percent_apply_and_undo`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: Claude Code's settings file sets the limit to 1.3%. Open Context on Claude Code and focus the handle. | The **Skill list limit** handle shows |
| 2 | Press Left arrow, then Left arrow again. | After the first: the handle reads "1.2% · all 20 fit"; after the second: "1.1% · all 20 fit" |
| 3 | Press Enter. | The Changes tray says "Set the skill list limit of Claude Code to 1.1%"; the handle keeps focus |
| 4 | Click **Apply**. | **Undo** shows; the settings file holds skillListingBudgetFraction 0.011 |
| 5 | Click **Undo**. | The settings file holds 0.013 again |

</details>
<details>
<summary>C12. The limit line counts the skill changes waiting in the preview</summary>

**Why:** The handle would tell a person a different count than the verdict while changes wait.<br>
**Test:** `test_context_now.py::test_the_limit_line_counts_the_changes_waiting_in_the_preview`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code. | The **Skill list limit** handle reads "1% now · 4 of 20 show only a name" |
| 2 | Click release-notes and choose **Off** in Details. | Details show release-notes; the verdict says "3 of 19 skills would show only a name"; the handle reads "1% now · 3 of 19 show only a name"; 16 skills show a description and 3 only a name |
| 3 | Choose **Name only**. | The verdict says "3 of 20 skills would show only a name"; the handle reads "1% now · 3 of 20 show only a name" |
| 4 | Choose **On**. | The page says "4 of 20 skills showed only a name."; the handle reads "1% now · 4 of 20 show only a name"; **Apply** is gone from the Changes tray |

</details>
<details>
<summary>C13. With a skill off in the preview, a new limit and the skill switch both count together</summary>

**Why:** With several changes waiting, the limit line would tell a person the wrong count.<br>
**Test:** `test_context_now.py::test_the_handle_stays_when_the_preview_makes_everything_fit_and_the_limit_waits_too`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code; click dataviz and choose **Off** in Details. | Details show dataviz; the verdict says "every skill would keep its description"; the handle reads "1% now · all 19 fit" |
| 2 | Drag the handle to the right end of the bar. | Every place on the way says "all 19 fit"; the readout ends on "4% · all 19 fit" |
| 3 | Let go. | The Changes tray says "Set the skill list limit of Claude Code to 4%"; the handle reads "4% · all 19 fit" |
| 4 | Choose **On** for dataviz. | The handle reads "4% · all 20 fit…"; the verdict says "every skill would keep its description" |

</details>
<details>
<summary>C14. On Codex, a chat Kitden cannot rebuild still has the limit line, said as a count</summary>

**Why:** A Codex user would lose the limit line, or think the numbers are from their real chat when Kitden only counted.<br>
**Test:** `test_context_off.py::TestCodexCounted::test_the_codex_line_is_there_and_said_as_a_count`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: only a newer, cut-short Codex chat; one of its skill files (gamma) deleted since | — |
| 2 | Open Context and press **Codex** | The page says "Kitden could not rebuild your last Codex list"; the limit handle shows; the last label on the line reads "Skill list now, estimate" |
| 3 | Click the **Limit** label on the line | Details say "Kitden could not rebuild this chat's list" |

</details>
<details>
<summary>C15. A project's own skill list share is in the opening line</summary>

**Why:** A person would see the global share instead of the share their project sets for itself.<br>
**Test:** `test_one_state.py::test_a_projects_own_share_is_in_the_lede`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: website's settings set the skill list share to 1.5% (and the other sample changes as above) | — |
| 2 | Open **Context** for the project website | The page says "use 1.5% of the context window" |

</details>
<details>
<summary>C82. Set to and the limit handle stay put when the estimate line comes and goes</summary>

**Why:** The first change added a line above the fix and the bar, so a second press missed.<br>
**Test:** `test_limit_line.py::test_nothing_under_the_pointer_moves_when_the_estimate_line_comes_and_goes`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: a 1280-wide window, then a 390-wide one; open Context on Claude Code | The fix's **Set to 1.1%** and the **Skill list limit** handle show |
| 2 | Press **Set to 1.1%** in the fix | "After Apply, estimate:" shows under the verdict; the button has not moved; the handle went along the bar, not up or down |
| 3 | Press **Cancel** in the preview | The line is gone; the button and the handle are where they were at first |

</details>

</details>

<details>
<summary><b>The limit line's motion</b> · 5</summary>

<details>
<summary>C16. Each drag step is timed and takes under 50 ms on average</summary>

**Why:** Dragging the limit would feel slow and jumpy.<br>
**Test:** `test_limit_line.py::test_drag_steps_are_measured_and_fast`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code; Setup: clear the page's timings of drag steps. | The **Skill list limit** handle shows |
| 2 | Drag the handle to the right end in 60 moves, press Escape, let go. | At least 9 drag steps were timed; they average under 50 ms |

</details>
<details>
<summary>C17. The handle glides to the next place and stops exactly on it</summary>

**Why:** The handle would jump roughly or stop off its place, so the line shows the wrong limit.<br>
**Test:** `test_limit_line.py::test_the_handle_glides_to_the_next_place_and_ends_there`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code. | The **Skill list limit** handle shows; its position is set to glide |
| 2 | Focus the handle and press Right arrow. | At once the handle reads "1.1% · all 20 fit · about 650 more characters per chat" and the readout says the same |
| 3 | Wait until the handle stands still. | Its middle is within 1 px of its place on the bar; no motion is left running on it |

</details>
<details>
<summary>C18. At 800 px with reduced motion a drag gives the same places and the readout stays in the window</summary>

**Why:** On a narrow window a person could miss places or lose the readout off the screen.<br>
**Test:** `test_limit_line.py::test_at_800_px_with_reduced_motion_the_drag_gives_the_same_places`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: a tab 800 px wide with reduced motion. Open Context on Claude Code. | The **Skill list limit** handle shows |
| 2 | Drag the handle to the right end of the bar. | The readout showed "1.1% · all 20 fit · about 650 more characters per chat" on the way and ends on "4% …"; the readout is inside the 800 px window |

</details>
<details>
<summary>C19. With reduced motion the line moves to each place at once</summary>

**Why:** A person who asked for reduced motion would still see the line glide.<br>
**Test:** `test_limit_line.py::test_with_reduced_motion_the_line_lands_on_each_place_at_once`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: a tab 800 px wide with reduced motion. Open Context on Claude Code. | The **Skill list limit** handle shows; the line's grip, the next-chats line, its tag and the readout have no glide |
| 2 | Focus the handle and press Right arrow. | The handle reads "1.1% · all 20 fit · about 650 more characters per chat"; nothing on those parts is moving |

</details>
<details>
<summary>C20. At 800 px the twelve places stand apart and each one can be reached with the pointer</summary>

**Why:** On a narrow window some limit places would be too close to pick with the mouse.<br>
**Test:** `test_limit_line.py::test_at_800_px_the_twelve_places_are_apart_and_each_can_be_had_with_the_pointer`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: a tab 800 px wide with reduced motion. Open Context on Claude Code. | The **Skill list limit** handle shows |
| 2 | Press the handle and walk the right half of the bar in 200 small moves, noting where the handle stands at each place; press Escape and let go. | 12 places were found; they stand left to right in order; each is at least 12 px (the handle's width) from the next |
| 3 | For each place: press the handle, move to that place's spot, read the readout, press Escape and let go. | The readout names that place, for all 12 |

</details>

</details>

<details>
<summary><b>Codex's limit</b> · 2</summary>

<details>
<summary>C21. The Codex limit line drags to 500 tokens, applies, and Undo puts the config back</summary>

**Why:** A person could not fix cut Codex skill descriptions from Context.<br>
**Test:** `test_limit_line.py::TestCodex::test_the_codex_line_drags_to_500_tokens_applies_and_undo`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the sample's Codex skills are removed and a newer Codex chat is written with three skills (alpha, beta, gamma) on a tiny window, two cut short. Open Context and click **Codex**. | **Codex** is pressed; the **Skill list limit** handle reads "… tokens now · 2 of 3 cut…" |
| 2 | Click the limit flag. | Details say Now "The default" and Suggested "500 tokens: no description is cut and no skill is left out" |
| 3 | Click **Close**, then drag the handle to the right end of the bar. | The page asks the server for nothing during the drag; a place "500 tokens · all 3 fit…" came on the way; the last place starts "10,000 tokens · all 3 fit" |
| 4 | Still holding, move just past the suggested-place mark. | The readout starts "500 tokens · all 3 fit" |
| 5 | Let go. | The Changes tray says "Set the skill list limit of Codex to 500 tokens" |
| 6 | Click **Apply**. | **Undo** shows; Codex's config.toml holds skills.max_context_tokens 500; the page says "The limit was changed after this chat: it is 500 tokens now." |
| 7 | Click **Undo**. | config.toml is as before |

</details>
<details>
<summary>C22. At Codex's top limit there is one window, one sentence on Context, and only the set limit after Apply</summary>

**Why:** A Codex user with many skills would be told the top limit fixes everything, or see two limits.<br>
**Test:** `test_codex_top_limit.py::test_one_window_one_sentence_and_the_label_of_the_limit_set`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: 150 long Codex skills, and a Codex chat that sent only names. Open Context and click **Codex**. | **Codex** is pressed; the page says "Estimate: On a 272K window"; only one window card shows; the page says "10,000 tokens: no skill is left out, N of N cut short" |
| 2 | Go to Overview. | The "Skill list in Codex" card says "N skills appeared by name only in the last chat." and not "leaves none out"; its button is **Open in Context** |
| 3 | Go back to Context on Codex and click **Set to 10,000 tokens**. | **Codex** is pressed; the Changes tray says "Set the skill list limit of Codex to 10,000 tokens" |
| 4 | Click **Apply**. | **Undo** shows; config.toml holds skills.max_context_tokens 10000; the page says "the limit is 10,000 tokens now"; still one window card; no "Default limit" |
| 5 | Click **Undo**. | config.toml is as before |

</details>

</details>

<details>
<summary><b>The estimate after changes</b> · 5</summary>

<details>
<summary>C23. Skills added after the chat keep the chat's fact and show an estimate for now</summary>

**Why:** A person would not learn that new skills push more descriptions out of the list.<br>
**Test:** `test_context_now.py::TestAdded::test_skills_added_after_the_chat_are_said_and_drawn_as_an_estimate`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: two new skills, changelog and api-review, are written after the last chat. Open Context on Claude Code. | The **Skill list limit** handle shows; the page says "4 of 20 skills showed only a name."; the "200K window, Last chat" card says "4 of 20 showed only a name" |
| 2 | Look at the estimate under the fact, the bar and the skill groups. | The page says "Your skills changed after this list was sent. Start a new chat to see the new list." and "Estimate: On a 200K window, 6 of 22 skills would show only a name."; the picture is labelled "Skill list now, estimate"; 16 skills show a description and 6 only a name; 6 bar pieces are over the limit; changelog and api-review each show once among the name-only skills; the handle reads "1% now · 6 of 22 show only a name" |
| 3 | Click the **1M window, Estimate** card. | "Your skills changed after this list was sent…" is gone; 22 skills show, all 22 with a description and none name-only |

</details>
<details>
<summary>C24. A skill turned off and applied shows as an estimate until Undo</summary>

**Why:** After turning a skill off, a person would not see what the next chat will get.<br>
**Test:** `test_context_now.py::test_a_skill_turned_off_after_the_chat_is_said_at_rest_until_undo`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code. | The **Skill list limit** handle shows; the page says "4 of 20 skills showed only a name." and not "Your skills changed after this list was sent…"; the picture is labelled "Skill list"; 16 skills show a description and 4 only a name |
| 2 | Click the dataviz skill and choose **Off** in Details. | Details show dataviz; the page says "After Apply, estimate: On a 200K window, every skill would keep" |
| 3 | Click **Apply**. | **Undo** shows; Claude Code's settings file has skillOverrides dataviz "off"; the page still says "4 of 20 skills showed only a name." and now "Your skills changed after this list was sent…", "Estimate: On a 200K window, every skill would keep its", "Estimate: about N characters left before"; the picture is labelled "Skill list now, estimate"; 19 skills show a description and 0 only a name; no bar piece is over the limit; dataviz shows as off |
| 4 | Click **Undo**. | The settings file is as before; "Your skills changed…" is gone; the picture is labelled "Skill list"; 16 with a description and 4 name-only again |

</details>
<details>
<summary>C25. After the limit is raised the bar shows that everything would fit now</summary>

**Why:** After raising the limit a person would still see skills marked as not sent.<br>
**Test:** `test_context_now.py::test_after_the_limit_is_raised_the_bar_shows_what_would_fit_now`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code. | The **Skill list limit** handle shows; the label "Over the limit: not sent" shows on the bar |
| 2 | Focus the handle, press Right arrow, then Enter. | The Changes tray says "Set the skill list limit of Claude Code to 1.1%" |
| 3 | Click **Apply**. | **Undo** shows; the page says "The limit was changed after this chat: it is 1.1% now." and "4 of 20 skills showed only a name."; the picture is labelled "Skill list now, estimate"; no bar piece is over the limit; no "Over the limit: not sent" label; 20 skills show a description and 0 only a name |

</details>
<details>
<summary>C26. Codex skills added after the chat show an estimate, and turning them off clears it</summary>

**Why:** A Codex user would not learn that new skills get their descriptions cut.<br>
**Test:** `test_context_now.py::TestCodexAdded::test_codex_skills_added_after_the_chat_are_said_and_drawn_as_an_estimate`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the sample's Codex skills are removed; a newer Codex chat sent alpha, beta and gamma whole; later1 and later2 are added after it. Open Context and click **Codex**. | **Codex** is pressed; the page says "all 3 skills were sent with full descriptions."; the "Last chat · Nov 20" card says "All 3 sent in full" |
| 2 | Look at the estimate, the bar and the skill groups. | The page says "Your skills changed after this list was sent…" and "Estimate: On a …K window, … 4 of 5 desc…"; the picture is labelled "Skill list now, estimate"; 1 skill shows in full and 4 cut; 4 bar pieces are over the limit; later1 and later2 are cut, each with "N of M" after its name; the handle reads "… now · 4 of 5 cut short"; only one window card shows |
| 3 | Choose **Off** for later1, then for later2, in their Details. | Details show each skill; the verdict says "every skill would keep its full description"; the handle reads "… now · all 3 fit"; 3 skills in full and 0 cut |

</details>
<details>
<summary>C27. A Codex skill turned off and applied shows as an estimate until Undo</summary>

**Why:** After turning a Codex skill off, a person would not see what the next chat will get.<br>
**Test:** `test_context_now.py::TestCodexOff::test_a_codex_skill_turned_off_after_the_chat_is_said_at_rest_until_undo`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the sample's Codex skills are removed and a newer Codex chat is written with alpha, beta, gamma on a tiny window, two cut short. Open Context and click **Codex**. | **Codex** is pressed; the page says "2 of 3 descriptions were cut to N–M characters" and not "Your skills changed…"; the picture is labelled "Skill list"; 1 skill in full and 2 cut |
| 2 | Click gamma and choose **Off** in Details. | Details show gamma; the page says "After Apply, estimate: " |
| 3 | Click **Apply**. | **Undo** shows; config.toml holds "enabled = false"; the page still says "2 of 3 descriptions were cut…" and now "Your skills changed…", "Estimate: On a NK window, every skill would keep its full description", "Estimate: about N tokens left before"; the picture is labelled "Skill list now, estimate"; 2 in full and 0 cut; no bar piece is over the limit; gamma shows as off |
| 4 | Click **Undo**. | config.toml is as before; "Your skills changed…" is gone; the picture is labelled "Skill list"; 1 in full and 2 cut again |

</details>

</details>

<details>
<summary><b>Counts and skill states</b> · 7</summary>

<details>
<summary>C28. A skill removed since the chat is left out of the count</summary>

**Why:** A removed skill would still count against the limit and the suggested fix would be wrong.<br>
**Test:** `test_context_numbers.py::test_a_skill_removed_since_the_chat_is_gone_from_the_count`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the brandkit skill folder is deleted after the last chat. Open Context on Claude Code. | The **Skill list limit** handle shows; the page says "Your skills changed after this list was sent." and "3 of 19 skills would show only a name"; no brandkit skill shows; no "Skills Kitden cannot place"; the fix line says "1.1%: all 19 skills fit" |

</details>
<details>
<summary>C29. Your own dataviz and the built-in dataviz show as two skills</summary>

**Why:** A person's own skill would be hidden behind a built-in one of the same name.<br>
**Test:** `test_context_numbers.py::test_a_skill_of_yours_named_like_a_built_in_one_is_a_skill_of_its_own`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the person adds their own dataviz skill after the chat (Claude Code has a built-in one). Open Context on Claude Code. | The **Skill list limit** handle shows; the page says "Your skills changed after this list was sent."; dataviz is in the "Built into Claude Code" group and in the "Your skills" group |

</details>
<details>
<summary>C30. Each of two dataviz skills opens its own Details and only the built-in one changes</summary>

**Why:** A person would read or switch off the wrong one of two skills with one name.<br>
**Test:** `test_context_numbers.py::test_each_of_two_skills_of_one_name_opens_its_own_details`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the person adds their own dataviz skill. Open Context on Claude Code. | The **Skill list limit** handle shows |
| 2 | Click dataviz in "Your skills". | Details say "My own charts." |
| 3 | Focus dataviz in "Built into Claude Code" and press Enter. | Details say "Built into Claude Code" and not "My own charts."; the built-in pill is selected, the own one is not |
| 4 | Focus your own dataviz and press Space. | Details say "My own charts." |
| 5 | Focus the built-in dataviz, press Enter, click **Off**. | The built-in pill is marked as changed, the own one is not; the preview asks to change only Claude Code's built-in dataviz |

</details>
<details>
<summary>C31. Turning off one of two dataviz skills leaves the other on the bar</summary>

**Why:** Turning off one skill would also drop another skill of the same name from the estimate.<br>
**Test:** `test_context_numbers.py::test_the_estimate_turns_off_only_the_one_of_two_skills_of_one_name`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the person adds their own dataviz skill. Runs twice: once turning off the one in "Your skills", once the one "Built into Claude Code". Open Context on Claude Code. | The **Skill list limit** handle shows; the bar has 2 dataviz pieces of different widths |
| 2 | Click the dataviz to turn off and click **Off** in Details. | The verdict says "After Apply, estimate:"; the page's estimate turns off only that skill (key dataviz#2 for yours, dataviz for the built-in); that pill waits to go off; the other one shows normal (not waiting, not apart, not name-only, not off); 1 dataviz piece is left on the bar |
| 3 | Press the dataviz piece left on the bar. | Details show the other skill ("My own charts." or "Built into…") |

</details>
<details>
<summary>C32. A large setup gets the largest share as the fix, and the built-in skills' cost is said</summary>

**Why:** A person with many skills would get no fix and no reason why the list is full.<br>
**Test:** `test_context_numbers.py::test_a_large_setup_gets_the_largest_share_and_the_cause_in_view`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: 40 more long skills, and a new Claude Code chat. Open Context on Claude Code. | The **Skill list limit** handle shows; the fix line says "4%: 21 of 60 skills still show only a name" with a **Set to 4%** button; the page says "Claude Code's built-in skills always keep their description: they take 7,604 of the 8,000 characters." |
| 2 | Press Right arrow on the handle 11 times, reading it each time. | The count of name-only skills (of 60) never goes up from one place to the next |

</details>
<details>
<summary>C33. A skill off for all projects reads Off, and an unused skill says not used</summary>

**Why:** A person would think a skill is off only in one project, or could not spot skills they never use.<br>
**Test:** `test_context_counts.py::test_off_for_all_projects_reads_off_and_an_unused_skill_says_not_used`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: brandkit turned off in the user's Claude Code settings; brainstorming and dup-a to dup-d copied into Claude Code's and Cursor's skill folders | — |
| 2 | Open Context on Claude Code | The brandkit pill says "Off" and not "in atlas"; the release-notes pill says "not used"; the superpowers:brainstorming pill does not say "not used" |

</details>
<details>
<summary>C34. A picked project with no chat shows its own skill states</summary>

**Why:** With a project picked, pills would show another project's on/off states and mislead the person.<br>
**Test:** `test_last_tails.py::test_a_picked_project_with_no_chat_shows_its_own_states`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: skills woff and poff; woff off in website's settings, poff off in atlas's | — |
| 2 | Open Context with website picked | The window card says "in atlas"; woff's tag reads "Off"; poff shows and does not say "Off"; the superpowers group says "website's own settings set this plugin" |
| 3 | Pick All projects | poff's tag reads "Off in atlas"; woff does not say "Off" |

</details>

</details>

<details>
<summary><b>Codex skills</b> · 3</summary>

<details>
<summary>C35. A Codex skill turned off stays on Context, struck through, with its On switch</summary>

**Why:** A person could not find a Codex skill they turned off to turn it back on.<br>
**Test:** `test_context_numbers.py::test_a_codex_skill_turned_off_stays_struck_through_with_its_switch`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: a Codex skill "later" is added after the last Codex chat and turned off in config.toml. Open Context and click **Codex**. | The later skill shows as off |
| 2 | Click it. | Details say "Off: your next chat does not list it." and show an **On** button |

</details>
<details>
<summary>C36. Codex's own skills have a switch</summary>

**Why:** A person could not turn off a skill Codex brings, and would be told Kitden lost a skill file that it actually read.<br>
**Test:** `test_context_numbers.py::test_codex_own_skills_have_a_switch`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context and click **Codex**. The sample's skill-installer is under ~/.codex/skills/.system and in the last Codex chat. | skill-installer is in the "Built into Codex" group; the page does not say "Kitden did not find this skill's file" |
| 2 | Open the Codex group and click skill-installer. | Details show an **Off** button |

</details>
<details>
<summary>C37. A Codex skill inside another skill's folder has its own switch</summary>

**Why:** A person could not turn off a nested skill alone, or turning it off would take the outer skill too.<br>
**Test:** `test_codex_nested.py::test_a_codex_skill_inside_another_one_has_a_switch_on_context`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: a newer Codex chat only; skill qdrant with hybrid-search inside its folder; keep a copy of Codex's config file | — |
| 2 | Open Context and press **Codex**; click the hybrid-search pill | Details show "hybrid-search" |
| 3 | Press **Off** in Details | — |
| 4 | Press **Apply** in the Changes tray | **Undo** shows; Codex's config file names hybrid-search's file; hybrid-search is drawn off; qdrant stays on |
| 5 | Press **Undo** | Codex's config file is back as it was |

</details>

</details>

<details>
<summary><b>Details and switches</b> · 6</summary>

<details>
<summary>C38. A cut skill's Details name the same fix as Context</summary>

**Why:** Details and Context would give a person two different fixes for one problem.<br>
**Test:** `test_context_numbers.py::test_a_cut_skills_details_name_the_fix_context_names`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code. | The **Skill list limit** handle shows |
| 2 | Click the brandkit skill. | Details say "No room for its description. Set to 1.1% gives it room." |

</details>
<details>
<summary>C39. All projects on Context names the last chat's folder, and the Library says the same</summary>

**Why:** A person would not learn that a plugin is off in one project because of that project's own settings.<br>
**Test:** `test_one_state.py::test_all_projects_on_context_names_the_last_chats_folder`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: Codex's browser plugin is off in atlas's config (and the other sample changes as above) | — |
| 2 | Open **Context** and click the **Codex** card | **Codex** is pressed; the first card's label says "Last chat · … · in atlas"; the browser plugin group says "atlas's own settings set this plugin" |
| 3 | Open browser@openai-bundled's Details in the Library | Details say "Codex loads it in every project except atlas: atlas's own settings turn it off there." and "On · Off in atlas"; they do not say "Codex loads it in every project." |

</details>
<details>
<summary>C40. A Codex skill that is off has the same switch on Context and in the Library</summary>

**Why:** Context and the Library would offer different switches for the same skill, or turning it on would not reach Codex's config.<br>
**Test:** `test_same_actions.py::test_a_codex_skill_that_is_off_turns_on_from_context_and_the_library`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: Codex's code-review skill is off in config.toml; atlas's local settings turn superpowers off | — |
| 2 | Open **Context**, click the **Codex** card, then the code-review pill | **Codex** is pressed; the "Codex · all projects" switch has **On**, **Off**; Details say "Codex has no Name only setting." |
| 3 | Open code-review's Details in the Library | **Off** is pressed in its "Codex · all projects" switch |
| 4 | Click **On**, then **Apply** | 1 change is recorded; **Undo** shows; config.toml has code-review with enabled = true |

</details>
<details>
<summary>C41. With a project picked, a plugin has the Library's switches on Context</summary>

**Why:** A person in a project view would get fewer or other plugin actions on Context than in the Library.<br>
**Test:** `test_same_actions.py::test_with_a_project_picked_a_plugin_has_the_librarys_switches_on_context`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: atlas's local settings turn superpowers off (and Codex's code-review is off) | — |
| 2 | In the Library for project atlas, open superpowers' Details | **Follow all projects…** shows; it is among the plugin's switch buttons |
| 3 | Open **Context** for atlas and look at the superpowers group | Its switches are the same buttons as in the Library, in the same order, with **Follow all projects…**; no "no switch here" |

</details>
<details>
<summary>C42. A skill has one Details panel on Context and in the Library</summary>

**Why:** Context and the Library would offer different actions for the same skill.<br>
**Test:** `test_one_panel.py::test_a_skill_has_one_details_panel_on_context_and_in_the_library`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: atlas's local settings turn brandkit off | — |
| 2 | Open **Context** and click the brandkit pill | The **Skill list limit** handle shows; Details show "brandkit" and "Size" |
| 3 | Note the action buttons, with **More** opened | — |
| 4 | Open brandkit's Details in the Library | Details show "brandkit"; the action buttons are the same, in the same order (leaving out **Show in Context**); they include **Turn off in some projects…** |

</details>
<details>
<summary>C43. A skill off in the last chat's project says where</summary>

**Why:** A person would think a skill is on everywhere when it is off in the project of their last chat.<br>
**Test:** `test_one_panel.py::test_a_skill_off_in_the_last_chats_project_says_where`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: atlas's local settings turn brandkit off (the last Claude Code chat was in atlas) | — |
| 2 | Open **Context** | The **Skill list limit** handle shows; the brandkit pill says "Off in atlas" |
| 3 | Click the brandkit pill | Details say "On · Off in atlas" and "every project except atlas"; no "no switch here" |

</details>

</details>

<details>
<summary><b>Pick several skills</b> · 8</summary>

<details>
<summary>C44. A drag across pills picks every pill it crosses and opens no Details</summary>

**Why:** A person could not pick a row of skills in one move, or a drag would open Details by mistake.<br>
**Test:** `test_context_pick.py::test_a_drag_from_a_pill_picks_what_it_crosses_and_opens_no_details`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code | The **Your skills** group has 3 pills |
| 2 | Press the mouse on the first pill (brandkit), drag across to the third (shared-style), let go | All 3 pills in **Your skills** are picked; the bar says "3 selected"; Details are not open; no selection band is left on the page |

</details>
<details>
<summary>C45. Cmd/Ctrl-click and Shift-click pick skills, a plain click still opens Details</summary>

**Why:** A person could not pick a range of skills, or picking would take away the plain click that opens Details.<br>
**Test:** `test_context_pick.py::test_cmd_click_and_shift_click_pick_and_a_plain_click_opens_details`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code | — |
| 2 | Cmd/Ctrl-click the first pill of **Your skills** | The bar says "1 selected" |
| 3 | Shift-click the third pill of **Your skills** | The bar says "3 selected"; the picked pills are brandkit, release-notes, shared-style; Details are not open |
| 4 | Click the dataviz pill with no key held | Details open and show "dataviz"; still 3 pills picked |

</details>
<details>
<summary>C46. Shift+Space picks a skill from the keyboard and Escape lets the pick go</summary>

**Why:** A keyboard user could not pick skills, or the key would scroll the page or open Details instead.<br>
**Test:** `test_context_pick.py::test_shift_space_picks_from_the_keyboard_and_escape_lets_go`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code; put focus on the release-notes pill in **Your skills** | — |
| 2 | Press Shift+Space | release-notes is picked; the bar says "1 selected"; Details are not open; the page did not scroll |
| 3 | Press Escape | No pill is picked; the bar is hidden |
| 4 | Put focus on release-notes again and press Space alone | Details open |

</details>
<details>
<summary>C47. Picking a skill and pressing Clear move no pill on the page</summary>

**Why:** The pills would jump when the pick bar shows or hides, and a person would click the wrong skill.<br>
**Test:** `test_context_pick.py::test_picking_and_clearing_leave_every_pill_where_it_was`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code; scroll **Your skills** to the top of the view | — |
| 2 | Cmd/Ctrl-click brandkit | The bar says "1 selected"; every pill of the groups is where it was |
| 3 | Press **Clear** in the bar | The bar is hidden; every pill is where it was |
| 4 | Scroll **Your skills** to the middle of the view; Cmd/Ctrl-click brandkit | The bar says "1 selected"; every pill is where it was |
| 5 | Press **Clear** in the bar | The bar is hidden; every pill is where it was |

</details>
<details>
<summary>C48. Turning off two picked skills is one Apply and one Undo</summary>

**Why:** Turning off several skills would make many changes to apply and undo one by one, or Undo would leave the settings changed.<br>
**Test:** `test_context_pick.py::test_turn_off_two_skills_is_one_apply_and_one_undo`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: keep a copy of Claude Code's settings file; open Context on Claude Code | — |
| 2 | Cmd/Ctrl-click brandkit and shared-style | The bar says "2 selected" |
| 3 | Press **Turn off** in the bar | The Changes tray shows **Apply all**; the page asked for one preview only; the brandkit and shared-style pills both say "in preview" |
| 4 | Press **Apply all** | **Undo** shows; brandkit and shared-style are drawn off; Kitden recorded one change |
| 5 | Press **Undo** | The settings file is back as it was; the one change is "undone"; neither pill is drawn off |

</details>
<details>
<summary>C49. Escape first lets the pick go, a second Escape closes Details</summary>

**Why:** One Escape would throw away both the pick and the open Details, or never close Details.<br>
**Test:** `test_context_pick.py::test_escape_lets_the_pick_go_first_and_then_closes_details`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code; click the dataviz pill | Details open |
| 2 | Cmd/Ctrl-click brandkit and shared-style | The bar says "2 selected" |
| 3 | Press Escape | The bar is hidden; no pill is picked; Details are still open |
| 4 | Press Escape again | Details close |

</details>
<details>
<summary>C50. The pick mark is not cut off, and the whole group head folds the group</summary>

**Why:** The check mark on a picked pill would be cut off, or a press low on a group head would start a selection band instead of folding the group.<br>
**Test:** `test_context_pick.py::test_the_whole_group_head_folds_the_group_and_a_badge_is_whole`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code; scroll **Your skills** into view | — |
| 2 | Cmd/Ctrl-click the first pill of the group | Its check mark is inside the group's open area, not cut off at the top; no pill moved |
| 3 | Press **Clear** in the bar | — |
| 4 | Press the mouse on the lowest pixels of the group head and drag down and right | No selection band is drawn |
| 5 | Let go; click the lowest pixels of the group head | The group is folded |

</details>
<details>
<summary>C51. A pill reached by the keyboard is not hidden under the stuck pick bar</summary>

**Why:** A keyboard user would move focus to a pill they cannot see, because the pick bar covers it.<br>
**Test:** `test_context_pick.py::test_a_pill_reached_by_tab_is_not_under_the_stuck_bar`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code; Cmd/Ctrl-click brandkit | The bar says "1 selected" |
| 2 | Setup: add room under the page and scroll so the pick bar sticks to the top and release-notes sits just under it | The pick bar is stuck at the top of the content |
| 3 | Put focus on the release-notes pill | The whole pill is below the stuck bar |

</details>

</details>

<details>
<summary><b>The chat menu</b> · 11</summary>

<details>
<summary>C52. Pick another chat by keys and go back to the last chat</summary>

**Why:** A person could not look at an older chat's skill list, or could not get back to their last chat.<br>
**Test:** `test_chat_menu.py::test_pick_a_chat_and_go_back`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code | The window card's label reads "Last chat · Oct 1 · in atlas" |
| 2 | Put focus on the label and press ArrowDown | The **Chats** menu has focus; it has 11 rows; the first row says "you wrote here last" and starts with "Oct 1, " a time " · Sonnet 4.6 · atlas" |
| 3 | Press ArrowDown, then Enter | The label reads "Chat · Sep 29 · in sandbox"; the verdict starts "In this chat on Sep 29, "; the line under the cards says "Another chat, not your last one."; focus is on the label |
| 4 | Press **Back to your last chat** | The label reads "Last chat · Oct 1 · in atlas"; the "Another chat" line is gone; the verdict starts "In your last chat on Oct 1, "; focus is on the label |

</details>
<details>
<summary>C53. Escape closes the chat menu and gives focus back to the label</summary>

**Why:** A keyboard user would be stuck in an open menu or lose their place on the page.<br>
**Test:** `test_chat_menu.py::test_escape_closes_the_menu`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code | The label reads "Last chat · Oct 1 · in atlas" |
| 2 | Click the label | The **Chats** menu shows |
| 3 | Press Escape | The menu is hidden; focus is on the label; the label says its menu is closed |

</details>
<details>
<summary>C54. Reload, Back and Forward keep the picked chat</summary>

**Why:** A reload or the browser's Back button would lose the chat a person picked.<br>
**Test:** `test_chat_menu.py::test_back_and_reload_keep_the_pick`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code | The label reads "Last chat · Oct 1 · in atlas" |
| 2 | Click the label and pick the Sep 28 row | The label reads "Chat · Sep 28 · in atlas · started by an agent"; the address names the chat |
| 3 | Reload the page | The label still reads "Chat · Sep 28 · in atlas · started by an agent" |
| 4 | Press the browser's Back | The label reads "Last chat · Oct 1 · in atlas"; no "Another chat" line |
| 5 | Press the browser's Forward | The label reads "Chat · Sep 28 · in atlas · started by an agent"; the "Another chat" line shows |

</details>
<details>
<summary>C55. Changing the client or the project drops the picked chat</summary>

**Why:** An old chat picked for one client or project would show under another one, with wrong facts.<br>
**Test:** `test_chat_menu.py::test_client_or_project_change_drops_the_pick`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code | The label reads "Last chat · Oct 1 · in atlas" |
| 2 | Pick the Sep 28 row in the chat menu | The "Another chat" line shows |
| 3 | Press **Codex** | The label reads "Last chat · Oct 1 · in atlas"; the address names no chat |
| 4 | Press **Claude Code** | The label reads "Last chat · Oct 1 · in atlas" |
| 5 | Pick the Sep 26 row in the chat menu | The label reads "Chat · Sep 26 · in sandbox · a scheduled task" |
| 6 | Pick atlas in the **Project** menu at the top | The label reads "Last chat · Oct 1"; the address names no chat |
| 7 | Press the browser's Back | The label reads "Chat · Sep 26 · in sandbox · a scheduled task" |

</details>
<details>
<summary>C56. An address with a chat that does not exist shows the last chat</summary>

**Why:** An old link to a chat that is gone would show an empty or broken page.<br>
**Test:** `test_chat_menu.py::test_a_stale_id_in_the_address_shows_the_default`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Go to Context with an unknown chat in the address | The label reads "Last chat · Oct 1 · in atlas"; no "Another chat" line; the chat is dropped from the address |

</details>
<details>
<summary>C57. A chat picked on Context does not change the Overview's skill list card</summary>

**Why:** The Overview would report on an old chat a person only looked at, not their last one.<br>
**Test:** `test_chat_menu.py::test_the_overview_still_reads_the_default`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code | The label reads "Last chat · Oct 1 · in atlas" |
| 2 | Pick the Sep 23 row in the chat menu | The label reads "Chat · Sep 23 · in sandbox" |
| 3 | Go to the Overview | The **Skill list in Claude Code** card says "4 skills appeared by name only in the last chat." |
| 4 | Pick the website project | The card still says "4 skills appeared by name only in the last chat." |

</details>
<details>
<summary>C58. A long chat label wraps inside the card on a phone</summary>

**Why:** On a narrow screen a long label would push the page sideways or spill out of its card.<br>
**Test:** `test_chat_menu.py::test_a_long_label_wraps_on_a_phone`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: a window 400 by 900 pixels; open Context on Claude Code | The label reads "Last chat · Oct 1 · in atlas" |
| 2 | Pick the Sep 26 row in the chat menu | The label reads "Chat · Sep 26 · in sandbox · a scheduled task"; the page is not wider than the window; the label stays within the window card's left and right edges |
| 3 | Close the window | The page had no errors |

</details>
<details>
<summary>C59. A rescan while the chat menu is open keeps the menu, its row and the focus</summary>

**Why:** A settings change on disk would close the menu under a person's hands while they choose.<br>
**Test:** `test_chat_menu.py::test_a_live_rescan_keeps_the_menu_open`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code | The label reads "Last chat · Oct 1 · in atlas" |
| 2 | Click the label | The **Chats** menu has focus |
| 3 | Press ArrowDown twice | The active row is Sep 28 |
| 4 | Setup: change a value in Claude Code's settings file and wait until Kitden's rescan has finished | The menu still shows and has focus; the active row is still Sep 28 |
| 5 | Press Escape | The label reads "Last chat · Oct 1 · in atlas" |

</details>
<details>
<summary>C60. A chat run in a worktree that is gone is named by its project</summary>

**Why:** The label would show a long worktree folder name instead of the project a person knows.<br>
**Test:** `test_chat_label.py::test_a_chat_in_a_worktree_is_in_its_project`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the sample's last chat moved into a worktree folder of atlas that no longer exists | — |
| 2 | Open Context on Claude Code | The label reads "Last chat · Oct 1 · in atlas"; the label is not cut |

</details>
<details>
<summary>C61. A project's chats include those run in its worktrees</summary>

**Why:** With a project picked, chats run in its worktrees would be missing and an older chat would show.<br>
**Test:** `test_chat_label.py::test_a_projects_chats_include_its_worktrees`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: atlas is a git repository; the sample's last chat moved into its worktree fix-it | — |
| 2 | Open Context on Claude Code | The label reads "Last chat · Oct 1 · in atlas" |
| 3 | Pick the atlas project | The label reads "Last chat · Oct 1" |
| 4 | Click the label | The first row in **Chats** says "Oct 1" and "atlas" |

</details>
<details>
<summary>C62. A long label ends in dots and the card title stays on one line</summary>

**Why:** A long project name would break the window card or spill out of it.<br>
**Test:** `test_chat_label.py::test_a_long_label_ends_in_dots_and_the_title_stays_on_one_line`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the sample's last chat moved into a project folder with a very long name | — |
| 2 | Open Context on Claude Code | The label reads "Last chat · Oct 1 · in " and the long name; the card's title is on one line; the label's words end in "…" and are cut; the label ends inside the card |
| 3 | Point at the label | Its hover text is the whole label |

</details>

</details>

<details>
<summary><b>Compare two chats</b> · 12</summary>

<details>
<summary>C83. Twenty then sixteen: four changed rows, and Show all the rest</summary>

**Why:** A person would not see which skills lost their description between two chats.<br>
**Test:** `test_chat_compare.py::test_twenty_then_sixteen_shows_four_changed_and_show_all_the_rest`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: in project site20 an older chat sent 20 skills in full, a newer one 16 in full and 4 by name only; open Context on Claude Code in site20 | **Compare with…** shows under the chat menu |
| 2 | Click **Compare with…** and pick the Nov 5 row | Details say "Claude Code", "Earlier" and "Later" with each chat's date and model, and "4 changed"; the rows are s16 to s19, each "Full description" then "Name only"; the columns are named Skill, Earlier, Later |
| 3 | Click **Show all** | 20 rows |
| 4 | Click **Show all** again | 4 rows; the chat menu still reads "Last chat · Nov 10" and the address has no chat |

</details>
<details>
<summary>C84. The rows that could not be checked, with their reason</summary>

**Why:** A skill whose file changed since would be counted as a change Kitden cannot prove.<br>
**Test:** `test_chat_compare.py::test_the_rows_that_could_not_be_checked`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: in project lab two chats sent the same two skills, on two models, and one skill's file changed between them; open Context in lab | — |
| 2 | Compare with the Nov 5 chat | "No confirmed changes", "Models differ.", "0 changed · 1 unknown"; one row, u1, "Unknown" with "File changed since" |
| 3 | Click **Show all** | 2 rows |

</details>
<details>
<summary>C85. Open and close by keyboard; focus and scroll come back</summary>

**Why:** A keyboard user would lose their place after looking at a comparison.<br>
**Test:** `test_chat_compare.py::test_open_and_close_by_keyboard_puts_focus_back`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context in site20; scroll a little; focus **Compare with…** and press ArrowDown | **Chats to compare** has focus, with one row |
| 2 | Press Escape | The menu is gone; focus is on **Compare with…** |
| 3 | Press ArrowDown, then Enter | Details say "4 changed" |
| 4 | Press Enter on **Close** | Details are gone; focus is on **Compare with…**; the page is scrolled as before; the chat shown is the same |

</details>
<details>
<summary>C86. On a phone each skill is a stacked pair</summary>

**Why:** Two columns would not fit a narrow screen and the page would scroll sideways.<br>
**Test:** `test_chat_compare.py::test_a_narrow_screen_shows_stacked_pairs`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: a window 400 by 860 pixels; open Context in site20 and compare with the Nov 5 chat | 4 rows; each cell says its side: "Earlier: Full description", "Later: Name only", under the skill's name; nothing scrolls sideways |

</details>
<details>
<summary>C87. A chat gone since the menu listed it: the reason, and Compare with… again</summary>

**Why:** A missing log would show nothing, or another chat in its place.<br>
**Test:** `test_chat_compare.py::test_a_log_gone_since_the_menu_listed_it`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context in site20 and click **Compare with…** | One row |
| 2 | Setup: delete that chat's log; pick the row | Details are titled "Chat not found in this project" |
| 3 | Click **Compare with…** in Details | Details close; the menu opens again with no row and says "Needs two Claude Code chats in this project." |

</details>
<details>
<summary>C88. An answer that comes after another client is picked is dropped</summary>

**Why:** A slow comparison would open over the page of another client.<br>
**Test:** `test_chat_compare.py::test_an_answer_after_another_client_is_dropped`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: hold the comparison's answer; open Context in site20 and compare with the first row | — |
| 2 | Click **Codex**, then let the answer go | No **Compare with…** for Codex here; no comparison opens |

</details>
<details>
<summary>C89. Page load asks for no comparison; one chat says what is needed</summary>

**Why:** Opening Context would read every chat, or offer a comparison that cannot work.<br>
**Test:** `test_chat_compare.py::test_page_load_sends_no_comparison_and_one_chat_says_what_is_needed`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context with All projects | — |
| 2 | Open Context in solo, which has one chat, and reload | — |
| 3 | Click **Compare with…** | No row; "Needs two Claude Code chats in this project." |
| 4 | Press Escape | Focus is on **Compare with…**; no comparison was asked since the page opened |

</details>
<details>
<summary>C90. A pick right after a held refresh shows the comparison</summary>

**Why:** A setup file that changes while the menu is open would make the pick do nothing.<br>
**Test:** `test_chat_compare.py::test_a_pick_right_after_a_held_refresh_shows_the_comparison`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context in site20 and click **Compare with…** | One row |
| 2 | Setup: write `~/.claude.json` again; wait a moment; pick the row | "4 changed"; the comparison was asked twice |

</details>
<details>
<summary>C91. A slow comparison keeps the focus on Compare with…</summary>

**Why:** A keyboard user would lose their place while a long chat is read.<br>
**Test:** `test_chat_compare.py::test_a_slow_comparison_keeps_the_focus_on_compare_with`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: hold the comparison's answer; in site20 focus **Compare with…**, press Down and Enter | — |
| 2 | Wait 0.8 s | **Compare with…** is busy and keeps the focus |
| 3 | Let the answer through | Details show "4 changed" and take the focus; **Compare with…** is no longer busy |
| 4 | Press Enter on Close | Focus is on **Compare with…** |

</details>
<details>
<summary>C92. All projects compares in the shown chat's own project</summary>

**Why:** With no project picked the comparison could not be found, or would mix projects.<br>
**Test:** `test_chat_compare.py::test_all_projects_compares_in_the_shown_chats_own_project`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the newest chat is in project fresh, which has one other chat; open Context with All projects | The chat menu reads "Last chat · Nov 12 · in fresh"; **Compare with…** shows |
| 2 | Click **Compare with…** | One row, fresh's Nov 5 chat |
| 3 | Pick it | "The same skills appeared in the same form." |

</details>
<details>
<summary>C93. Back to another chat closes the comparison</summary>

**Why:** Details would keep a comparison that is not about the chat shown.<br>
**Test:** `test_chat_compare.py::test_back_to_another_chat_closes_the_comparison`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: open Context in site20; pick the Nov 5 chat from the chat menu | The chat menu reads "Chat · Nov 5…"; the address holds the chat |
| 2 | Compare with the Nov 10 chat | Details say "4 changed" |
| 3 | Press the browser's Back | The chat menu reads "Last chat · Nov 10"; Details are gone |

</details>
<details>
<summary>C94. On a phone the note for one chat keeps its width</summary>

**Why:** The note would wrap into a narrow column of short lines.<br>
**Test:** `test_chat_compare.py::test_on_a_narrow_screen_the_needs_two_note_keeps_its_width`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: a window 400 by 860 pixels; open Context in solo, which has one chat; click **Compare with…** | "Needs two Claude Code chats in this project." in at most two lines, inside the screen |

</details>

</details>

<details>
<summary><b>Groups and plugins</b> · 7</summary>

<details>
<summary>C63. A plugin's switch waiting in the preview counts in the verdict and on the limit line</summary>

**Why:** A person would not see what turning off a plugin does to the skill list before they apply it.<br>
**Test:** `test_context_off.py::test_a_plugins_switch_waiting_in_the_preview_counts_in_the_verdict_and_on_the_line`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code | The limit handle reads "1% now · 4 of 20 show only a name" |
| 2 | Click the superpowers:brainstorming pill | Details list **Plugin** first; they say "The switch is superpowers's: it turns the whole plugin off" and "Turns off all of superpowers: 2 skills." |
| 3 | Press **Turn off superpowers** in Details | The verdict says "After Apply, estimate: On a 200K window, 1 of 18 skills"; the group going off holds brainstorming and planning; its header starts "Off · in preview"; the Changes tray says "Turns off all of superpowers: 2 skills."; the limit handle reads "1% now · 1 of 18 show only a name" |
| 4 | Press **Turn off superpowers** in Details again | **Apply** in the tray is hidden; the limit handle reads "1% now · 4 of 20 show only a name" |

</details>
<details>
<summary>C64. After Apply a plugin's skills are off at once, counted when the chat cannot be replayed</summary>

**Why:** After turning off a plugin a person would still see its skills on, or a wrong estimate, until a new chat.<br>
**Test:** `test_context_off.py::TestCounted::test_after_apply_the_plugins_skills_are_off_at_once_and_counted`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: turn each skill's use count round in Claude Code's file so Kitden cannot rebuild the last chat's list; keep a copy of the settings file; open Context on Claude Code | No pill is off |
| 2 | Click the superpowers:brainstorming pill | Details list **Plugin** first; they say "The switch is superpowers's: it turns the whole plugin off" and "Turns off all of superpowers: 2 skills." |
| 3 | Press **Turn off superpowers** | The verdict says "After Apply, estimate: On a 200K window, about 1 of 18 skills would show only a name. Kitden counted them"; the limit handle reads "1% now · about 1 of 18 show only a name" |
| 4 | Press **Apply** in the Changes tray | **Undo** shows; the settings file turns superpowers@demo-market off; the page still says "4 of 20 skills showed only a name"; brainstorming and planning are drawn off; there is one off group, with **Turn on superpowers**; the page says "Estimate: On a 200K window, about 1 of 18 skills would show only a name. Kitden counted them" |
| 5 | Press **Undo** | The settings file is back as it was; no pill is off |

</details>
<details>
<summary>C65. A plugin turned off from its group header counts in the estimate at once</summary>

**Why:** The group's switch would not show its effect, or would disagree with the same switch in Details.<br>
**Test:** `test_context_groups.py::test_a_plugin_turned_off_from_its_header_counts_in_the_estimate_at_once`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code | The superpowers group header says "2 skills" |
| 2 | Press **Turn off superpowers** in the group header | The verdict says "After Apply, estimate: On a 200K window, 1 of 18 skills"; the limit handle reads "1% now · 1 of 18 show only a name"; the group is marked as going off; its header says "Off · in preview"; the switch is pressed; the Changes tray says "Turn off superpowers" |
| 3 | Put focus on the brainstorming pill in the group and press Enter | Details show **Turn off superpowers** pressed |
| 4 | Press the header's **Turn off superpowers** again | **Apply** in the tray is hidden; the limit handle reads "1% now · 4 of 20 show only a name" |

</details>
<details>
<summary>C66. A group header opens and closes its group with the mouse and the keyboard</summary>

**Why:** A person could not fold a group, or a keyboard user could not reach the plugin's switch.<br>
**Test:** `test_context_groups.py::test_a_header_opens_its_group_with_the_mouse_and_the_keyboard`<br>
**Browsers:** all three, every night; in WebKit the test presses Option+Tab instead of Tab, as Safari does

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code | There are 3 groups; the superpowers group is open; the planning pill shows |
| 2 | Click the superpowers group header | The group is closed; planning is hidden |
| 3 | Put focus on the group's toggle and press Enter | The group is open; planning shows |
| 4 | Press Space | The group is closed |
| 5 | Press Tab | Focus is on the superpowers name, whose label starts "superpowers: " |
| 6 | Press Tab | Focus is on **Turn off superpowers** |

</details>
<details>
<summary>C67. Cursor's card says why its plugins' skills are not listed</summary>

**Why:** A person would think Cursor's plugin skills are missing instead of learning they are not listed.<br>
**Test:** `test_one_state.py::test_cursor_says_why_its_plugins_skills_are_not_listed`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: same sample changes as the cases above | — |
| 2 | Open **Context** | The **Skill list limit** handle shows |
| 3 | Click the **Cursor** card | **Cursor** is pressed; the page says "The skills inside its N plugin(s) are not listed" |

</details>
<details>
<summary>C68. A Codex plugin that is on stays on Context with its switch</summary>

**Why:** A Codex plugin whose skills the last chat did not list would vanish from Context, and a person could not turn it off there.<br>
**Test:** `test_one_state.py::TestPluginOn::test_a_codex_plugin_that_is_on_stays_on_context`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the sample as it is (Codex's browser plugin on; the last Codex chat listed none of its skills) | — |
| 2 | Open **Context** and click the **Codex** card | **Codex** is pressed; the browser plugin group shows; it says "after your next Codex chat"; **Turn off browser** shows |

</details>
<details>
<summary>C69. On Context a Claude account plugin's skill names the plugin and offers its switch</summary>

**Why:** A person on Context would not know where an account plugin's skill comes from or how to turn it off.<br>
**Test:** `test_account_plugins.py::test_on_context_its_skill_names_the_plugin_and_offers_its_switch`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: copy a made-up Claude app folder (with the garden plugin) into the sample, and a newest chat where the Claude app listed garden:rivals | — |
| 2 | Open **Context** and look at the garden group | It says "From your Claude account"; **Turn off garden** shows; **garden: Details in the Library** shows |
| 3 | Open the group if it is closed and click the garden:rivals pill | Details say "Plugin garden from your Claude account" and "The switch is garden's: it turns the whole plugin off"; no "has no switch here" |
| 4 | Click **Turn off garden** in Details, then **Apply** | **Undo** shows; settings set garden@inline to false |
| 5 | Click **Undo** | The change is recorded as undone; settings have no garden@inline entry |

</details>

</details>

<details>
<summary><b>The last chat</b> · 4</summary>

<details>
<summary>C70. Context shows the last chat and which skills were cut to a name</summary>

**Why:** A person could not see which of their skills Claude Code cut, or that Codex had room for all.<br>
**Test:** `test_context.py::test_context_shows_the_last_chat_and_the_skills_that_were_cut`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Click **Context** in the menu | The heading "Do your skills fit?" shows; the "200K window, Last chat" card is picked and says "4 of 20 showed only a name"; the page says "4 of 20 skills showed only a name"; exactly 4 pills show only a name: brandkit, release-notes, shared-style, planning, each with its size (and "not used" where so); there are 3 groups |
| 2 | Press **Codex** and open its groups | **Codex** is pressed; exactly 5 pills show a full description: api-style, code-review, docker-expert, langfuse, skill-installer, each with its size; the picked card is a " window, Last chat" card and says "All 5 sent in full"; no pill shows only a name |

</details>
<details>
<summary>C71. A project with no chat of its own shows the last chat there is</summary>

**Why:** With such a project picked, Context would say there is no chat and the Overview would drop its skill list card.<br>
**Test:** `test_context.py::test_a_project_with_no_chat_of_its_own_shows_the_last_chat_there_is`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context with the website project picked | The "200K window, Last chat" card says "in atlas"; above the verdict a line says "No chat in this project yet. This chat was in atlas."; the page says "4 of 20 skills showed only a name"; it does not say "No Claude Code chat yet" |
| 2 | Open the Overview with website picked | The **Skill list in Claude Code** card shows |

</details>
<details>
<summary>C72. A chat an agent started says so on Context and the Overview</summary>

**Why:** A person would take an agent's chat for their own and misread its skill list.<br>
**Test:** `test_chat_choice.py::test_an_agents_chat_says_so_on_context_and_the_overview`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: an agent's chat in website, a day after the sample's last chat | — |
| 2 | Open Context with website picked | The window card says "Last chat · Oct 2 · started by an agent" |
| 3 | Open the Overview with website picked | The **Skill list in Claude Code** card says "That chat was started by an agent." |

</details>
<details>
<summary>C73. All projects still shows the person's own last chat</summary>

**Why:** A newer agent's chat would take the place of the person's own last chat.<br>
**Test:** `test_chat_choice.py::test_all_projects_still_shows_your_chat`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: an agent's chat in website, a day after the sample's last chat | — |
| 2 | Open Context with All projects | The window card says "Last chat · Oct 1 · in atlas" and does not say "agent" |

</details>

</details>

<details>
<summary><b>The verdict</b> · 5</summary>

<details>
<summary>C74. The verdict's count opens the groups of its skills and focuses the first</summary>

**Why:** A person reading "4 of 20 skills showed only a name" could not jump to those skills.<br>
**Test:** `test_verdict_link.py::test_the_count_opens_the_groups_of_its_skills_and_focuses_the_first`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code | The label reads "Last chat · Oct 1 · in atlas"; Kitden names 4 skills behind the count, in 2 groups |
| 2 | Close every open group | No group is open; the verdict starts "In your last chat on Oct 1, 4 of 20 skills showed only a name. " |
| 3 | Put focus on the **4 of 20 skills showed only a name** link and press Enter | The 2 groups that hold the skills are open and the other is closed; 4 pills are lit; the first lit pill has focus and is in view |

</details>
<details>
<summary>C75. With reduced motion the count link still focuses and nothing moves</summary>

**Why:** A person who turned motion off would still get animations and smooth scrolling.<br>
**Test:** `test_verdict_link.py::test_with_reduced_motion_the_link_still_focuses_and_nothing_moves`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: reduced motion on; open Context on Claude Code | The label reads "Last chat · Oct 1 · in atlas" |
| 2 | Close every open group | No group is open |
| 3 | Click **4 of 20 skills showed only a name** in the verdict | The first lit pill has focus; it has no animation; the page does not scroll smoothly |

</details>
<details>
<summary>C80. The guide's sample walk: the four cut skills, the limit's cost and scope, and Cancel</summary>

**Why:** The guide's "Try the sample" steps could drift from the page, or Cancel could write something.<br>
**Test:** `test_sample_walk.py::test_the_guides_sample_walk_shows_the_cut_skills_and_cancel_writes_nothing`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open **Context**, press **Claude Code** | The verdict says "4 of 20 skills showed only a name"; brandkit, release-notes, shared-style and planning are the only name-only pills |
| 2 | Click **release-notes**, then Escape | Its Details show the description in grey and "Grey: the part the agent did not get." |
| 3 | Click **Limit: 8,000 characters · 1%** | Details say "Suggested 1.1%: all 20 skills fit", "Cost About 650 more characters in every chat" and "for all projects"; the fix under the verdict says the same and "For all projects." |
| 4 | Press **Set to 1.1%** in Details | The preview says "Set the skill list limit of Claude Code to 1.1%" |
| 5 | Press **Cancel** in the preview | The row is gone; the verdict is the same; every file of the sample home has its first bytes |

</details>
<details>
<summary>C81. The chat's evidence comes before the estimate, wide and narrow</summary>

**Why:** In a narrow window the other window's estimate stood above the chat's own verdict.<br>
**Test:** `test_sample_walk.py::test_the_chats_evidence_comes_before_the_estimate`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: a 1280-wide window, then a 390-wide one; open Context on Claude Code | The verdict says "4 of 20 skills showed only a name"; the 1M card says "Estimate: All 20 would fit" |
| 2 | Look at where things stand | Wide: the estimate's card is beside the chat's card, the verdict under both. Narrow: the chat's card, the verdict, the fix, then the estimate's card; nothing scrolls sideways |
| 3 | Read the tab order | The verdict's count, then **Set to 1.1%**, then the estimate's card |

</details>
<details>
<summary>C76. Context shows the suggested limit under the problem and says what it does not measure</summary>

**Why:** the fix would hide behind a small label, and the picture would seem to measure everything<br>
**Test:** `test_worst_first.py::test_context_shows_the_fix_under_the_problem`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the medium sample with dup-a, dup-b, dup-c and dup-d in ~/.claude/skills and ~/.cursor/skills | — |
| 2 | Open Context | The fix says "1.1%: all 24 skills fit" and "more characters in every chat" |
| 3 | Press **Set to 1.1%** in the fix | The button shows as pressed; the picture keeps the last chat's MCP tools and says "not measured (system prompt, instruction files, hooks, the chat)" |

</details>

</details>

<details>
<summary><b>MCP tools</b> · 3</summary>

<details>
<summary>C77. The MCP tools fact opens the servers, and only Claude Code has it</summary>

**Why:** A person could not see what the last chat sent for MCP tools, or would see a number Codex never gave.<br>
**Test:** `test_context_tools.py::test_the_fact_opens_the_servers_and_only_claude_code_has_it`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open Context on Claude Code | Beside "Context window" a button reads "MCP tools: N names · N characters", not in amber; the strip's words do not say "MCP tools" |
| 2 | Click the button | Details show the kicker "MCP tools" and kitden under the head **Servers** |
| 3 | Click **Close** | Focus is back on the button |
| 4 | Press **Codex** | No MCP tools button; the strip says "Rest of the window: not measured (system prompt, MCP tools, instruction files, hooks, the chat)" |

</details>
<details>
<summary>C78. Servers that did not connect come first, with their reason in amber</summary>

**Why:** A server that failed would hide among the others, with no reason given.<br>
**Test:** `test_context_tools.py::test_servers_that_did_not_connect_come_first_in_amber`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the last Claude Code chat sent one tool in full from browser; its log says linear needs sign-in and postgres did not answer; none of the three is in the settings | — |
| 2 | Open Context on Claude Code | The MCP tools button says "1 in full" |
| 3 | Click it | Under the head **Not in your settings**: linear "Needs sign-in" and postgres "Did not answer", both in amber, then browser, not in amber; kitden is under **Servers**; no row says "not in your settings" |

</details>
<details>
<summary>C79. A chat with tool search off is amber on Context and has an Overview card</summary>

**Why:** A person would not learn that their last chat sent every MCP tool in full.<br>
**Test:** `test_context_tools.py::test_a_chat_with_tool_search_off_is_amber_and_on_the_overview`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the last Claude Code chat sent two tools in full from browser, with no ToolSearch tool | — |
| 2 | Open the Overview | A card says "2 MCP tools were sent in full" |
| 3 | Press **Open in Context** on it | Context opens with **Claude Code** pressed; the MCP tools button reads "MCP tools: 2 in full · N characters · tool search off", in amber |

</details>

</details>

<details>
<summary><b>No test yet</b> · 2</summary>

- **How this is counted**
- Claude Code and Codex really follow the limit Kitden writes: by hand H8

</details>

## Gateway

13 cases with a test · 8 with no test yet.

<details>
<summary><b>The map's stacks</b> · 1</summary>

<details>
<summary>G1. On the Gateway map a client lights only its own servers on the outside stack</summary>

**Why:** A person picking a client on the Gateway would see the wrong servers marked as that client's among those outside the gateway.<br>
**Test:** `test_map_stacks.py::test_on_the_gateway_a_client_lights_only_its_own_servers_on_the_outside_stack`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open **Gateway** on the map and wait until the **Outside the gateway** stack stands still | The stack shows; no card is dim; every card has the same edge colour |
| 2 | Click the **Claude Code** block | Claude Code is selected |
| 3 | Click the **Outside the gateway** stack, then the stack after the shown cards | First page shows 5 server cards; second page shows 4 (9 outside servers in all); some are lit for the client and some are not |
| 4 | Click **Collapse** and move the pointer off the stack | The outside stack shows and stands still; it is lit, badge "N of 9", the client's servers in front and lit, others behind and dim, accent edge on lit cards only; it keeps its place |
| 5 | Repeat steps 2 to 4 with the **Codex** block | The same checks, for Codex's servers |
| 6 | Move the pointer to empty map and press Escape | Codex is no longer selected; the badge is back to what it was; the stack looks as before |

</details>

</details>

<details>
<summary><b>Switches</b> · 1</summary>

<details>
<summary>G2. A Codex server that is off shows as off and turns on</summary>

**Why:** A person could not find or turn on a server that Codex has switched off.<br>
**Test:** `test_same_actions.py::test_a_codex_server_that_is_off_shows_as_off_and_turns_on`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: Codex's code-review skill is off; atlas's local settings turn superpowers off (sqlite is off in Codex in the sample) | — |
| 2 | Open the Gateway list | The sqlite row says "Off in Codex" |
| 3 | Type "sqlite" in the header search **Search skills, plugins, servers and tools** | No "No matches"; the sqlite row shows |
| 4 | Clear the search and click the sqlite row | Details say "Off in Codex" |
| 5 | Click **Turn on in Codex for all projects…**, then **Apply** | 1 change is recorded; **Undo** shows; the change is verified; Codex's config.toml has sqlite enabled = true |

</details>

</details>

<details>
<summary><b>Pick several tools</b> · 3</summary>

<details>
<summary>G3. Cmd or Ctrl click and a drag pick gateway tools</summary>

**Why:** A person could not pick several tools of a server at once to change them together.<br>
**Test:** `test_gateway_pick.py::test_cmd_click_and_a_drag_pick_gateway_tools`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | On the Gateway list click the files row | Details show 4 tool rows |
| 2 | Cmd or Ctrl click the first and second tool names | The pick bar says "2 selected" |
| 3 | Press Escape | The pick bar is hidden; Details stay open |
| 4 | Drag from the first tool name to the third | The pick bar says "3 selected"; a moment later exactly 3 rows are picked and the bar still starts with "3 selected" |

</details>
<details>
<summary>G4. The first pick and Clear move no row</summary>

**Why:** Rows would jump when the pick bar comes or goes, and a person would click the wrong tool.<br>
**Test:** `test_gateway_pick.py::test_the_first_pick_and_clear_move_no_row`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | On the Gateway list click the files row | Details show 4 tool rows; the heading "Tools · All projects" shows |
| 2 | Point at the first tool name and note where every row is | — |
| 3 | Cmd or Ctrl click the first tool name | The pick bar says "1 selected"; no row moved (within half a pixel) |
| 4 | Click **Clear** in the pick bar | The pick bar is hidden; "Tools · All projects" shows again; no row moved |

</details>
<details>
<summary>G5. The pick bar stays in view when the panel scrolls</summary>

**Why:** In a short window the pick bar would scroll away and a person would lose the pick's actions.<br>
**Test:** `test_gateway_pick.py::test_the_bar_stays_in_view_when_the_panel_scrolls`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: a short window, 1280 by 430 | — |
| 2 | On the Gateway list click the files row | Details show 4 tool rows |
| 3 | Cmd or Ctrl click the first tool name | The pick bar says "1 selected" |
| 4 | Scroll the Details panel to the bottom | The bar's line sits at the panel's top edge (within 1.5 px); the bar is in view; the last tool row is in view |

</details>

</details>

<details>
<summary><b>Move into the gateway</b> · 2</summary>

<details>
<summary>G6. A server dragged onto the gateway moves in on Apply and back on Undo</summary>

**Why:** Dragging a server onto the gateway would not move it, or Undo would not put the files back as they were.<br>
**Test:** `test_map_drag.py::test_a_server_dragged_onto_the_gateway_is_moved_and_undo_from_the_toast_moves_it_back`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the Gateway map and click **Open Outside the gateway** | The docs block (In Claude Code) and the **Kitden gateway** block show |
| 2 | Drag the docs block onto the **Kitden gateway** block | The tray mentions "docs" |
| 3 | Click **Apply** | **Undo** shows; docs is in the gateway's settings; docs is no longer in Claude Code's ~/.claude.json |
| 4 | Click **Undo** | Both files are back exactly as before (within 10 seconds) |

</details>
<details>
<summary>G7. Move all moves every server that can move in one change</summary>

**Why:** Move all would miss servers, move ones that must stay out, or change files before Apply.<br>
**Test:** `test_move_all.py::test_move_all_moves_every_server_that_can_move`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | On the Gateway list open the **Kitden gateway** row's Details, click **More**, then **Move all 4…** | The tray says "Move analytics, github, browser-tools and n8n into the Kitden gateway"; the gateway still holds only files and tracker |
| 2 | Click **Apply** | **Undo** shows; analytics, github, browser-tools and n8n are in the gateway; Claude Code no longer has github but keeps docs; Cursor has neither n8n nor browser-tools but keeps files; Codex no longer has analytics but keeps docs |
| 3 | Look at the list | The n8n row shows as On in the gateway; docs is left outside in 2 rows (Claude Code and Codex) |

</details>

</details>

<details>
<summary><b>Copy a server to another client</b> · 2</summary>

<details>
<summary>G8. A server added to Cursor keeps its variable, never its value</summary>

**Why:** Copying a server to Cursor would write a secret token into Cursor's file.<br>
**Test:** `test_add_server.py::test_a_server_added_to_cursor_keeps_its_variable`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: add a Claude Code server notes with header "Bearer ${KITDEN_TEST_TOKEN}"; the variable holds a secret value | — |
| 2 | On the Gateway list open notes' Details (Claude Code), click **More**, **Add to Cursor…**, then **Apply** | **Undo** shows |
| 3 | Read Cursor's mcp.json | notes is there with the url https://notes.example.test/mcp and header "Bearer ${env:KITDEN_TEST_TOKEN}", nothing else; the secret value is not in the file |

</details>
<details>
<summary>G9. A server added to Codex keeps its variable, never its value</summary>

**Why:** Copying a server to Codex would write a secret token into Codex's config.<br>
**Test:** `test_add_server.py::test_a_server_added_to_codex_keeps_its_variable`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: add a Claude Code server notes with header "Bearer ${KITDEN_TEST_TOKEN}"; the variable holds a secret value | — |
| 2 | On the Gateway list open notes' Details (Claude Code), click **More**, **Add to Codex…**, then **Apply** | **Undo** shows |
| 3 | Read Codex's config.toml | notes is there with the url https://notes.example.test/mcp and bearer_token_env_var = KITDEN_TEST_TOKEN, nothing else; the secret value is not in the file |

</details>

</details>

<details>
<summary><b>Remove a server</b> · 1</summary>

<details>
<summary>G10. A removed direct entry is gone from Claude Code's file</summary>

**Why:** Removing a server would not reach Claude Code's file, would change it before Apply, or would take other servers with it.<br>
**Test:** `test_remove_server.py::test_a_removed_direct_entry_is_gone_from_claude_codes_file`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Check Claude Code's ~/.claude.json | docs is there |
| 2 | On the Gateway list open docs' Details (Claude Code), click **More**, then **Remove from Claude Code…** | **Apply** shows in the tray; the file still has docs |
| 3 | Focus **Apply** and press Enter | **Undo** shows; docs is gone from the file; the docs Claude Code row is gone from the page; github stays in the file |

</details>

</details>

<details>
<summary><b>Set up the gateway</b> · 1</summary>

<details>
<summary>G11. Set up adds Kitden's entry to Claude Code</summary>

**Why:** A person with no gateway could not set it up from the map.<br>
**Test:** `test_gateway_setup.py::test_set_up_adds_kitdens_entry_to_claude_code`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the small sample, where no client has a kitden entry | Claude Code's ~/.claude.json has no kitden server |
| 2 | Open **Gateway** and click the **No gateway yet … Set up…** slot | The tray says "Connect Claude Code to the gateway" |
| 3 | Click **Apply** | **Undo** shows; ~/.claude.json gets a kitden server with command ~/.local/bin/kitden and args ["mcp"]; the map shows the **Kitden gateway** block; the empty slot is gone |

</details>

</details>

<details>
<summary><b>Tools nobody calls</b> · 1</summary>

<details>
<summary>G12. The tools nobody calls turn off together</summary>

**Why:** A person could not see which tools no agent uses, or turning them off would change a file before Apply.<br>
**Test:** `test_gateway_calls.py::test_the_tools_nobody_calls_turn_off_together`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | On the Gateway list click the tracker row | Details say Calls "1 of 2 tools · since 2 Oct"; 3 tool rows; create_issue says "May write · not used"; list_issues (called) and export_report (off) do not say "not used"; **Turn off 1 not used** shows |
| 2 | Cmd or Ctrl click the list_issues name, then press Escape | While it is picked, the pick bar says "1 selected" and the button is hidden; after Escape the button shows again |
| 3 | Click **Turn off 1 not used** | The tray says "Turn off 1 tool of tracker in all projects", with **Apply** and **Cancel** (one row); the gateway's settings file is unchanged |
| 4 | Click **Apply** | **Undo** shows; the settings turn create_issue off for all projects; its switch is off, its line says "May write"; the button is gone |

</details>

</details>

<details>
<summary><b>A rule in a project</b> · 1</summary>

<details>
<summary>G13. A project's tool rule says it covers calls through Kitden, and Cancel changes nothing</summary>

**Why:** A person would read a project's rule as full protection while a client's direct entry for the same server stays as it is.<br>
**Test:** `test_gateway_routes.py::test_project_tool_scope_and_cancel`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the Gateway map for the project atlas | The project picker says "atlas" |
| 2 | Click the files server, then press Enter on its write_file tool | Details say "can't call this tool through Kitden in atlas" |
| 3 | Press Escape | Focus is back on the write_file tool |
| 4 | Press Enter on the read_file tool and click **Turn off in atlas…** | The tray names read_file and atlas and says "Claude Code and Codex: Off through Kitden."; the gateway's settings file is unchanged |
| 5 | Click **Cancel** in the tray | The tray no longer names read_file; the gateway's settings file is unchanged |

</details>

</details>

<details>
<summary><b>No test yet</b> · 8</summary>

- A new session in Cursor, Claude Code and Codex has no tool turned off; strict mode; an open session is refused: by hand H1, H2, H3, H4 (Kitden's side: [checks 2 to 7](development.md#checks-against-the-real-clients))
- **Put back in Claude Code…** while Claude Code is open: by hand H7
- A token goes to the Keychain or keyring; **Move secrets to the Keychain…**: [checks 17 to 21](development.md#checks-against-the-real-clients)
- Pick several servers with a band or Shift-click and drag them in
- A tool's call count in its Details
- **Sign in** for a server, with your own app too: by hand H9
- **Needs key** and **Add access…**
- A different server of the same name is refused

</details>

## Catalog and sources

5 cases with a test.

<details>
<summary><b>Add from a catalog</b> · 3</summary>

<details>
<summary>S1. A plugin added from this computer is on after Apply and gone after Undo</summary>

**Why:** A person could not add a marketplace plugin to Claude Code, or Undo would leave it on.<br>
**Test:** `test_plugins.py::test_a_plugin_added_from_this_computer_is_on_after_apply_and_gone_after_undo`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Check Claude Code's settings | db-tools@demo-market is not in enabledPlugins |
| 2 | Open **Library**, click **Add plugins, skills or servers from the catalogs**, **On this computer**, then the db-tools plugin | db-tools shows "In preview" |
| 3 | Click **Apply** | **Undo** shows; db-tools@demo-market is on in settings |
| 4 | Click **Undo** | The change is recorded as undone; db-tools@demo-market is not in settings |

</details>
<details>
<summary>S2. Read more shows a long description once and folds it again</summary>

**Why:** A long description would show twice or could not be read in full.<br>
**Test:** `test_catalog_skill.py::test_read_more_shows_a_long_description_once`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open **Library**, click **Add plugins, skills or servers from the catalogs**, search **Search catalogs** for "mcp" | — |
| 2 | Click the result **mcp-builder anthropics/skills 137.3K installs** | In **Item details** the description ends with "…" |
| 3 | Click **Read more** | The description shows once and ends with "(MCP SDK)." |
| 4 | Click **Read more** again | The description ends with "…" again |

</details>
<details>
<summary>S3. A skill from the catalog is added to Claude Code and removed</summary>

**Why:** A person could not add a catalog skill to Claude Code, or remove it again.<br>
**Test:** `test_catalog_skill.py::test_a_skill_from_the_catalog_is_added_to_claude_code_and_removed`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Check Claude Code's skills folder | mcp-builder's SKILL.md does not exist |
| 2 | Open **Library**, **Add plugins, skills or servers from the catalogs**, search "mcp", open **mcp-builder anthropics/skills 137.3K installs** | — |
| 3 | Under **Add to** click **Claude Code** | The **Claude Code** box is checked |
| 4 | Click **Preview** | The tray says "Add mcp-builder to Claude Code"; the file does not exist yet |
| 5 | Click **Apply** | **Undo** shows; mcp-builder's SKILL.md appears and starts with "name: mcp-builder" front matter |
| 6 | Close the panel, on the Library's map press the mcp-builder card, click **Remove from Claude Code…** | The tray says "Remove mcp-builder from Claude Code" |
| 7 | Click **Apply** | mcp-builder's folder is gone; its card is gone from the map |

</details>

</details>

<details>
<summary><b>Search a catalog</b> · 1</summary>

<details>
<summary>S4. Search shows more results on request and opens a found item's details</summary>

**Why:** A person could not page through many search results or open the one they want.<br>
**Test:** `test_catalog_search.py::test_search_shows_more_and_opens_an_items_details`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open **Gateway** and click **+ Add servers** | The heading "Add an MCP server" shows |
| 2 | Search **Search catalogs** for "weather" | The status says "Showing 60 of 65 results"; 60 weather- results show |
| 3 | Click **Show 5 more** | 65 results show; **Show 5 more** is gone |
| 4 | Click **weather-65 example** | **Item details** show the heading "weather-65", "Weather forecasts, sample server 65." and a **Preview** button |

</details>

</details>

<details>
<summary><b>Add a source</b> · 1</summary>

<details>
<summary>S5. An added GitHub source is listed, searched at once and kept</summary>

**Why:** A person's own GitHub source would not be searched or would be lost after a restart.<br>
**Test:** `test_add_source.py::test_an_added_github_source_is_listed_and_kept`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open **Library**, click **Add plugins, skills or servers from the catalogs**, then **Sources** | — |
| 2 | Type "anthropics/skills" in **GitHub source** and click **Add source** | The source **anthropics/skills** is pressed; the status says "1 results"; **mcp-builder anthropics/skills** shows |
| 3 | Read Kitden's sources file | It lists anthropics/claude-plugins-official and anthropics/skills |

</details>

</details>

## Apply and Undo

13 cases with a test · 4 with no test yet.

<details>
<summary><b>Apply after a restart</b> · 2</summary>

<details>
<summary>A1. Apply on a preview lost in a restart changes nothing, and Preview again makes one that applies</summary>

**Why:** after a Kitden restart a person could press Apply on a lost preview and get a half-done or silent change<br>
**Test:** `test_gone_preview.py::test_apply_on_a_gone_preview_changes_nothing_and_offers_preview_again`<br>
**Browsers:** all three, every night; in Chrome and WebKit the browser's own console line for the refused request is ignored

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the medium sample with dup-skill in ~/.claude/skills and ~/.cursor/skills, served so Kitden can restart on the same port, link and session | — |
| 2 | Open the page on the Overview; on the dup-skill card press **Keep one…**; in Details, under **Copies in Cursor**, press **Keep this one…** on the ~/.claude/skills copy | **Apply** shows in the tray |
| 3 | Setup: Kitden restarts (a new page on the same port, link and session) | — |
| 4 | Press **Apply** | The tray says "Nothing was changed" and "Kitden restarted, so this preview is gone."; no **Open Changes** button; the server refused one request, the Apply, with 404; no change is recorded; both dup-skill folders are still there |
| 5 | Press **Preview again**, then **Apply** | **Undo** shows; the change is recorded as verified; ~/.cursor/skills/dup-skill is gone |
| 6 | Close the tab | Only that first Apply was refused in all; the page had no errors |

</details>
<details>
<summary>A2. Apply after Kitden restarts with a new link says the link expired and writes nothing</summary>

**Why:** after re-running kitden open, an old tab would show a vague error instead of telling the person to use the new link<br>
**Test:** `test_gone_preview.py::test_apply_after_a_restart_with_a_new_link_says_the_link_expired`<br>
**Browsers:** all three, every night; in Chrome and WebKit the browser's own console line for the refused request is ignored

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the medium sample with dup-skill in ~/.claude/skills and ~/.cursor/skills, served so Kitden can restart on the same port | — |
| 2 | Open the page on the Overview; on the dup-skill card press **Keep one…** | Details list the ~/.claude/skills copy under **Copies in Cursor** |
| 3 | Press **Keep this one…** on that copy; wait until the preview's rescan draws the Details again | **Apply** shows in the tray |
| 4 | Setup: Kitden restarts with a new session, as a normal re-run of kitden open does | — |
| 5 | Press **Apply** | The tray says "Nothing was changed" and "This tab's link expired. Open the link Kitden printed in the terminal."; it does not say "Could not confirm the result"; no **Open Changes** button; both dup-skill folders are still there; the first refused request is the Apply; every refused request got 401 |
| 6 | Close the tab | The page had no errors |

</details>

</details>

<details>
<summary><b>Settings changed under a preview</b> · 1</summary>

<details>
<summary>A3. Settings changed under a preview stop Apply, Preview again shows the new state, and Cancel writes nothing</summary>

**Why:** Apply could write over a change Claude Code made after the preview<br>
**Test:** `test_preview_drift.py::test_settings_changed_under_a_preview_ask_for_a_new_one_and_cancel_writes_nothing`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the Library, the demo-market marketplace, the superpowers row; in Details press **More**, then **Remove from …** | **Apply** shows in the tray |
| 2 | Setup: Claude Code turns superpowers off in settings.json (writes a new file and renames it); if the page has not warned in 5 seconds, press **Rescan** | The tray says "Settings changed since this preview."; **Apply** is hidden |
| 3 | Press **Preview again** | **Apply** shows; the warning is gone |
| 4 | Press **Show changes**; open **Show file change** | The review shows "superpowers@demo-market": false and not "superpowers@demo-market": true |
| 5 | Press **Cancel** | The tray has no buttons; one status message says "taken out of the preview"; the review is closed; settings.json and installed_plugins.json are as they were after step 2 |

</details>

</details>

<details>
<summary><b>The restart strip</b> · 1</summary>

<details>
<summary>A4. Done hides the restart strip, and a strip got before stays hidden</summary>

**Why:** the person could not dismiss the restart note, or old notes would come back<br>
**Test:** `test_restart_strip.py::test_done_hides_the_strip_and_a_strip_got_before_stays_hidden`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the server's restart notes are a Claude Code change ("Run /reload-plugins…") and a Codex change ("Restart Codex."), each with a session running from before; the browser remembers the Codex note as already got | — |
| 2 | Reload the page | One strip shows; it says "Run /reload-plugins in open Claude Code sessions."; its button reads **Done** |
| 3 | Press **Done** | The strip is gone; the browser remembers both notes as got (Codex's, then Claude Code's) |

</details>

</details>

<details>
<summary><b>Preview, Apply, Undo</b> · 3</summary>

<details>
<summary>A5. A preview shows the change and writes nothing</summary>

**Why:** a preview could change the person's settings before they press Apply<br>
**Test:** `test_flows.py::test_a_preview_shows_the_change_and_writes_nothing`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the Library, the demo-market marketplace, the superpowers row; in Details press **Turn off for all projects…** | **Apply** shows in the tray; settings.json is unchanged |

</details>
<details>
<summary>A6. Apply writes the settings file and records a verified change</summary>

**Why:** Apply would not change anything, or the page would not say it did<br>
**Test:** `test_flows.py::test_apply_writes_the_file_and_says_so`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the Library, the demo-market marketplace, the superpowers row; in Details press **Turn off for all projects…** | — |
| 2 | Press **Apply** in the tray | **Undo** shows; settings.json has superpowers@demo-market turned off; one change is recorded, verified |

</details>
<details>
<summary>A7. Undo puts the settings file back as it was</summary>

**Why:** the person could not take back a change<br>
**Test:** `test_flows.py::test_undo_puts_the_file_back`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the Library, the demo-market marketplace, the superpowers row; in Details press **Turn off for all projects…**; press **Apply** | — |
| 2 | Press **Undo** | The change is recorded as undone; settings.json is byte for byte as before |

</details>

</details>

<details>
<summary><b>Apply all</b> · 1</summary>

<details>
<summary>A8. Apply all writes both changes waiting in the tray</summary>

**Why:** with two changes in the tray only one would be written<br>
**Test:** `test_apply_all.py::test_apply_all_writes_both_changes_in_the_tray`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the Library, the demo-market marketplace, the superpowers row; in Details press **Turn off for all projects…** | **Apply** shows in the tray |
| 2 | Open the Gateway as a list; open the docs row outside the gateway in Claude Code; in Details press **More**, then **Remove from Claude Code…** | **Apply all** shows; settings.json still has superpowers on; ~/.claude.json still has docs |
| 3 | Press **Apply all** | The tray says "Applied 2 changes"; **Apply all** is hidden; docs is gone from ~/.claude.json and superpowers is off in settings.json |

</details>

</details>

<details>
<summary><b>Redo</b> · 1</summary>

<details>
<summary>A9. Redo… on Changes makes the undone change again through a new preview</summary>

**Why:** the person could not bring back a change they undid, or Redo would write without a preview<br>
**Test:** `test_redo.py::test_redo_from_changes_makes_the_undone_change_again`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Open the Library, the demo-market marketplace, the superpowers row; in Details press **Turn off for all projects…**; press **Apply**, then **Undo** | The change is recorded as undone; settings.json has superpowers on |
| 2 | Open **Changes**; click "Turned off superpowers" | Details say **Undone** |
| 3 | Focus **Redo…** and press Enter | **Apply** shows in the tray; settings.json still has superpowers on |
| 4 | Press **Apply** | Changes are recorded as verified and undone; settings.json has superpowers off |

</details>

</details>

<details>
<summary><b>Check a new chat</b> · 4</summary>

<details>
<summary>A10. A later chat shows each skill beside the change's unchanged state</summary>

**Why:** the person could not see how a changed skill appeared in a new chat, or the check could change what the change says<br>
**Test:** `test_chat_check.py::test_a_later_chat_shows_each_skill_beside_an_unchanged_state`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: chk-a and chk-b in ~/.claude/skills, the project site; both set to Name only in site by preview and Apply; a later chat (Opus 5.5) lists chk-a by name only and chk-b in full | — |
| 2 | Open **Changes** | Details of the change show **Check a new chat** and "Applied and checked" |
| 3 | Click **Check a new chat**; pick the Opus 5.5 row | The list **Chats** opened with no row picked; the answer says "Claude Code · … · Opus 5.5" and has focus; chk-a "Name only", chk-b "Full description"; the facts and the timeline are as before; one GET request; nothing in the address or storage |

</details>
<details>
<summary>A11. An older chat with a newer message says to start a new chat</summary>

**Why:** an old chat a person typed in after the change would pass for a new list<br>
**Test:** `test_chat_check.py::test_an_older_chat_with_newer_activity_says_to_start_a_new_chat`<br>
**Browsers:** all three, every night; the browser's own console line for the refused request is ignored

| # | Step | Expect |
|---|---|---|
| 1 | Setup: as A10, and an older chat (Sonnet 4.6) whose list was sent an hour before the change, with a message typed after it | — |
| 2 | Open **Changes**; click **Check a new chat**; pick the Sonnet 4.6 row | "No skill list since the change" and, right under it, "Start a new chat in this project, then check again."; the change still says "Applied and checked", with no amber |

</details>
<details>
<summary>A12. Undo during a check drops its answer</summary>

**Why:** an answer for a change that was undone meanwhile would show next to the undone change<br>
**Test:** `test_chat_check.py::test_undo_during_a_check_drops_the_answer`<br>
**Browsers:** all three, every night; the browser's own console line for the refused request is ignored

| # | Step | Expect |
|---|---|---|
| 1 | Setup: as A10; hold the check's answer | — |
| 2 | Open **Changes**; **Check a new chat**; pick the Opus 5.5 row; press **Undo** in Details | Details say "Undone" |
| 3 | Let the answer go | No answer, no **Check a new chat**, no "Change not in place" |

</details>
<details>
<summary>A13. The answer fits a narrow window and both themes</summary>

**Why:** the rows could scroll sideways or be cut in the drawer<br>
**Test:** `test_chat_check.py::test_the_answer_fits_every_width_and_theme`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: as A10, a window 1280 wide in dark, then 400 wide in light and in dark | — |
| 2 | Open **Changes** (narrow: click the selected row); **Check a new chat**; pick the Opus 5.5 row | Two rows, no cell repeats the chat's date; neither the page nor Details scroll sideways |

</details>

</details>

<details>
<summary><b>No test yet</b> · 4</summary>

- **Apply all** fails: the tray names the change and every file is put back
- Undo stops when it would overwrite newer edits
- An app writes a removed server back: the review warns
- Reload or close with a waiting preview: the browser asks first

</details>

## Update and agents

2 cases with a test · 1 with no test yet.

<details>
<summary><b>Update Kitden</b> · 1</summary>

<details>
<summary>U1. Updating to a new version reloads the page on it and says so</summary>

**Why:** the person could not update Kitden from the page, or would not know it worked<br>
**Test:** `test_update.py::test_update_to_a_new_version_reloads_the_page_on_it`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: the medium sample served as kitden open serves a real home; the update check hears of 99.0.0; the installer is a stand-in | — |
| 2 | Open the page | The update button **Update Kitden to 99.0.0** shows; "Kitden" with the current version is shown |
| 3 | Press the update button | A dialog "Update to Kitden 99.0.0?" opens |
| 4 | Press **Update** | The button turns into the busy **Updating Kitden**; the page reloads |
| 5 | Look at the reloaded page | The page says "Updated to 99.0.0"; "Kitden 99.0.0" is shown; the update button is gone; the server's version is 99.0.0; the updated.json marker records 99.0.0 and the launcher ~/.local/bin/kitden |

</details>

</details>

<details>
<summary><b>Let agents read this setup</b> · 1</summary>

<details>
<summary>U2. Add and Remove name the gateway entry and say what comes or goes with it</summary>

**Why:** the person would not know that adding Kitden's entry connects a client to the gateway<br>
**Test:** `test_agents_page.py::test_add_and_remove_say_all_they_do_in_one_name`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Click **Let agents read this setup** in the menu; press the first **Add…** | The tray says "Connect Cursor to the gateway", "Cursor gets the Kitden gateway's" and "Kitden's own read of your setup" |
| 2 | Press **Apply** | **Undo** shows; the page says "Connected Cursor to the gateway"; a **Remove…** button shows on the page |
| 3 | Press **Remove…** | The tray says "from the gateway" and "loses the Kitden gateway's" |

</details>

</details>

<details>
<summary><b>No test yet</b> · 1</summary>

- The real hand-over to a new Kitden process after an update: unit tests only

</details>

## Not about the page

4 cases with a test.

<details>
<summary><b>Network guard</b> · 1</summary>

<details>
<summary>N1. The sample runs with the network guard on</summary>

**Why:** Catalog tests could reach the real internet and pass or fail by chance.<br>
**Test:** `test_catalog_search.py::test_the_sample_has_the_network_guard_on`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: start the sample with stand-ins for everything outside this computer | — |
| 2 | Look up pypi.org | It resolves to the test's dead address that nothing reaches |

</details>

</details>

<details>
<summary><b>README recorder</b> · 3</summary>

<details>
<summary>N2. Filming keeps the page's clock at the real time and moves it one frame at a time</summary>

**Why:** README films would jump to a far-off date and every timer on the page would fire at once<br>
**Test:** `test_recorder.py::test_filming_keeps_the_pages_own_time`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: a blank tab with a controlled clock; a 5-second timer is set on it | — |
| 2 | Start filming | The page's clock is within 5 seconds of the real time; the timer has not fired |
| 3 | Step 30 frames | The page's clock moved exactly 1000 ms |

</details>
<details>
<summary>N3. A clock that pauses at the wrong time stops the recording</summary>

**Why:** a film would be recorded with a wrong clock and nobody would notice<br>
**Test:** `test_recorder.py::test_a_clock_that_stops_elsewhere_stops_the_recording`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: a blank tab whose clock pauses 60 seconds later than asked | — |
| 2 | Start filming | Filming stops with the error "clock paused 60000 ms" |

</details>
<details>
<summary>N4. A clock pause asked too late is asked again</summary>

**Why:** on a busy computer filming would fail for no real reason<br>
**Test:** `test_recorder.py::test_a_pause_that_comes_too_late_is_asked_again`<br>
**Browsers:** all three, every night

| # | Step | Expect |
|---|---|---|
| 1 | Setup: a blank tab where the first pause request arrives 200 ms late | — |
| 2 | Start filming | The pause is asked exactly twice |

</details>

</details>

## By hand

No runner can do these: they need a signed-in client. Do each on a test project: a throwaway
folder, never your own project. Open it once in the client first, so that it shows in the page's
project list. For Cursor, use the Cursor IDE: it names the project to the gateway, and Cursor's
command line does not (checked 2026-10-21). H1 and H5 stay by hand for good: Cursor needs its
window and an account, which no runner has (checked 2026-11-14). The others wait for a planned
nightly run with a signed-in client. Which cases a release needs:
[Check before a release](development.md#check-before-a-release).

### H1. A tool turned off, in Cursor

**Why:** a tool turned off for a project must be gone in Cursor's next chat there.<br>
**Needs:** the Cursor IDE, signed in; the test project; a server with a few tools.

| # | Step | Expect |
|---|---|---|
| 1 | On the Gateway, move the server into the gateway. **Apply** | The server is in the gateway |
| 2 | In the server's Details, turn one tool off for the test project. **Apply** | The tool shows off for that project |
| 3 | In the Cursor IDE, open the test project, start a new chat and ask which tools it has from that server | The turned-off tool is not there; the others are |
| 4 | Undo the switch and the move from **Changes** | The server is direct again |

### H2. A tool turned off, in a new session

**Why:** the same as H1, in Claude Code and Codex.<br>
**Needs:** Claude Code and Codex, signed in; the test project; a server with a few tools.

| # | Step | Expect |
|---|---|---|
| 1 | Move the server into the gateway. **Apply** | The server is in the gateway |
| 2 | Turn one tool off for the test project. **Apply** | The tool shows off for that project |
| 3 | In the test project, start a new session in Claude Code and ask which tools it has from that server | The turned-off tool is gone; the others are there |
| 4 | Do step 3 in Codex | The same |

### H3. Strict mode

**Why:** in strict mode a session must get only the tools that are on.<br>
**Needs:** as H2, with the server in the gateway from H2. Do H2, H3 and H4 in a row.

| # | Step | Expect |
|---|---|---|
| 1 | In the server's Details, **More → Turn strict mode on…**. **Apply** | Strict mode is on |
| 2 | Turn one tool off. **Apply** | The tool shows off |
| 3 | Start a new session in Claude Code, then in Codex, in the test project | Each session offers only the tools that are on |

### H4. An open session

**Why:** a session that is already open must not keep using a tool turned off.<br>
**Needs:** as H3.

| # | Step | Expect |
|---|---|---|
| 1 | Open a session in Claude Code in the test project and call a tool of the server | The call works |
| 2 | On the page, turn that tool off. **Apply** | — |
| 3 | In the same session, call the tool again | Refused with "\<name\> is turned off in Kitden." |
| 4 | Turn the tool on again. **Apply**, and call it again in the same session | The call works |
| 5 | Do steps 1 to 4 in Codex | The same |
| 6 | Undo the switches and the move | The server is direct again |

### H5. A server and missing items, in Cursor

**Why:** a server copied into Cursor must work there, and added plugins and skills must show.<br>
**Needs:** the Cursor IDE, signed in; Claude Code with a server whose header reads a `${VAR}`;
that variable set where Cursor starts; the test project.

| # | Step | Expect |
|---|---|---|
| 1 | In that server's Details, click **More**, **Add to Cursor…**. **Apply** | — |
| 2 | In the Cursor IDE, start a new chat in the test project and call the server | The call reaches the server |
| 3 | In the Library press **Claude Code**, then **Cursor**; in Details choose what Cursor lacks and press **Preview**. **Apply** | — |
| 4 | Start a new chat in Cursor | The added plugins and skills are there |
| 5 | Undo both from **Changes** | They are gone |

### H6. A server with a variable, in Codex

**Why:** a server copied into Codex with a `${VAR}` header must work there.<br>
**Needs:** Codex, signed in; Claude Code with a server whose header reads a `${VAR}`; that
variable set where Codex starts.

| # | Step | Expect |
|---|---|---|
| 1 | In the server's Details, click **More**, **Add to Codex…**. **Apply** | — |
| 2 | Start a new Codex session and call the server | The call reaches the server |
| 3 | **Undo** | The server is gone from Codex |

### H7. Put back with Claude Code open

**Why:** Claude Code rewrites `~/.claude.json` while it runs; a server put back must survive that.<br>
**Needs:** Claude Code, signed in and open; a server in the gateway that has a token.

| # | Step | Expect |
|---|---|---|
| 1 | In the server's Details, **Put back in Claude Code…**. **Apply** | — |
| 2 | Use Claude Code for a minute, then look in `~/.claude.json` | The entry is still there |
| 3 | Start a new session and call the server | The call works |
| 4 | **Undo** | The entry is gone; the rest of `~/.claude.json` is kept |

### H8. The skill list limit on a real chat

**Why:** Context's estimate of a new limit must match what the client really does.<br>
**Needs:** Claude Code and Codex, signed in; a setup whose last chat on Context shows some skills
with only a name, or cut short. This case has never been done.

| # | Step | Expect |
|---|---|---|
| 1 | On Context, pick Claude Code and set the limit on the limit line (or **Set to …**). **Apply**. Note the estimate | Kitden writes `skillListingBudgetFraction` |
| 2 | Start a new Claude Code chat and send one message | — |
| 3 | Open Context again and read that chat | How many skills show only a name, or are cut, matches the estimate from step 1 |
| 4 | Undo the limit from **Changes** | The key is gone |
| 5 | Do steps 1 to 4 for Codex; restart Codex after **Apply** | The same; Kitden writes `[skills] max_context_tokens` |

### H9. Sign in with your own app

**Why:** Slack's server signs in only with an app registered with it; the sign-in and its refresh
must work through the gateway.<br>
**Needs:** a Slack app of your own that uses PKCE, with the redirect URL
`http://localhost:47800/sign-in/done` and the scopes Slack's server asks for; Claude Code with a
`slack` entry for `https://mcp.slack.com/mcp` and no client ID; Codex, signed in and connected to
the Kitden gateway; the page on port 47800.

| # | Step | Expect |
|---|---|---|
| 1 | On the Gateway, **Move in…** slack | Its row says "Needs token" |
| 2 | Open its panel and **Sign in with your app**. Give the app's Client ID and secret, **Sign in**, and sign in to Slack in the browser | "Signed in" |
| 3 | **Apply** | slack is in the gateway |
| 4 | Start a new Codex session and call a slack tool | The call works |
| 5 | In slack's Details, **Add access…**, **Sign in** with the same app. **Apply** | "Signed in"; a new call works |
| 6 | Once the access token has ended (`expires_at` in the Keychain item `slack/sign-in`), start a new Codex session and call a slack tool | The call works; the item holds new tokens |
| 7 | Undo both from **Changes** | slack is direct again |
