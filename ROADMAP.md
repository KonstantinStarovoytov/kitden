# Kitden roadmap

Last updated: 2026-12-31

What Kitden does today and what comes next. Ideas and bugs:
[open an issue](https://github.com/KonstantinStarovoytov/kitden/issues).

## Done

### Not yet released

- **The search folds into a loupe in a narrow window:** under 560 px the top bar is one row, and
  the search opens in it from its loupe. A word that turns into a related one, as **Apply** into
  **Applied**, changes only the letters that differ (#440).

### 2.3.0

- **A Kit takes a skill that needs a review:** when another client has other files under that name,
  the Kit takes the copy its own client loads (#430).
- **Add to no longer lists the Claude app's Code tab:** a skill added there was always refused. Add
  it to Claude Code; a refusal now names a client in words.
- **Words typed apart find a skill named with hyphens:** in skills.sh, `design review` now finds
  `design-review`, and names that have all the words come first.
- **The first scan's note no longer covers the Library's + button:** it sits in the top bar.
- **A narrow window cuts no words:** an Overview card, a Changes row and Context's bar keep their
  words at phone width, and a map that goes on past its box fades at that edge (#435).
- Accept full GitHub browser links with www, query, fragment, or .git (#423)
- **A search in a GitHub source forgives a small typing mistake:** `auditr` now finds
  `agentic-actions-auditor`, after the exact results (#431)
- **A skill added to a project is there in its worktrees too**, in Claude Code (#436).
- **A skill that was in a project before can go to its worktrees too:** **Add to worktrees…** on its
  card, and **Remove duplicate…** once git has brought it to every worktree (#437).

### 2.2.0

- **Update or delete a Kit you shared:** **Update** changes the same gist, so its link stays.
  **Delete…** removes the gist (#418).
- **Send your newer copy of a shared skill:** the items kept as shared stand in one group,
  **Shared copy**, and **Use local** takes the copy on this computer for the next **Update**
  (#419).
- **Your Kits:** **Show** on the Kits page lists the Kits you shared, on any computer where `gh` is
  signed in to the same account. A card opens one to update or delete it (#420).

### 2.1.1

- **The Library is one map:** the List is gone. Old links open the map, with the same item open.
  Compare two clients on the map, and build a Kit on the Kits page (#412).
- **A link to one Library item:** the Library map keeps the open item in the address, so a reload, Back
  and a copied link open it again while no comparison and no filter is on, and links from the other pages
  open it on the map (#405).
- **The Library map says what needs a look:** an amber dot marks a skill that loads twice or needs a
  review and a client whose file could not be read, and a search counts every match (#406).
- **The README starts with "Skills not triggering?":** it says in one sentence what Kitden
  does, shows `kitden demo` first, and gives the comparison of two clients and Kits a part and
  a picture each. It no longer says that every change can be undone or that everything stays
  on your computer: backups stay 30 days, and Kitden goes online for what you open (#408).
- **Kits says what the file will hold:** the bottom line counts the picks that go in ("5 of 6
  included · 2 as files"), an amber mark stands on each one left out, "No public reference" is now
  "Source unknown", and **Choose a public copy…** is on the row (#414).
- **One client's context card:** `kitden show context --client codex` prints only that client's card
  (#409).
- **Adds go into the project you picked:** on the Library map, **+ Add**, **Details**, a drop and
  a comparison of two clients add into that project, and say why when it cannot take an item.
  Kitden refuses an add that would not stay in that project. A plugin's **Details** can add its
  skills to a client that cannot install it, and a narrow window can add what a comparison finds
  missing (#410).
- **A project's Claude Code plugins show as Cursor's in that project:** Cursor loads them there too,
  so the map, Details and the preview say so. A plugin that no settings file turns on is off in
  Cursor, and so is one that the project turns off (#411).
- **Copies that ask for nothing leave Needs attention:** on the Overview, four or more copies with
  nothing to press fold into a row under **Can improve**, and the count leaves them out (#413).
- **A public copy search waits for your press:** when the catalog opens late, its search box no
  longer takes the focus from a control you moved to, and an Enter still held from the press that
  opened it starts no search. A Kit item's name is not sent to a catalog by a key meant for
  something else (#415).

### 2.1.0

- **Kits has its own page:** build a Kit from a project's skills and plugins, starting from a kind
  of work, and see what goes in the file as you pick. It replaces **Share setup…** in the Library
  (#399).
- **Open a Kit on the Kits page:** a Kit file or link that someone sent opens beside your client, row
  by row, and is compared again after each scan. Pick the missing skills, check them and add them
  through the preview. It replaces **Open a Kit…** and **Open a Kit link…** in the Library
  (#402).
- **A failed scan says so:** every open page still shows the setup from before, and a Kit's file
  waits for a scan that works (#399).
- **No lost presses:** a press on a button now works when the page gets new data while the mouse
  button is down, and the Library and the Gateway take presses sooner after they open.
- **Hover words and Details on a busy computer:** the words of a top bar button no longer go away
  when the page under it scrolls, and Details that load late no longer cause a page error.
- **Add missing plugins and skills from a comparison.** Pick the empty cells for two
  clients on the Library map and preview the copies together. Details shows both clients
  right away and skips checks for servers to show the differences sooner (#393).

- **Gateway sign-ins keep refreshing with mcp 2.4:** a sign-in saved before 1.2.0 refreshes as
  before instead of asking to sign in again. In Safari, a part reached with Tab in Review Kit
  is no longer hidden under Download, and the map and the pointer dots no longer cause a page error when the window changes size.
- **Filter the Library map by kind of work:** a menu in the search box lists the kinds your
  skills have, with how many skills each, and also works when you compare two clients (#388, #391).
- **Compare two clients on the Library map:** press one client and then another, and the map keeps only what those two do not have the same (#387).
- **Direct connections read true on the Gateway:** a line to a server outside the gateway
  goes around the house, its panel says when the entry is off or its state is not known, and
  tool details and the preview say that a rule covers calls through Kitden only (#385).

### 2.0.0

- **The plugin installs nothing:** when Kitden is missing or too old, the `install` skill gives
  the install steps and the user installs Kitden, as Anthropic's plugin directory asks (#371).
- **Share a Kit, compare a Kit (first part):** a small `kitden-kit.json` lists public skills,
  plugins and MCP servers. The page makes one from skills and plugins chosen in one project and
  client (servers cannot be shared from the page yet), and compares such a file with a project
  and client here. Comparing reads only this computer and changes nothing; nothing about the
  file is kept. In the Library,
  **+ Add → On this computer → Open a Kit…** shows each item of a Kit file with its status and
  why, for a project and client you pick. **Share setup…** in the Library's head makes the
  file: tick items of one project and client, see what is shared and what is left out and why,
  choose a public copy for an item from the catalogs, read the fields, then download it in the
  browser. The file is not sent anywhere. A sample is in `docs/kitden-kit.json` (#355, #354).
  A skills folder Kitden cannot read in full is listed among the problems, and a Kit skill
  there reads **Cannot verify**, not **Missing**. A Kit's **Missing** skills can be ticked;
  **Check selected sources** reads them from GitHub at exactly their commit and folder, after a
  notice, and checks them (their name, the files GitHub lists at that commit, no files from
  outside, no `.git` entry, no second skill or plugin inside, a free place inside the project)
  for one project and client. Each shows what would be added (place, readers, source, files,
  `SKILL.md`), and **Preview selected** puts them in the preview tray for that project only:
  Apply, Undo and Changes as for any change. A tray with other changes is never mixed in. An
  Apply the server refuses before writing now says "Nothing was changed" with its reason, not
  "Check Changes". A file Kitden cannot read in another project no longer stops an add, and a
  plain folder past Kitden's depth for Cursor is no problem (#357, #358).
- **The README starts with one question:** did your skill description reach the chat? Under
  it the `scan` command, the sample as a second way to try, and an excerpt of real output.
  The guide's "Try the sample" starts on Context: the four cut skills, the suggested limit,
  then Cancel (#353).
- **The Overview leads to the cut skills:** the skill list card says how many skills the last
  chat cut ("4 skills appeared by name only in the last chat.") and its **See 4 skills** opens
  Context on them, groups open and the first in focus. It changes nothing: the suggested limit
  and its cost moved to Context only. The MCP answers and `kitden scan` keep their words (#353).
- **Context puts the evidence first:** the verdict is always the chat's own result; another
  window's estimate, or one after Apply, is a line under it, marked **Estimate** on its card and
  on the bar. In a narrow window the estimate's card comes after the verdict and the fix. The
  fix says it is for all projects; a project with no chat of its own says so; Codex's "removed
  every description" opens the skills it cut. `kitden scan` now says to open Context and press
  **Set to …** there (#353).
- **Compare two chats:** on Context, **Compare with…** shows which skills appeared in another
  form in another chat of the same project; a skill Kitden cannot check is counted apart (#359).
- **Check a new chat after a change:** for an applied skill change, **Check a new chat** in
  its Details on Changes reads one later chat you pick and says how its list showed the changed
  skills, apart from "Applied and checked" (#360).
- **Find skills by task:** **Task** in Library → List narrows Installed to one task, with a count
  for each; a skill's Details correct its tasks, kept in this browser only (#363).
- **Build a Kit by task:** in Library → List, add a task's skills, all at once or one by one, to a
  Kit for one project and client; **Review Kit** shows what is shared and left out, and
  **Download** saves the file. Nothing is installed, and the picks stay in the tab (#365).
- **A Kit is quicker to build:** **Add N to Kit** stands next to **Task**; **Review Kit** lists
  what is left out first; **Share setup…** offers **Pick skills by task…**; an added skill drops
  onto the stack beside **Kit · N** (#366).
- **Share setup… keeps its panel:** the panel keeps its header after **Make Kit** and its
  content after **Back**; both could turn invisible with motion on (#367).
- **A Kit from another client:** when a task has no skills in the Kit's client, **Use Cursor**
  (or another client's name) moves the Kit to a client that has them. While a Kit is built, the
  List's note on where an Add goes is hidden (#369).
- **Make Kit and Download stay in view:** in a long list they stay at the bottom of the
  panel while it scrolls (#369).
- **Kit with files:** name a Kit, put your own skills' text files in it, and compare and add
  them through the tray (#374, #375).
- **Share link:** **Review Kit** can put the Kit file in a secret gist in your own GitHub
  account with your `gh`, and copy the link. Anyone with the link can read it. **Open a Kit
  link…** in the Library, or `kitden open <link>`, compares that Kit like a file (#376).
- **The demo makes a Kit file:** the demo's `code-review` skill is a public copy, so a Kit made
  in the demo names it; its other skills are left out with the reason (#370).
- **Kitden from pixi:** a copy from `pixi global install kitden` gets `pixi global update kitden`
  on the page, not conda's command, which such a computer seldom has (#344).
- **Browser tests in three browsers:** every night they run in Google Chrome, Firefox and
  WebKit. The extra run in Chromium is gone: Chrome is the same engine, so a page bug showed
  twice, as two issues.

### 1.3.0

- **Organization settings split into files:** Kitden also reads the files in Claude Code's
  `managed-settings.d/` folder, merged after `managed-settings.json` as Claude Code merges them.
- **Big frontmatter shows Off:** a project's skill, command or agent, or a plugin's skill, whose
  frontmatter is over 64 KB shows **Off** with the reason, as Claude Code 2.1.340 skips it (#332).
- **Kitden from conda-forge:** `conda install -c conda-forge kitden` installs it. For such a
  copy the page names conda's update command and asks conda-forge for the latest version (#326).
- **A renamed folder keeps its chats:** in a folder that still has a link under its old name,
  `kitden scan` and the MCP tools read the folder's own chats, not the last chat from before
  the rename (#324).
- **Details opened as an Undo ends show its result:** Details opened just before an Undo, an
  Apply all or a rescan finished could keep the old state ("Off") until the next rescan. They
  are now drawn again with what the change brought back.

### 1.2.0

- **The gateway names its servers first:** Kitden's MCP instructions start with the names of the
  servers the gateway holds, so Codex, which shows a model only their first line, tells it whose
  tools Kitden has (#292).
- **Tools nobody calls:** a gateway server's Details say how many of its tools were called
  through the gateway and since when, mark the tools never called as "not used", and turn
  them off together (#294).
- **The MCP tools of the last chat:** Context shows how much of a Claude Code chat's window its
  MCP tools took, by server, and the Overview says when a server did not connect (#296).
- **Tool search off:** when a Claude Code chat sent every MCP tool in full because tool search
  was off, Context marks its MCP tools in amber and the Overview says so (#298).
- **A long list comes in fast:** the rows of a long list, such as Changes, no longer take
  seconds to come in one by one; the last row starts within half a second (#303).
- **Documents that agree:** PRIVACY.md names every file Kitden keeps, the README every time it
  goes online, and the guide and the plugin's audit skill say what Kitden does today (#299).
- **Codex's newer skill lists:** Kitden reads Codex's short skill lines (`- name [r0]`, behind
  its `compress_skill_paths` setting) and the line that counts skills left out, and checks a
  skill's short description, which Codex sends in place of the long one, so it is no longer
  called cut. A cloud or executor package skill on the list no longer makes it unreadable.
- **What a client skips, and plugins it was missing:** Claude Code items it does not load (a
  `CLAUDE.md` over 4 MiB, a skill or command named `anthropic-skills`, a server with a `url` and
  no `type`) show Off with the reason. Plugins in Claude Code's skills folder and in Cursor's
  local plugins folder are listed.
- **Organization skills, required plugins, hooks that wait:** Claude Code's organization skills
  are listed. A plugin the organization requires shows On, and synced plugins show Off when
  `syncClaudeAiPlugins` is `false`. A project's hooks show as unknown until its folder is
  trusted.
- **Codex's own skills:** the skills Codex brings itself show on List, Map and Context as "Built
  into Codex", each with an On/Off switch (#315).
- **The plugin needs Kitden 1.0:** its skills use answers that came in 1.0, so the install skill
  now offers an update for an older Kitden (#299).
- **Sign in with your own app:** a server that signs in only with an app registered with it, such
  as Slack's, takes your app's Client ID and secret in the gateway (#314).

### 1.1.1

- **No how-to lines in Context's groups:** a group no longer says how to pick several skills or
  that each skill's switch is in its Details; the guide says it (#282).
- **The menu highlight stays on its icon in a narrow window:** in the top row the Overview count
  sits on its icon's corner and takes no room, so the icons are spaced evenly (#283).

### 1.1.0

- **Context says the limit once, and tells chats of one day apart:** the share stands beside the
  limit on the bar ("Limit: 8,000 characters · 1%") and leaves the top paragraph; each row of the
  chat menu has the time of day ("Oct 1, 14:00") (#279).
- **Codex's verdict when a skill file is gone:** Kitden works out from Codex's own rule which
  skills went whole, finds a moved skill or a plugin's new version folder, and names only the
  skills it still cannot tell for (#277).
- **Your organization's Claude Code settings:** what your organization turns off in Claude Code
  shows Off with its reason and no switch; the organization's MCP servers are listed (#275).

### 1.0.0

- **The review stays open after a removal:** "Show changes" pressed right after a skill's removal
  is previewed is no longer covered a moment later by that skill's Details (#270).
- **Claude Code's AGENTS.md:** a project's `AGENTS.md` and `.claude/AGENTS.md` are listed for
  Claude Code when it reads them: with no `CLAUDE.md` in the project or above, or when its
  setting says always (#269).
- **Read more shows the text once:** a long description found in a catalog opens in place of its
  short copy, not as a second copy under it (#268).
- **A server with its own sign-in client stays direct:** an entry with a client ID made in
  advance (`oauth` in Claude Code and Codex, `auth` in Cursor) no longer moves into the gateway,
  which would drop that ID; its row says why (#267).
- **A project's chats include its worktrees, and three small fixes:** on Context a chat in a git
  worktree of the picked project is that project's chat, named by its project with All projects.
  The restart strip says less ("Restart Codex.") and goes with Done, since Kitden cannot see a
  `/reload-plugins`. The count in Context's verdict opens the groups of the skills it counts. A
  long chat label ends in "…" so the card's title stays on one line (#265).
- **Look at another chat on Context:** the window card's label opens your recent chats; pick one
  to check its skill list, and go back to your last chat in one press (#263).
- **Small fixes before 1.0:** removing a skill's folder says "Removed, except in atlas" when a
  project keeps its own copy, not just "Removed". The page reads skills again when a skill's
  folder is moved in or out, and open Details show it. A `kitden show` or MCP item names
  `secret_present` only when it has a secret, so one client's answer stays under 50,000
  characters on the large sample (#262).
- **Context reads the chat you wrote in:** Context, the Overview, `kitden scan`, `kitden show` and
  the MCP answers read the last chat you typed in, not the last one an agent started; another chat
  is shown only when you have none, and says whose it is (#261).
- **Last tails before 1.0:** with a project picked that has no chat of its own, Context marks each
  skill on or off by that project's settings, as the Library does. Codex's Context shows one
  estimate on one window, with no card for another model's window or for a default limit that
  is not set, and its Overview card says what Context says of 10,000 tokens (no skill left out,
  every one still cut short). **Keep this one…** is not offered where a Codex `[[skills.config]]`
  entry in any `config.toml` names either copy.
  `kitden scan` names the fix for skills that did not fit before the notes, which it then calls
  "other notes", so "nothing to fix" no longer follows the cut skills.
- **Removals tell the truth; Context answers everywhere:** removing a skill's folder, or a plugin
  installed twice, names the projects a client would have none in ("Claude Code: None in atlas and
  website") instead of "Loads once", reads the skill folders again first, and names the skills
  inside the folder. **Keep this one…** is offered only when no settings file sets either copy and
  no folder it removes holds another skill, and the copies card says "keep one" only where it can.
  Apply after a restart with a new link says nothing was changed. Codex's heavy setup gets the
  offer of 10,000 tokens with what it leaves. A project with no chat of its own shows the last
  chat there is. Context, the guide and the scan give the same reason when no limit is offered, and
  "not used" marks no built-in skill and none the last chat did not list.
- **The agent side says what it does:** **Add…** and **Remove…** on "Let agents read this setup"
  keep one name in the tray, the review, the toast and Changes ("Connect Cursor to the
  gateway"), and the tray row names what comes or goes with the entry: the gateway's servers,
  with their number, and Kitden's read. Under `uvx` the MCP server names the `uvx` line, and Add
  writes nothing and gives the install line. `show_setup` with a client names each skill's
  switch, and the `audit` skill reads it. Answers are compact JSON with `~/` paths and no empty
  fields: one client's on the large sample went from 109,813 to under 50,000 characters.
  `explain_item` with nothing found names the files Kitden could not read; `serverInfo` has the
  version; errors have no pydantic link; `client` lists the clients this home has. The page, the
  scan and the MCP answers count notes one way, and `loads` counts plugins and skills as the
  Library does.
- **Context and counts:** a heavy setup always gets an answer on Context: when Kitden only counts,
  it still offers 4% and says about how many skills keep only a name, and after the largest share
  is set the Overview card says what Context says. **Off in atlas** shows only where atlas's own
  settings turned a skill off. A Claude Code skill with no record of use says **not used** on its
  pill. The Overview's lede counts the cards it shows, the gateway card counts the **Move in…**
  rows, and the numbers that counted another set are gone (the Library's **Needs attention**, the
  map foot's "have their own rules"). **Add missing** counts a third copy as the **+** does, and a
  copies card opens the skill's own Details, not a plugin's skill of the same name.
- **Previews and copies tell the truth:** **Keep this one…** shows only when every copy is an On
  skill in your own folders that no project sets; a plugin's or a project's copy, and a plugin
  installed twice, list their copies with no button, and so does the Overview's card. The **+**
  in the Library List counts the copies there will be ("Loads 3 times"). Apply on a preview that
  a restart lost says nothing was changed and offers **Preview again**. The browser's Back to the
  first page opens the Overview. Which copy can stay is worked out once per scan, so a home with
  copies opens as fast as one without.
- **Agents get short, true answers:** the MCP server's `show_setup` and `list_findings` give a
  short summary by default (at most 4,000 characters on the large sample, from 336,000), name
  the skills your last chat cut and the files Kitden could not read, `explain_item` names a
  skill's On / Name only / Off, and a wrong client or kind says which ones exist. The guide has
  one "For agents" part: the plugin or the MCP server, how to add and remove each. **Let agents
  read this setup** says what Add does and can remove the entry. After `uvx … kitden scan` the
  last lines name a line that works, a late Ctrl+C prints no traceback, and `install.sh` and
  `install.ps1`, which pinned the version so updates did nothing, are gone (#252).
- **A release you can check:** GitHub keeps a signed statement that each release's files were
  built by this repository's release run (`gh attestation verify`), the release run takes
  kitden-sdlc at a fixed commit, and pull requests are tested on Python 3.13 too (#249).
- **The estimate tells two skills with one name apart:** turn one off and Context still counts
  the other, on the bar and in the estimate after Apply; two Codex skills of one name each have
  their own state (#248).
- **Two skills with one name on Context:** each opens its own Details, and its switch changes
  that skill and no other (#247).
- **Picking a Gateway tool moves nothing:** the bar with **Turn off**, **Turn on** and **Clear**
  takes the place of the line above the tools, so no row jumps from under the pointer (#246).
- **Pick several skills on Context:** Cmd/Ctrl-click, Shift-click or drag, then Turn off or Turn
  on in one Apply, as with Gateway tools (#245).
- **Fewer marks in the Library List:** a faint dash in place of **?**, every **Unknown** says
  why, and Codex plugins show their own names (#244).
- **A short project list:** the Project menu shows each project once, with a git worktree inside
  its main checkout and projects with nothing of their own under **Other folders** (#243).
- **The Library shows plugins and skills only:** the Instructions tab is gone and no note names
  an instruction file, while `kitden scan` still counts them and your agent can still ask Kitden
  about one (#242).
- **Calmer top bar and page changes:** the search box has room around its icon and "/", and
  going from one page to another no longer flashes the old page at a wrong size (#241).
- **Safer changes:** moving a server into the gateway no longer replaces a different server of
  the same name, the review says when a client keeps its own server of that name, Undo out of
  order is refused instead of ending wrong, and a failed **Apply all** names the change and why (#227).
- **One state on every tab:** the Library's Details say of the skill list only what Context says
  (nothing for Cursor or a project with no chat), and follow an Apply. Context names the folder of
  the last chat with **All projects**, keeps a Codex plugin you turned on, says why Cursor's plugin
  skills are not listed, and shows a project's own share. The Library names a project that turns a
  plugin off, and says why it has no switch there. A change waiting in the preview is marked
  **in preview** on the Library's and the Gateway's rows and cards too (#228).
- **The same actions wherever a thing is shown:** a skill has one switch, **On**, **Name only** and
  **Off** with its scope, in the Library and on Context, so a skill turned off turns on again where
  it was turned off, a Codex skill too. Context's plugin groups offer the Library's own switches,
  in a project too, and a trusted Codex project's own plugin entry gets its switch. A Codex server
  that is off shows on the Gateway as off, with **Turn on**. Where a client has no switch (Cursor
  skills, Codex's Name only, hooks, servers in Claude Code and Cursor), the page says so there.
  A skill's Details offer **Add to …**; a project's own skill can be removed.
- **Numbers and copies:** **Keep one…** on the Overview opens the item with its Details, which list
  each copy with its folder and offer **Keep this one…**. Every place counts copies the same
  ("3 times", not "twice"). `kitden scan` counts a plugin once however many projects set it, and
  its notes as the Overview folds them. The Overview's server card says how many more can move in;
  Changes counts an Apply of several rows as the toast does; a skill named like a built-in one no
  longer hides it on Context (#230).
- **The worst problem first, with its fix:** the Overview puts the skill list card first, with
  Context's suggested limit as its button and its cost; four or more cards of one kind fold into
  one row; a file Kitden could not read says where it is and offers **Copy path**; the gateway
  cards say what a move gives instead of calling the setup a fault. Context shows the fix, or why
  there is none, right under the verdict, puts the built-in group after the ones you can turn off,
  says why **Your skills** has no group switch, shows how often you used a Claude Code skill, says
  plainly that the rest of the window is not measured, and compares an estimate with an estimate.
  The header search says what it finds from each tab.
- **One word for one thing:** a client that is not on this computer says **Not installed** on
  every tab and in `kitden scan`; a waiting change says **in preview** on Context too; one label
  each for Move in, Remove, Add and Connect. After Apply on Context the toast says the restart a
  change needs. The browser asks before a reload drops the preview; the limit slider takes Home
  and End; texts that said nothing useful are cut or say what to do; findings for agents use the
  page's client names.
- **Papers that say what the page does:** the guide starts on the Overview, says how to use strict
  mode and a tool's Calls, and its Context and terminal parts are cut to what you do. The README
  and Privacy say exactly what Kitden does with secrets, and what it does not. The guide says what
  stays the same from 1.0. `clients.json` and each change record now say their format
  (`"version": 1`); older files read the same (#233).
- **Context shows the right numbers:** a skill removed since the last chat no longer counts or
  raises the suggested limit, and a skill of yours named like a built-in one is a skill of its
  own. A large Claude Code setup gets 4% suggested, with how many still show only a name, and the
  built-in skills' share in view. The limit line skips a step that would leave more skills with
  only a name; the offer and the line count one set. A Codex skill turned off stays, struck
  through, with its switch; Codex's own skills say they are built in. After Apply, the Overview's
  skill list card says a new chat shows it and no longer needs attention; with no fix, it says
  why. `kitden scan` and a skill's Details name the fix Context names.
- **One thing, one panel; safe copies:** **Keep this one…** shows only where every client still
  has the skill afterwards; where no copy can stay alone, the Overview's card and the Details say
  why and name Cursor's third-party setting. Removing a copy says how many stay. A skill has one
  Details panel, the Library's, also on Context, which adds its size, use and description. A state
  names the project whose settings set it (**On · Off in atlas**, **Off in atlas** on a pill), and
  **Name only** reads Name only in the List. A waiting add or move is marked **in preview** too, in
  every client's cell it reaches, and Context lists what the preview adds. The Library map's hint
  says what × does; a Codex copy in one project has one control.
- **A lighter page and honest numbers:** **Clients** in the left bar opens Choose clients (the
  page heads keep it only while a client is not installed); the Library List adds with **+**; **Add
  missing…** shows only when something is missing; **+ Add** in the Library is the one door to the
  catalogs. The Overview has one card for the servers that can move into the gateway, plain
  buttons in its folds, and buttons that say where they go. Foot hints show once, then sit behind
  their "i"; the scope line shows only for a picked project; a skill's Details have one Source row.
  One search box finds servers too. Counts mean one thing: the Overview's notes no longer count
  servers outside the gateway, a skill and a server of one name get a note each, the Library's
  client cards say **On:**, and `kitden scan` no longer counts the Claude account as a plugin.
  `gateway.json` says its format; `--home` is no longer in the help. Keep this one… with **All
  projects** keeps a copy in every project.
- **Context groups your skills by where they come from:** for Claude Code and Codex the skills
  stand in one group per plugin, your own skills, a project's, the plugins of your Claude account
  and the built-in ones, with the Library's names, largest first. Each header says how many skills,
  how many characters they take and how many showed only a name, in the same numbers as the bar,
  and a plugin's header has its switch: pressed, the estimate and the limit line count it before
  Apply. Its name opens the plugin's Details in the Library, whose Details now say what a plugin or
  a skill takes of the list, with a link back to its group. The two boxes "Description sent" and
  "Name only" are gone for Claude Code and Codex.
- **Codex's limit line where Kitden can only count:** when Kitden cannot rebuild your last Codex
  list, for example because a skill's file is gone, it counts your next chat with your skills as
  they are now and says so, and the limit line is there with its places, as for Claude Code. With
  no window known, a line says why there is no limit line and what brings it back.
- **What you turn off on Context looks off at once:** a skill or a plugin you turn off moves under
  "Turned off" right after Apply, also when Kitden cannot replay your last chat's list and the page
  shows that list. A plugin goes off as a whole: while its switch waits, all of its skills stand
  together under "Off after Apply" and the preview's row says what goes with it; after Apply they
  stand together with one "Turn on". A plugin skill's Details name the plugin first. The skills of a plugin that is off wait there after your next chat too, with
  its switch to turn it on again. A plugin's switch waiting in the preview, from Context or the
  Library, now counts in the estimate and on the limit line, as a skill's switch does. Where
  Kitden can only count, the estimate says about how many skills would show only a name
  ("about 3 of 92"), and where it cannot estimate at all it says why.

### 0.13.0

- **A stack on the map shows whose cards it holds:** with a client selected or pointed at, a folded
  stack brings that client's plugins, skills or servers to its front, dims the others in it, and
  its badge says how many are that client's ("3 of 55"). Before, every card on the front looked
  loaded by the client.
- **The plugins of your Claude account are in the Library:** the plugins the Claude app gives
  Claude Code from your Claude account have a group of their own, "From your Claude account".
  Each shows what it holds and can be turned off for all projects or one, with Undo; it stays in
  your account. On Context their skills name their plugin and offer its switch, instead of saying
  they have none. The terminal's own copies of these plugins are not read yet (#219).
- **Codex skills in sub-folders:** Kitden now finds a Codex skill in a sub-folder of a skills folder,
  also one inside another skill's folder. It has a row, a switch on Context, and counts in the
  estimates when you add it after the last chat. Removing the outer skill names the skills that go
  with it, also those that are off. A skill linked from one Codex folder to the other no longer
  shows as loaded twice (#217, #218).
- **Context says how your Codex skill list stands now:** when Codex skills were added or turned off
  after the last chat, an estimate under that chat's sentence says how many descriptions would be
  cut now, and the bar and the boxes show it. A Codex skill that is off no longer counts in the
  estimates (#216, #218).
- **Context says how your skill list stands now:** when Claude Code skills were added, turned off
  or turned on after the last chat, or the limit changed, an estimate under that chat's sentence
  says how many skills would show only a name now, and the bar and the boxes show it. The limit
  line counts the changes waiting in the preview, as the estimate above it does (#215).
- **A quoted skill description is counted as the client reads it:** a description in quotes with
  `\"` inside no longer shows backslashes in Details, one that goes on over several lines is read
  whole, and its length on the Context tab matches what the client sends (#214, #218).
- **The Add panels have an even gap above the hint:** the closed "Add a GitHub source" block no
  longer takes a row of its own (#204).
- **Claude Code items show the state they really have:** a hook whose `if` can never match, a
  project's plugin that is not installed, and a server you turned off with `/mcp` in one project
  no longer show as On, and approvals in your home folder's local settings count without a trust
  prompt (#201, #211, #218).
- **A skill's `when_to_use` counts in the Claude Code list:** Kitden now adds it to the
  description when it works out sizes and the limit, as Claude Code does (#202).
- **The Instructions map matches Codex and Cursor:** Codex shows no `AGENTS.md` in a project
  marked untrusted, and Cursor shows the `CLAUDE.md` at a project's root (#203).
- **Kitden follows `CLAUDE_CONFIG_DIR`:** with it set, or `CLAUDE_CODE_PLUGIN_CACHE_DIR`, Kitden
  reads and writes Claude Code's files in that folder, not in `~/.claude`. The page also notices
  a client's folder that is made after it started (#213).

### 0.12.0

- **Turn off more skills from the Context page:** 13 skills built into Claude Code have the same
  switch as your own, and a plugin's skill can turn its whole plugin off there. Skills that are
  off wait under Turned off. A skill Kitden cannot switch, such as one the Claude app adds, says
  where it comes from and why (#193).
- **Raise Claude Code's skill list limit from the Context page:** when skills showed only a
  name because the list ran out of room, drag the limit line on the skill list's bar (or use
  the arrow keys) to see what each step gives (1% up to 4%, in twelve places, finer while the
  list is small), snap to the first share that fits every description, and set it with a preview, a backup and Undo; its label opens the details. It
  works also when Kitden cannot replay the last chat's list: it then counts what all
  descriptions need and says so. A built-in skill, which has no file, counts as an earlier
  chat's list sent it, not at the longest a description can be.
  Codex's line does the same in tokens, for `[skills] max_context_tokens`. When your settings
  set more than the default, the line also goes down to every place between the default and
  today's limit, and it glides from place to place (not under reduced motion).
- **Turn a Claude Code skill off in one project beside your other skill rules:** Kitden refused
  this while your settings, or the project's, already held a skill rule; now one preview can hold
  rules for all projects and for one (#194).
- **A skill listed with its command is read right:** Claude Code lists a skill as `name (command)`
  when you type another word to run it. Kitden took such a skill for name only and added its line
  to the skill before it; now both are read and counted as sent (#192).

### 0.11.1

- **Kitden reads `skillListingBudgetFraction` and `skillListingMaxDescChars`:** the limit and the
  estimates are right for a person who raised or lowered Claude Code's share of the context
  window for the skill list, or its cap on one description. A fixed
  `SLASH_COMMAND_TOOL_CHAR_BUDGET` still wins when both are set (a guess: the docs do not say).
- **The last chat is the one with the newest full skill list:** Kitden took a later list of
  added skills as a new last chat. The Claude app can add skills to a chat nobody is in, so two
  old chats became "your last chat". Skills the app adds to an old chat no longer make it the
  last chat.
- **`kitden show context` finds your last chat from any folder:** as the scan does, with no chat
  in the current folder it shows the last chat in any folder and names that folder. With
  `--project` it stays with that folder.

### 0.11.0

- **Picking a project is quicker when its last Claude Code chat is far down the list of
  chats:** Kitden no longer reads every newer chat log in full. On one real setup the read of
  the logs went from about 4 s to about 1 s.
- **The Library's Instructions tab says an empty map once:** when the server's note already
  says why no file is shown, "No instruction files here." is left out.
- **Pages say which clients are off:** the Overview, the Library, the Gateway and the Context
  page each say it in a quiet line, such as "Codex is turned off in Kitden."
- **`kitden scan` puts the problem first:** each agent prints as a block with its version,
  then whether its skill list fit and the names of the skills that did not, then one line,
  "On this computer: 2 plugins, 4 skills, 2 MCP servers", where it printed one count on each
  line. A line says why a chat's skill count differs, an agent with no skills says
  "nothing yet", the notes say they need no fix, and the last line says what to do, such as
  "To make the skills fit, turn off the ones you do not use". The Claude Desktop Code tab is
  one line under Claude Code, a line no longer breaks inside `kitden show findings` or
  "+26 more", a skill reached twice counts once, and a file that cannot be read gets a reason
  in words. A client that is not installed reads "Codex: not found".
- **A description that a plugin update changed is not counted as cut:** when a Codex plugin was
  updated after your last chat and a skill's description changed with it, Kitden compared what
  the chat sent with the new text and said it was cut, such as "31 of 61 cut to 139–338
  characters" for 30 real cuts at 334–338. It now leaves that skill out of the count and says
  it cannot tell for it, and the check against Codex's rule passes again. The same holds when
  the update only added text to the end of a description.
- **Choose which clients Kitden reads:** **Choose clients…**, a button at the top right of the
  Overview, the Library, the Gateway and the Context page, lists Claude Code, Codex and Cursor
  with a switch each. A client you turn off is not read at
  all: no scan, no version or plugin command (Codex's 15 s wait is gone), and it leaves the
  Overview, Library, Gateway and Agents pages, `kitden scan` ("Codex: turned off in Kitden") and
  `kitden show`. Nothing in the client's own settings changes. Kitden keeps one client on, and an
  Undo of a past change to an off client says "Turn Codex on to undo this."; a preview made
  before the client was turned off is not applied either.
- **Page polish from a first walk through the page:** the hint line no longer lies over page
  text, the Overview is one column when its map does not fit, and its title is "Overview" with a
  lede that names your clients. Overview notes with the same words fold into one row ("46 items
  load from another client."). A search on the Library or Gateway map scrolls to its first match.
  The Changes link shows no count, and a change of several rows reads in the past tense. Context
  says what a pill's number is, shows a plugin skill's plugin, and drops the sentence about an
  estimate nobody asked for. The Library says what each client loads, not "Connected", and says
  why a client has no instruction file. The Library and Gateway ledes say what the page is, and
  the guide says how to open the page again and when it stops.
- **A client block on the Library map agrees with what is under it:** on the Instructions tab
  it counted commands and agents as files, so a block could say "2 files" above "Claude Code
  loads no instruction file". It now counts instruction files, and says "Commands and agents
  only" when those are all a client reads. On the Plugins and skills tab a client whose only
  item is a hook said "Nothing loaded"; it says "1 hook".
- **The Overview opens fast with many projects:** to count the projects with rules of their
  own it built the whole Library map for each one, 12 seconds for 26 projects on a real setup.
  It now checks only the rules, about a second there, and draws as soon as its own read
  arrives.

### 0.10.3

- **A server's access is clearer in the gateway:** Add access… shows once, offers Sign in only
  to a server that has it, keeps Back to Details, and fills in the key a catalog says the
  server requires, which now shows as "Needs key" on the map, also after Rescan (#163).

- **A reload draws the Gateway at once:** it no longer waits for the Overview's slow read of
  the chat logs, and a change the stopped page could not prepare says Kitden is not running
  (#163).

- **Built-in skills are marked on the Context page:** skills built into Claude Code, such as
  `dataviz`, are not files, so the Library cannot show or turn them off. Their pills now say
  built-in, and their Details say Kitden cannot turn them off (#164).

- **Hooks that `disableAllHooks` turns off show as off:** Claude Code runs no hooks from its
  settings files when `disableAllHooks` is true, but Kitden showed them as on. It now reads the
  flag as Claude Code does, the local file over the project's over yours, so a project that
  sets it to false shows its hooks on there (#147).

### 0.10.2

- **`kitden scan` says when it waits for Codex, and does not wait twice:** while Codex lists
  its plugins (up to 15 seconds) the terminal says so, and a repeat run within an hour,
  with an unchanged `config.toml`, reuses the stored answer (#155).
- **The README's first screen shows how to try Kitden:** the command `uvx --python 3.13 kitden
  scan` sits right under the tagline, with a line saying it only reads. The desk button and
  the contributor links moved down to "Help build Kitden" (#154).
- **The scan names the skills that did not fit:** `kitden scan` lists the skills your last chat
  sent by name only or cut, names the warnings, counts the notes and ends with `kitden open`
  (#156).
- **The scan finds your last chat from any folder:** run in a folder with no chat, such as
  the home folder of a new terminal, `kitden scan` reads your last chat in another folder and
  names it. A chat whose folder changed while it ran now counts for each folder it was in
  (#158).
- **Secrets in a server's arguments go to the Keychain:** a value like `--api-key=…` or
  `NAME_API_KEY=…` in a moved server's command no longer stays in `gateway.json` as plain text;
  a server moved in earlier gets **Move secrets to the Keychain…** (#157).
- **Browser tests for the main features:** Context, setting up the gateway, Move all,
  removing a server's own entry, searching the catalogs, adding a GitHub source, adding a
  catalog skill, adding and removing plugins, adding a server with a `${VAR}` header to Cursor
  and Codex, Apply all, Redo and updating Kitden from the page are now done in a real browser
  every night, as a user does them (#145, #146, #148, #153).

### 0.10.1

- **A skill's description in Context:** a skill's Details shows its description, with the part
  the agent did not get in grey (#135).
- **Context shows your real Codex chat:** `codex exec` runs are no longer taken for a chat,
  and chats handed over from ChatGPT now count (#133).

### 0.10.0

- **The page is tested in Chrome, Firefox and WebKit:** every night the browser tests run
  in Google Chrome and Firefox on Ubuntu and in WebKit on macOS as well as in Chromium, so a
  page bug in one browser shows within a day (#129).
- **Only the Kitden gateway:** Kitden no longer works with outside gateways (Obot, MetaMCP or
  one added by its address). Adding one, connecting clients to it, switching between them and
  moving servers into one are gone. Kitden deletes their saved list when it starts; a client
  entry that pointed at one shows as an ordinary server, and old changes made in one leave the
  Changes page.
- **A tool left off says so in Kitden's words:** a call to a gateway tool that strict mode or
  a project rule leaves off now answers "<name> is turned off in Kitden.", as a tool turned
  off does, instead of the MCP library's "Unknown tool", and one turned on during a session
  can be called even if it was not offered at the start (#121).
- **Claude Code project servers show whether they are approved:** Claude Code keeps the
  approval of the servers in a project's `.mcp.json` in its settings files, and moves older
  approvals there from `~/.claude.json`. Kitden read only `~/.claude.json`, so approved and
  rejected servers showed as unknown; it now reads the settings files and folder trust as
  Claude Code does (#115).
- **Codex plugins turned on or off in one project:** a trusted project's `.codex/config.toml`
  can switch an installed plugin on or off there. Kitden now shows that choice, counts it in
  what the project loads, and can change it with preview, backup and Undo (#115).
- **Secrets come back from the macOS Keychain as they went in:** a secret with letters outside
  ASCII is no longer read back as hex, and one longer than about 1,970 bytes, which used to be
  stored cut, is now refused with a reason before anything is written, so a refreshed sign-in
  that does not fit no longer replaces the one saved before (#114).
- **The Claude Code plugin installs without a GitHub SSH key:** the marketplace named the
  plugin's repository in a short form that Claude Code fetches over SSH, so the install failed
  for people with no GitHub SSH key; it now names the https address (#106).
- **Cursor skills in sub-folders:** skills inside category sub-folders of `.cursor/skills` and
  the other skill folders Cursor reads now show in Kitden, and removing one deletes only that
  skill's folder (#104).

### 0.9.2

- **`kitden scan` says exactly what it left alone:** its last line is now "Your agents'
  settings were not changed: scan only reads them." Scan keeps one file of its own, the
  versions it found, so "Nothing was changed" said too much.
- **The line in PyPI and the MCP Registry names MCP servers and plugins again:** "See the MCP
  servers, plugins and skills Claude Code, Codex and Cursor load, and which skills got cut".

### 0.9.1

- **`kitden scan` says whether your skills fit:** under each agent it prints one line about its
  skill list, such as "In your last chat on Oct 1, 4 of 20 skills showed only a name", and it
  ends by saying that nothing was changed.

### 0.9.0

- **Context knows the newest Claude models:** a chat on Sonnet 5.5, Fable 5.2 or Haiku 5.5
  is sized as a 1M window at 3 characters per token, as Claude Code does, instead of Kitden
  working the window out from the list.
- **Context says how much was cut:** a description Codex cut short shows how much of it was sent,
  such as "342 of 570". When a plugin was updated after the chat, Kitden reads the skill from the
  plugin's new version instead of setting it aside.
- **The Context page shows your newest chat:** it takes the skill list sent last, not the chat
  file changed last. Codex's cuts now follow Codex's own code, and its window follows
  `model_context_window` in `config.toml`. For Claude Code, Kitden reads the skills the Claude
  app adds, so it can check its estimate against your chat again (#73).
- **Map groups fold into card stacks:** the Gateway and Library open on the map at any size, where
  a group of two or more starts as a stack of cards that opens five at a time and folds back with
  Collapse (#77).
- **Releases come from one pull request:** each release is one pull request to review and
  merge; the tag, PyPI, the GitHub release, the MCP Registry, Homebrew and the plugin follow on
  their own. Both plugin marketplaces read the plugin from the `release` branch (#71).
- **`kitden open` after an update in a terminal:** when the page still running is from another
  Kitden version, `kitden open` stops it and starts the new one, instead of giving a link to a
  page that can only fail.
- **Context shows the large skills:** on the side whose descriptions are sent, each skill and its
  piece of the skill list turn from grey to orange with the length of its description, so the
  few skills that take most of the list stand out (#72).

### 0.8.0

- **Update from the page:** when a newer version is out, the rail shows an Update button beside
  the version (the page checks at most once a day, when it opens). After your yes it runs
  `uv tool upgrade kitden` or `brew upgrade kitden`, shows each real step, and reloads the page
  on the new version. Installs Kitden cannot update itself (uvx, pip, source) show the command to
  run. `kitden show` and `kitden mcp` never check for updates.
- **The gateway restarts in place:** the Kitden gateway moves to the new version by itself, and
  your agents keep their connection.
- **A strip when an agent needs a restart:** after an Apply, an amber strip under the top bar
  names each client that must be restarted to see it, with "Got it". Kitden never restarts an
  agent for you.
- **Client entries use the stable launcher:** the `kitden` entry Kitden adds to a client runs
  the install's own launcher (uv's tool folder or Homebrew's `opt` link), so an upgrade does not
  break it.
- **Update for an old `kitden` entry:** when a client's `kitden` entry runs a program that is
  gone, or a versioned Homebrew folder, the page offers Update. It changes only the entry's
  command.
- **Installed twice:** when both uv and Homebrew installed Kitden, a quiet line under the version
  says "Installed twice: uv and Homebrew", and Details shows how to remove one copy.
- **Hidden tabs give their connection back:** a tab in the background closes its live
  connection, so a new tab no longer hangs when many tabs are open.
- After you update to this version, restart your agents once; later updates from the page need
  no restart. If a gateway cannot move to the new version by itself, it keeps working on the old
  one until the agent restarts.
- **Catalog search counts its results:** results come 60 at a time with Show more, plugins come
  before skills, and a GitHub source shows all its MCP servers (#61).
- **Reads by shape, not by version:** a client's chat log, settings and Cursor switches are read
  by their shape, so a new client version less often hides what Kitden shows (#54).
- **Privacy and security pages:** PRIVACY.md and SECURITY.md; the plugin links the privacy page,
  and its `install` skill no longer runs a downloaded script (#52, #53, #55).

### 0.7.2

- **The plugin has no server:** its skills now run the command `kitden show`, which only reads.
  One build works for Claude Code and Codex, and the plugin needs Kitden 0.7.2 or later.
- **`kitden show`:** prints one read-only answer as JSON: `setup`, `findings`, `item NAME`,
  `projects` or `context`. The answers are the same as the MCP server's.
- **Four new skills:** `context` says whether your skills fit, `before-install` looks whether an
  item is already set up, `open` opens the page, and `install` installs or updates Kitden after
  it asks.

### 0.7.1

- **The plugin's server only reads:** the plugin now starts `kitden mcp --read-only`, which
  offers Kitden's four reading tools and never the tools of servers in the gateway. The plugin
  needs Kitden 0.7.1 or later.
- **The gateway link is always the page's own entry:** the page no longer counts the plugin's
  server as a client's connection to the gateway. If your servers are in the gateway and a
  client had only the plugin, click **Connect** for that client on the page.
- **The plugin README says what runs:** the four tools, what they read, prompts to try and what
  to do when the server fails.

### 0.7.0

- **Context: do your skills fit?** A new page shows what Claude Code and Codex sent in your
  last chat, and switches a skill to Name only (Claude Code) or Off. Estimates show only while
  Kitden's rule rebuilds that list.
- **Name only is shown:** a skill set to Name only in Claude Code now says so in Library
  Details and in the MCP tools.
- **The plugin can audit a project:** the new skill `audit` (`/kitden:audit` in Claude Code) has
  the agent compare what loads with the project you are in and list what to turn off. You make
  the changes on the page. The READMEs say what the MCP server gives and what the plugin adds.
- **The plugin's first skill is now `show-setup`:** the old name `setup` read like an installer.
  The plugin also has an icon, named in its manifest for the directory listing, and its skills
  forbid editing settings files in the same words as the MCP server.
- **The plugin's skill answers more questions:** it now also starts for questions that name MCP
  servers, skills, plugins, hooks or instruction files, and for requests to turn one on or off or
  remove it. Without Kitden it shows the install line itself, after checking `kitden --version`.
  The plugin's description says it needs Kitden installed.

### 0.6.5

- **A server that starts in its own folder can move into the gateway:** the gateway starts it
  in that folder, so it works in every client, also in Cursor, which has no start folder setting. A folder
  the client fills in, or one that is not on this computer, still stays direct, with the reason.
- **A fast Apply no longer flickers:** when the write ends within 300 ms, the bar keeps its
  words and goes straight to Applied, instead of flashing "Applying…" and resizing twice.
- **Clearer reasons a server stays outside the gateway:** "needs values its client fills in
  when it starts" instead of "reads values from your shell", and "must start in its own folder,
  Openwebui" instead of "starts in its own folder".
- **Remove works for plugins when Claude Code was started in the home folder:** Kitden no
  longer reads `~/.claude/settings.json` a second time as that "project's" file, so a user
  plugin, hook or skill has no project copy. Remove ran `uninstall -s project` on that copy,
  and Claude Code refused it.
- **The toast names the client that refused a change:** when a client's own command fails,
  "Nothing was changed" now says "Claude Code refused the change" instead of "The change did
  not check out". Thanks to @chiragjangiir (#25).
- **The MCP tools say when to use each one:** every tool description names the sibling to
  use instead, and project_path explains what it takes, as Glama's tool quality score asked.
- **Servers that apps write back:** when a server runs from a Mac app such as Pen, the review
  says the app may write it back, the Gateway names the app when its entries differ, and
  Changes and Overview say when a removed server is back. Its Overview card opens the entries
  outside the gateway, even when the gateway holds a server of the same name.

### 0.6.1

- **Ready for the MCP Registry:** the package carries the name the official MCP Registry
  checks, `server.json` describes `kitden mcp` for it, and `glama.json` names the maintainer
  for Glama.
- **No empty filters row:** the MCP add panel no longer shows an empty filters row above its
  results.
- **README in four parts:** the map, find and add, the gateway, and why it is safe. It shows a
  search of the catalogs and names the Claude Code plugin.
- **Ticks in line:** in the add panel, each agent's tick under Add to starts at the same edge.
- **Copy announcements:** screen readers hear whether copying a command worked or failed,
  including repeated attempts.

### 0.6.0

- **No Add where it cannot work:** a client that cannot take a server (Claude Code has no
  start folder setting; Codex cannot use an SSE connection) gets one line that says why, on the
  Gateway and in the Library, in place of an Add that would be refused.
- **Pick tools on the map too:** Cmd, Ctrl or Shift and a click, or a band over the tools
  column; Turn off, Turn on and Space work from the map's hint line, and the server's
  Details show the same pick.
- **Hover words that add something:** only labels that leave something out have hover words;
  a long list of projects in a tool's sentence is counted ("9 projects"), names on hover.
- **The Kitden house in List:** the Kitden gateway's tile shows its house, not "GW".
- **No flicker on a refused change:** a button says "In preview" only once the preview took it.
- **Add access to a server in the gateway:** its Details can add a token, a header of its own,
  a browser sign-in, or a variable for a local server, through the preview with a backup and
  Undo. A server that answers without the value says its first call checks it.
- **Needs token:** a server that starts without a token but turns down calls (agent-docs does)
  shows "Needs token" on the map, and the agent is told where to add one.
- **Hover words:** every button and switch says what it does and what changes, in the page's
  own style.
- **Pick several tools:** Cmd or Ctrl and a press, Shift, or a drag over the rows picks tools;
  Turn off or Turn on changes them all in one row of the preview.
- **Exact versions only:** a registry server runs only at an exact version (semver for npm,
  PEP 440 for PyPI); `owner/repo`, `./dir`, tags and ranges are refused.
- **No values in repr:** a file edit's old and new entry and a gateway edit's server stay out
  of `repr`, so a traceback or a log line cannot show a secret.
- **Gateway settings kept:** adding a gateway when Kitden's own `settings.json` cannot be read
  is refused with "Kitden could not read its settings, so it saved nothing." instead of
  replacing the file.
- **Preview refuses, never fails:** a file or folder that a change would read but cannot (no
  access, a folder in place of a file) gives "Kitden could not read …" instead of an error 500.
- **Client commands end cleanly:** a client's own command runs with no input and in a process
  group of its own; when it takes longer than 60 seconds, the whole group is stopped, so no
  helper it started keeps the pipes or the write lock.
- **Cancel forgets secrets:** cancelling a preview, or an Apply that stops because a file
  changed, clears the secrets typed for it: Keychain values, and the secret parts of new file
  entries and gateway servers.
- **Plugin servers stay outside too:** a server from a plugin's `.mcp.json` or a catalog row
  whose address is on this computer or a private network is not asked before Apply; the
  gateway reaches it only once you apply. Project files were already never moved.
- **Undo in a safe order, and again:** Undo takes servers out of a gateway last, once the
  client files read back as before, so a server is never in neither place. An Undo that stopped
  keeps its Undo button and can be pressed again; what is back already is skipped.
- **A crash during Apply is found:** the change is saved as Applying before its first write.
  At the next start such a record says "Kitden stopped during Apply" and names the files to
  compare with their backups; nothing is put back on its own.

### 0.5.0

- **Python servers from the catalog:** an Official MCP Registry server published only on PyPI
  runs with `uvx name==version`, with its required values asked for as for npm. Without uv the
  row says to install it. A server Kitden cannot add says why: "Only a Docker image",
  "Only an .mcpb bundle" or "Only an SSE address".
- **The band says what it left out:** on the Gateway map, servers outside the gateway that
  cannot move in are counted in the hint, which points to their Details.
- **Linux:** Kitden runs on a Linux desktop as on a Mac. Secrets go to the desktop keyring
  through `secret-tool` (libsecret-tools); the page says "keyring" there and "this computer"
  in place of "this Mac" on both systems. `install.sh` accepts Linux and installs Kitden from
  PyPI by version, so git is no longer needed. CI runs every check on macOS and Ubuntu, with
  one real keyring round trip.
- **Homebrew:** `brew install konstantinstarovoytov/tap/kitden` installs Kitden without uv,
  from a tap that follows PyPI releases on its own. The same formula can go to homebrew-core
  once the repository passes its notability bar (225 stars for a submission by the author,
  75 if someone else submits; checked 2026-11-03).
- **Lean README:** the logo and slogan, then three scenes of the real page in light and dark,
  each with a line on what it shows, cropped to the part it is about and different in look: a still of what each agent
  loads, then two short animations, sharing servers across all agents and turning tools off.
  Animations are filmed one frame at a time, so the motion is even. Then the other features
  as benefits, why it is safe to use, what it needs, two commands and one line to update. Steps, privacy and limits moved to
  [the guide](docs/guide.md). `scripts/record_readme.py` makes the pictures again.
- **Safer Apply** (review of 2026-11-03): any error during Apply now puts everything back,
  and one restore action that fails no longer stops the others. A client command that fails
  halfway is taken back too. "The original settings were restored" is said only when every
  file reads back as it was; otherwise the error names each file that is not.
  A secret that was already in the Keychain gets its old value back.
  Each file is read again just before it is written, so a client that rewrites its file
  during Apply (Claude Code does) keeps its change; if the entry itself changed, Apply stops.
- **Sign-in checks stay outside:** when a server on the internet names an address on this
  computer or a private network in its sign-in answers, Kitden does not fetch it. Such
  addresses are found after the name is looked up, in every spelling (`127.1`, `0x7f.0.0.1`,
  a name that points at `10.x`). A server added at a local address is still checked there.
- **Gateway key stays put:** Kitden no longer follows a redirect or a proxy when it talks to
  a gateway, so the Obot key and the MetaMCP sign-in go to the gateway's own address only.
- **Fixed secret tool:** an installed Kitden always runs `/usr/bin/security` or
  `/usr/bin/secret-tool`; the variables that point tests at stand-ins work only from a source
  checkout.
- **Stable tool names:** a tool's bare name in the gateway stays with the server that had it
  (kept in `gateway-names.json`), so a server added later gets the `<server>_` name instead
  and a client rule for `mcp__kitden__search` keeps meaning the same tool.
- **Scan survives bad files:** a project file that is not UTF-8, nests too deep, is over
  5 MB or is not a regular file (a FIFO) is shown as a problem of its own; the scan goes on
  and lists everything else.
- **Calm Apply:** while a change is written, Apply never narrows and widens with one glide,
  so Cancel beside it no longer jumps as the words change.

### 0.4.0

- **Add button and cards:** "+ Add servers" and "+ Add plugins" sit in the page header, and an
  "Add a server" / "Add a plugin" card ends the map's groups.
- **Group drag:** several servers outside the gateway can be picked with a band or Shift-click
  and dragged onto the gateway together, each becoming its own preview.
- **Tokens:** a server that needs a token waits in preview, amber, with "Add token". The token
  is checked against the server before Apply and kept in the Keychain; Apply writes the other
  changes while it waits. A server that allows no sign-in for Kitden asks for an API key at once.
- **Browser sign-in:** "Sign in" opens the server's page; Kitden catches the redirect on its own
  page, checks the sign-in before Apply and keeps the tokens in the Keychain only. The gateway
  refreshes them; when that fails the server shows "Needs sign-in" with Sign in again.
- **Access in Details:** a held server's secrets show by name, only their start and end, with
  Replace and Remove (Sign in again and Sign out for a sign-in).
- **Guided adding:** catalog rows have drag handles and one hint; declared headers and
  environment values are asked for before Preview. A catalog server in preview shows on the map
  in its group. The access check names itself, so servers behind Cloudflare are no longer
  mistaken for ones that need sign-in. Generic registry names such as `com.neon/mcp` show as the
  publisher's name. Tools show after Apply without Refresh tools.
- **Checks:** every push runs the page's tests, a coverage floor, the start-time budget and a
  dependency audit, besides the Python tests.

- **Catalog separation:** the MCP picker excludes the built-in plugin catalog.
  Personal GitHub sources still offer MCP servers there. Known unsupported entries
  show Unavailable and cannot be dragged.

- **Direct skill adding:** a single folder opens automatically, including root skills.
  Dragging uses the reviewed folder. Details read only SKILL.md; Preview validates all files.
  Root skills download in one archive request.
  Loading uses a quiet surface pulse; long descriptions fold behind Read more.

- **Skill selection:** unmatched or duplicate catalog names offer repository folders inline.
  Each choice pins its source version for preview. Failed reads stop the loading animation.

- **Catalog fixes:** initial skills come from the public all-time leaderboard, ordered by
  reported installs. Loading animates the blocks themselves. Result rows grow for wrapped
  names and source labels; search controls wrap in narrow panels.

- **Compact catalog:** a narrower adaptive panel leaves map targets visible. Online items
  use existing drag previews for clients or the gateway. Search waits for a short typing
  pause and ranks exact names first; skills show source-reported install counts. Details
  use an indeterminate progress bar with reduced-motion support. MCP ratings are not invented.

- **Simpler catalog:** + Add loads initial results and opens item details beside the list.
  Sources beside Search supports custom GitHub source editing, removal and immediate Undo.
  Client selection stays explicit; all client writes use Preview, Apply, backup and verify.

- **Online sources:** + Add opens Catalogs first, with a visible On this Mac alternative.
  Sources and kind filters use buttons. Individual plugins are not preset catalogs; searches
  survive a trip to Details and installation asks for clients explicitly. Search skills.sh, the official
  MCP Registry and selected GitHub sources. Review source details, then use the existing
  preview, Apply, verification and Undo for skills, plugins and supported MCP transports.
  Add public GitHub sources without changing client settings. The offline demo stays offline.
  See [online sources](docs/discovery.md) for supported formats and current limits.

### 0.3.0

- **README story:** a smaller animated logo, a four-step Gateway tour, a three-step Library map
  tour and an actual before/after Undo. Images come in both themes; the tour rests
  on the result and shows a still result under reduced motion. Library, Gateway and Undo show
  the value before the safe sample and installation. Requirements sit beside the commands;
  setup details fold below the story. Library names actions and read-only limits for each kind.
  Linked checks, release and license badges and a contributing guide support public sharing.
  Release-ready install and demo commands use PyPI. Examples show Superpowers, frontend-design
  and Context7, with names checked against their official sources on 2026-10-29.
  Demo steps name their result; privacy and Undo describe their actual limits.
  `scripts/readme_demo.py` starts the isolated capture sample;
  [readme-media.md](docs/readme-media.md) explains the images.

- **The mockup's look:** Inter and JetBrains Mono come with Kitden, line icons in every place,
  the mockup's colours in both themes, a new side rail and top bar, and calm motion with one
  shared timing. Under the pointer a grid of dots shows on the page, and a map block or an
  Overview card takes a soft glow; both are off under reduced motion. Overview, Gateway and
  Library use the whole width, and the buttons in Details are as wide as their words. The page
  was checked beside the mockup, frame by frame and motion by motion
  ([phase8-check.md](docs/mockup/phase8-check.md)).
- **README:** an animated hero at the top (the door glows and smoke drifts from the d, then it
  rests), the slogan "Your AI coding tools, under one roof.", and new screenshots of the four
  pages in light and dark.
- **The logo's gesture:** when the page opens, and when the pointer comes to the logo, the door
  of the house on the rail glows warm and a soft stream of smoke leaves the d and drifts right,
  about four seconds; nothing under reduced motion. The logo is a link to the Overview. The
  shape and times are in `design/logo-motion.md`.
- **Gateway map:** blocks glide and unfold in place (and land when the browser holds frames
  back), links take the pointer (× to remove, by keyboard too, also in Safari), and a selected
  block dims everything off its path. Blocks look like the mockup:
  lamps, ports, the gateway's counts that roll, and on each tool how many projects have a rule of
  their own for it. Changes in the tray show on the map: a connect draws a dashed link, a
  disconnect or a removed entry makes its line leave, and a server moved out waits outside, "Moves
  to" its client; a click on one takes it out. Drag a server from outside onto the gateway: the
  gateway lights and a slot opens; while the move waits the server shows only in the gateway, and
  taking it out glides it back. Drag a server in the gateway onto a client to move it out: the
  client lights and a wire follows the server, or the tip says why that client cannot take it.
  Drag a client that is not connected onto the gateway to connect it: a wire runs to the pointer
  and snaps to the gateway, which lights; a client a plugin connects says why it cannot. A group
  of more than six shows five at a time: "N more" turns to the next five in place. Map | List
  swaps with a short fade, the List has the mockup's columns and rows, and a search dims what does
  not match with a soft blur. Its chip counts the matches lit on the page shown, on the Library
  map too; a server the count folded during a search stays folded for that search. Picking another
  project changes the map in place: counts roll, tools that turn on or off draw or take back their
  links, open servers stay open, the tray's rows keep their looks, and an open tool or server
  panel steps to the new project. Tab reads the links in reading order, and a link keeps its focus
  while a change is written. A hint line under the map says how to use it. Reasons and counts use
  the same words as the panels. After Apply or Undo the map lands its rows with no cross-fade, and
  a gateway Kitden cannot reach says "Not connected" on the map, with the reason in its Details.
  The add-gateway form can be cancelled. The round count on a server (and on a Library plugin
  card) is a button: it opens or folds the block and nothing else, with no Details.
- **Library map:** the Library opens on a map like the Gateway's: the clients, then the plugins
  and skills they load, under where they come from (each marketplace, your skills, your settings,
  and in a project what only that project has), and a click on a plugin shows what it holds. A
  plugin says how many things Kitden read inside it. Cursor's plugins through Claude Code show as
  a faint line. Big groups and big plugins show a page at a time. Map | List swaps to the List,
  and old Library links land where their kind lives now. Kitden now reads Claude Code's local
  project settings and its `skillOverrides`, so a skill or plugin turned off in one project shows
  Off there. Drag a plugin or a skill onto a client to add it there for all projects: the client
  lights, or the tip says why it cannot take it. The add waits in preview as a dashed link, and a
  click on it takes it out. A link's × removes a plugin from a client, turns a skill off in Claude
  Code or Codex, or removes Cursor's own copy of a skill; it only adds a row to the preview, and
  the link shows it leaving (with Cursor's faint line, after a Claude Code plugin's removal). "+
  Add" opens "Add a plugin or skill", the same panel as the Gateway's "Add a server": the plugins
  and skills each marketplace offers, a click adds one for all projects to every client that lacks
  it, and a row drags onto one client. A plugin no client has shows on the map as a preview card
  while it waits. The Instructions tab has its own map: the clients, the instruction files each
  one reads, and what Claude Code's CLAUDE.md files pull in; a click opens a file's Details.
  Claude Code's commands and agents are there too, in a group of their own. It only reads. The
  List has the same two tabs, a row per source, plugin, skill, hook, file, command or agent and a
  column per client, and Differences shows only what differs between the clients. "Add missing
  plugins and skills…" works under All projects too, and the add forms say "In preview" while
  their change waits.
- **Library Details:** a click on the Library map opens Details for a plugin, a thing inside it, a
  skill, a hook, a client, a link or a marketplace. From the Library a plugin can be turned off for
  all projects or in this project, and added to another client; a skill can be turned off for all
  projects, in this project or in some projects. "For all projects" only ever changes your own
  settings, never a project's file. Each waits in preview until Apply. A review says when Kitden
  makes a project's local settings file, since git may not ignore it. The Library's map is read
  only while the Library shows, and a read that failed is made again when it opens. Where a
  project's local settings decide, "Use the shared rule…" takes that rule out; Details say
  whether the project's local or shared settings decide. A Codex skill only one project has
  turns off on its own, and a project that already turns a skill off cannot be ticked again. For
  a project in a subfolder of a git repository, Kitden reads and writes the local settings at the
  repository's root, as Claude Code does. "Commands…" on a plugin or a marketplace shows the
  commands you run yourself to update, remove or install it elsewhere, each with Copy. The old
  Details of a Library row, which nothing opened any more, are gone. Under All projects, "Add
  missing plugins and skills…" leaves unticked a copy a client already has in one project, and
  says so. Sibling projects in one repository each read its root's local settings as their own.
- **Details float beside the map:** on Gateway, Library and Changes, Details float over the right
  of the page as in the mockup; the page keeps its width and the map stays wide. Another block's
  Details swap in place through a quiet skeleton.
- **Server panel:** a server's Details on the Gateway list its tools with a switch each and a
  Whole server switch, as in the mockup. "Move out of the gateway…" picks the client that keeps
  the server; its other actions wait under More.
- **Tool panel and several projects:** a tool's Details on the Gateway say its permission and list
  the projects with a rule of their own, with "Show" to switch to one in place. "Turn on|off in
  some projects…" ticks projects in a list (also for a whole server): each tick is its own row in
  the tray, and the map's tool names the projects that wait.
- **Client, gateway, link and outside panels:** a client's Details on the Gateway say what it gets
  through Kitden and what it sets up on its own, with "Connect to the gateway…" or "Disconnect
  from the gateway…"; the gateway's Details list each client with its own button. A click on any
  link opens its own panel; a client's link × disconnects it, and the × on a server a client sets
  up on its own removes that entry. Every action stays, some under More.
- **Add a server:** pick one from a marketplace; a click or a drag previews it in the Kitden
  gateway; Apply adds it, Undo takes it out.
- **Preview tray:** every change, from a switch in Details to a drag on the map, waits in one tray
  at the bottom left. Apply all writes them as one change, all or nothing, and Undo all takes them
  back. "Show changes" opens one row's full review. On the map each change lands in its turn after
  Apply all, and Undo all takes them back the last one first.
- **Library:** one page in place of Load map and Discover. Only the clients on this computer get
  a column, and the action sits in the client's cell: "+ Add", or why there is none.
- **Add skills:** a client that cannot install a plugin takes its skills instead, in one change
  with Undo. It reads plugins from Codex's marketplaces and the ones Cursor installed itself.
  A skill the client already loads, from its folders or another plugin, is left out.
- **Hide a column:** the "−" on a client's column head hides it on the page, and "Show" brings it
  back.
- **Overview:** "Your setup, connected.": one-button cards that leave once their change is
  applied and checked, a small map of your setup that lights a card's path, and a card when
  Kitden cannot read its gateway settings.
- **Changes keep what was asked:** each new change keeps its request (secrets hidden), so it can
  be previewed again later; the Changes page reads one entry per change with its history, and a
  change of several tray rows is named by its first row "and 2 more".
- **Changes timeline:** changes by day (Today, Yesterday, a date), each row with its time, title,
  clients, state and Undo. Details say the project, state, backup, what to do for it to take
  effect, the clients and the history; "See it on the map" opens the item, and "Redo…" on an
  undone change previews it again in the tray, unless a later change already made it again. The
  Undo toast names the change.
- **Quick start:** the page has its data in under a second. Codex's slow plugin list comes in
  the background, and a line shows what is still read.
- **Rescan:** also checks the client versions, so a client updated while the page runs shows
  its new version.
- **Kitden gateway:** on the Gateway page, pick a project and turn a whole MCP server or single
  tools on or off for it, in every client; its folders and worktrees follow it. Local servers
  move in too, and moving a server the gateway holds again updates it, for a new token. Each
  switch waits in the preview tray and has Undo; no deploy, no account.
- **Add scope:** in a project, the Library says an Add puts the item in all your projects.
- **Kitden's own entries:** no cross-client note for them.
- **True words:** the start link, the agents server, where secrets go, and the sign-in check.
- **Gateway page:** says the gateway controls only the servers in it, and a group of more than
  six shows five at a time.
- **Strict mode:** a server can offer only the tools you turned on, for all projects. New tools
  wait as "New · waits". Codex's allowed-tools list moves in as strict.
- **Turned off means refused:** a tool you turn off is refused at once, in open sessions too.
  Folders Kitden does not know follow the All projects switches, and the page says so.
- **Reads and writes:** each tool shows a quiet word, from the server or its name.
  "Turn off every writing tool…" is one change, with the token advice.
- **Calls counted:** a tool's Details say how often it was called and when last ("Calls").
- **Remove a plugin:** "Remove from <client>…" in its Details. Undo installs it again, but not
  its saved options.
- **Remove a skill:** its folder goes to the backup, and Undo puts it back.
- **Remove from the Kitden gateway:** a held server leaves with its switches; open sessions refuse
  its tools at once.
- **Put back:** a held server's entry goes into a client again.
- **Move a server out of the gateway:** its entry goes into one client and leaves the gateway, as
  one change. A Keychain secret is written into that client's file as plain text; the review says
  so. Undo brings both back.
- **Disconnect a client from Kitden:** removes the client's `kitden` entry, so it no longer reaches
  the gateway, and the review says what it loses (the gateway's servers and Kitden's read of the
  setup). Undo puts it back. Adding that entry now reads "Connect … to Kitden".
- **Add an MCP server to another client:** "+ Add" copies the entry; a `${VAR}` reference stays a
  reference where that client reads one.
- **Add into one project:** a skill, or a Claude Code plugin, for that project only.
- **Add missing:** in a project, one change adds what one client loads there and another lacks.
- **Honest Undo:** Undo of a mixed change runs the client's own commands too, and a failed
  Apply says what it could not put back.
- **Versions in the background:** the page reads the clients' versions from a file on disk and
  checks them after it opens, so it never waits for a client to start.
- **Measured start:** a script reports the time to the first usable page and to complete data on a
  large sandbox setup: 0.1 s and 0.2 s on an M4 Max.
- **Try it on a sample:** `kitden demo` opens the page on a sample setup in a temporary folder; it
  runs no client, uses no Keychain and stays offline.
- **Secrets in the Keychain:** a server moved into the Kitden gateway keeps its secrets in your
  macOS Keychain, and a backup or a change record says when it holds a secret.
- **Instructions:** read for `kitden scan` and the MCP tools: CLAUDE.md, AGENTS.md, Cursor rules,
  and Claude Code's commands and agents.
- **Tool counts:** a server in the gateway shows how many tools it has.

### 0.2.0

- **Discover:** search the plugins in the marketplaces already on this computer and add one to
  Claude Code and Codex in one review. Add a marketplace from a folder or a GitHub link.
- **Skills:** copy a skill into a client from Discover, with Undo.
- **Every client the change reaches:** Add and Preview name Cursor when it loads Claude Code's
  plugins and skills.
- **Obot:** register an Obot gateway, see what it holds, connect clients with OAuth, and move
  direct servers into it. "Move all" waits and retries when Obot is busy.
- **MetaMCP:** see what the gateway holds and move direct servers into it with one Apply and one
  Undo.
- **Switch gateways:** move every client to another gateway in one review.
- **Gateway diagram:** a client opens its app, the gateway opens its own page.
- **UX audit fixes:** keyboard focus stays through redraws, every control is at least 24 px,
  success and diff text keep 4.5:1 contrast, a lost Apply or Undo answer is read back, restart
  notes only for changes that happened.
- **Progress you can see:** a busy button shows a spinner in its own place, and Apply counts
  the steps of a long change.
- **New look:** the Kitden house, light and dark Graphite themes, client icons, and calm motion
  that shows what changed.

### 0.1

- One page for Claude Code (with the Claude Desktop Code tab), Codex and Cursor: MCP servers,
  plugins, skills, hooks and marketplaces.
- Things that load twice, each with one fix.
- Turn items on and off with a preview, a backup and Undo.
- Connect clients to a MetaMCP or Obot gateway.
- A read-only "show my setup" MCP server for agents.
- One-line install, a plugin for Claude Code and Codex, and an Add to Cursor link.

## Planned

What is left of the design that followed the two reviews of 2026-10-21 (the reviews, the design
and its plans are in the git tag `dev-notes-2026-11-09`):

- **Logins in one place:** a server you signed in to through a client's own sign-in moves into
  the gateway without that sign-in, so you sign in again on Kitden's page. Kitden's own browser
  sign-in and its Keychain part are done.
- **Linux and Windows.** Linux is done (0.5.0) and checked on Ubuntu; reports from
  other systems are welcome ([#16](https://github.com/KonstantinStarovoytov/kitden/issues/16)). Windows is next ([#17](https://github.com/KonstantinStarovoytov/kitden/issues/17)).
- **A Usage tab** (asked for on 2026-11-05, no design yet): a gateway server's Details already
  show which of its tools are never called. Still open: calls by client or project, how many
  tokens each tool takes, and the same for skills and plugins.

## Proposals, not built

Design proposals in `design/kitden.pen` (the owner's file, not in the repository); nothing here
ships yet.

- **Simpler add flow:** `Simple` frames in Pen Dev keep results and item details together.
  Library owns skills and plugins; Gateway owns MCP servers. Sources are reached from
  the catalog, with a single link field, automatic type detection and inline editing.
  Removing a source keeps installed items and offers Undo. This is a design proposal.

- **Catalog browsing:** Pen Dev screens in `design/kitden.pen` under `Discovery` explore
  visible skill, plugin and MCP catalogs, item details, source add/edit/remove, preview and
  recovery states. Show saved results immediately and refresh sources independently.
  Source removal keeps installed items. These screens are a proposal, not shipped behavior.

## Next

- Find and fix the jump when a Gateway stack first opens ([#15](https://github.com/KonstantinStarovoytov/kitden/issues/15)).
- Two different servers with the same name: a catalog server is refused when a client already
  has another server of that name; hold both under distinct names.
- Copy any command with one click.
- Move the tests that read the old `/api/library` to `/api/library-list`, then remove the old route.
- Details and the add panel: the kind in sentence case and a 24 px × in place of the kind in
  capitals and "Close", as in the mockup.
- Changes Details: the history as one line under the facts, as in the mockup.
- Overview: the setup map's numbers count up (900 ms, at 500 and 560 ms), as in the mockup.
- Client tiles in the light theme: the mockup's are dark, Kitden's follow the theme (owner to
  judge).
- Owner to check in Safari: a map link's look on Tab, the project menu's ring, and the README
  hero's smoke ([phase8-check.md](docs/mockup/phase8-check.md)).

Left for later in the alignment plan's phase notes:

- Gateway map: a long count or tag can still run out of its block; while blocks move, a link's ×
  can jump along it.
- Gateway: the Map | List pill takes a key while another project is read.
- The rail's Overview label gives way with "…" at a three-digit count.
- Add a server: ask each remote server once per tray whether it signs in; read the list once per
  open panel; the narrow drawer from More gives focus back to "+ Add".
- Library: a "has it in <folder>" note in Add missing can be wrong for a plugin a project only
  turns off; in a project, Add missing still lists MCP servers (an "Add missing servers…" on the
  Gateway instead).
- Library, smaller: a refusal can go stale during a drag, a fold outlives a retyped search in the
  List, and the find chip can flash while rows land.
- Overview: one Update… for every old entry, so its card says In preview for an Agents-page row
  too; read the gateway settings and the notes fewer times.
- Changes: Redo… stays hidden while a later verified change has the same request, even if a still
  later change reversed it.
- Code tidy-ups: the narrower project id for local items, the dead `flip` switch option, the
  imports between the Add panel and Details, smaller Library helpers, and old frontend tests
  that print a whole element when they fail.

## Later

- The terminal's own copies of the Claude account's plugins (`~/.claude/plugins/synced`), once
  a real install shows how that folder holds them.
- Skills per project in Codex and Cursor, once their settings can turn one skill off in one
  project (Claude Code has it now).
- A living map with connected comparison and access views, as designed in `design/kitden.pen`;
  prototype and test it before implementation.
- A shared setup for a small team.
- Codex's `omit_skill_descriptions` setting: a list of names only by choice should not read as
  descriptions removed by the limit. Needs its own words on the page.
- Codex's `skill_catalog_deltas` setting: the list comes in parts over the chat (new and changed
  skills only) with one limit for the whole chat, so Kitden would join the parts and count
  again. Once a real log shows it.

