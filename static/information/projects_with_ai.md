# Running projects with your AI

How to set up, from a fresh portal, a place where you and your AI (Tessa here; any AI account works the same way) keep every project you have as one tree, plan them in small steps, and pick them up again after days away. You build it; the AI learns how it is done by doing it with you. Each part says what to do, where, and why.

**The end point.** One Muninn project that holds:
- the tree of everything you work on;
- how the two of you work;
- each project's plan, log and guide, in its own folder.

Your AI reads all of it and proposes changes; you own it and decide. An example of the end point (bundle 117's `projects-starter.zip`) can be imported as its own project to look at, or read file by file, while you build yours. It is an illustration, not the thing to use.

**The pieces and what each one does:**
| Piece | Where | Does |
|-|-|-|
| A Muninn project | Muninn > *Projects* | Shared files with masks: who reads what, who writes directly, who only proposes. Every change keeps the earlier version. |
| The AI's project tools | the AI's reach | It lists, reads, searches, proposes files, adds rows to tables and sets a row's status. |
| A context block | Tessa > Tessa > *Contexts and skills it can be given* | Standing text put before the AI every turn: here, how projects are run. |
| A Collab project | Tessa > Collab > *What we are working on (projects)* | Points the AI at one project while you work on it. |

## Part 1. The place (once)
1. **Make the project.** Muninn > the *Projects* list on the left > the New project button > a name (for example `Projects`) > *Make it* (no zip). You own it. Nobody else sees anything of it yet.
2. **Its first files.** On the project's page: *Files* > *New file* > a path such as `HOW_WE_WORK.md` or `OVERVIEW.md`, then write in it and Save.
   - Folders come from the path: `home/garden/PLAN.md` makes `home/garden/`.
   - Leave them nearly empty for now: Part 3 fills them with your AI.
3. **The project's states.** Open `_project.json` (*Files*) > Edit, and add the states its tables use:
   ```json
   "statuses": ["next", "doing", "waiting", "parked", "done", "dropped"]
   ```
   - The issue board on the project's page gets one column per state.
   - The AI may set only these.
   - Without the line, the states are open, built, test, proposal, done (made for software issues).
4. **What your AI may do here: its mask.** In the same file, under `"masks"`, add one for the AI's own account (the one in Tessa > Tessa > *Who Tessa is* > the identity > *Its account*; empty there means `aviary`). Here it is `Tessa`; use yours:
   ```json
   "masks": {"ai:Tessa": {"read": ["*"], "write": ["*"], "how": "propose", "direct": ["tessa/*", "LOG.md", "*/LOG.md"]}}
   ```
   - **read / write:** the files it may see and change; `*` matches any path, folders included.
   - **how "propose":** a change is kept as a proposal you answer on the project's page (*Proposals (N)*: Accept or Decline). "direct" would write at once.
   - **direct:** files it writes at once even so. Here: its own notes and every LOG, so keeping the log never waits on you.
   - Save. *Who sees what*, on the page, now shows it.
   - Widen it as trust grows: putting `"*/PLAN.md"` into direct lets it mark steps done itself. Narrow it the same way.
5. **Let the AI reach projects.** Tessa > Tessa > *What Tessa may reach: as a portal user, of its own, what you share, and work it starts* > *What you share with it* > *Projects*: open (every project whose mask lets it in), or only this one. *Save*.
   - Under *As a portal user* > *The portal's shared files* in the same panel, the space *Shared files* (the portal's data/_common) lets it read this guide and the other information pages (Information/...). Its changes there are proposals too.
6. **Its tools come with its account.** Its stream answers with its own account's reach: nothing to set. (*Tools and files: whose reach* under *How it answers now* > Advanced is only for another account, or `none` for plain answers.)
7. **Check.** In its stream: "List the projects you can reach and the files in Projects." It should name your files.
   - It answers without them: step 5, and *Tools (pipelines)* under *As a portal user* in the same panel.
   - It says the project refused it: step 4, the account's name in the mask.

## Part 2. Telling the AI how projects are run here
Your AI needs, every turn, a short standing text: where projects live, what to read first, what it writes and what it proposes. You write it in your words; it is yours to change any time.
1. **Make the text.** Tessa > Tessa > *Contexts and skills it can be given* > Contexts > *New*: a name (for example "Helping run my projects") and the text. What it needs to say:
   - the project's name and that its project tools reach it;
   - the file to read first (`HOW_WE_WORK.md`) before helping with any project;
   - how files are laid out (a folder per project, PLAN / LOG / GUIDE);
   - what it writes itself (LOG, its notes) and what it proposes (everything else);
   - how to answer "where was I?" and "what next?";
   - to propose a fix when a guide no longer matches what you see.

   The example's version is `data/_tools/aviary/library/context/tessa-projects.json` in the example zip.
2. **Put it before the AI.** Tessa > Collab > *Context blocks: Tessa's own (in every use) and this stream's*: add it at the system level, *its own (every use of Tessa)*, after its core text. It is then part of Tessa wherever Tessa works, not only in the stream.
3. **A state to come back to.** Its own blocks are part of the identity: the library keeps the identity as it was before each change (the count shows beside it in Tessa > Tessa > *Who Tessa is*). For the stream's own set, the same panel's *Keep these blocks as an assembly (to use whole elsewhere)*, with a name such as `tessa-standard`.

## Part 3. Building the method with the AI
The method is written together, in a conversation, so it is in your words and the AI has done it once.
1. **HOW_WE_WORK.md.** Tell it how you like to work:
   - how small a step should be;
   - what states things can be in;
   - how you switch between things;
   - what you want when you come back;
   - when something should be dropped.

   Then: "Write this into HOW_WE_WORK.md." It proposes the file. You answer the proposal (Muninn > the project > *Proposals (N)*); ask for changes in words, and its next proposal replaces the last.
2. **OVERVIEW.md.** Tell it your projects in any order, nested or not ("the garden is under home", "the voice is part of Portal Server's audio work").
   - Ask for the tree: one row per project with its folder, status, next step and a date to check whether it still matters.
   - Rows whose first column is an id (`P-01`) and that have a Status column are read as a table its tools can change. Ids are capital letters, a dash, a number, and unique across the whole project.
3. **Templates.** Ask it to propose `templates/PLAN.md` and `templates/LOG.md` from what HOW_WE_WORK.md says. Plans then look alike, which is what lets both of you pick any of them up cold.

## Part 4. A new project, any time
1. **Ask for it.** In its stream: "New project: <name>, under <parent>. It's for <why>; done when <what>. Propose the folder's PLAN.md and LOG.md from the templates, and its row in OVERVIEW.md."
2. **Guides:**
   - If the work needs know-how (how a tool is used, a procedure), ask it to write a `GUIDE.md` in the folder first, from what it can read (the portal's information pages, other projects' guides) and what you tell it.
   - A guide is what the plan's steps lean on; a guide that drifts from the screens gets a proposed fix in the same sitting.
3. **Answer the proposals.**
4. **Optional, a Collab project:** a Collab project with what Tessa is told set to "Muninn project Projects, folder <folder>" puts the project before it while it is loaded. Make it under Tessa > Collab > *What we are working on (projects)* > New project; its ⋯ menu sets the title, the folder and what Tessa is told.

## Part 5. Working a step
1. **Load it:** load the Collab project, or just name the project.
2. **Ask where things are:** "Where was I?" It reads the latest LOG line and offers the next steps.
3. **Set the pace:** one step, a session, or keep going.
4. **Walk it:** it goes one action at a time; you say what you see. Leave whenever you need to: the LOG keeps the place.
5. **After a step:** it writes the LOG line and proposes the step's new status.

## Limits as built (December 2026)
- **Moving a project folder:** no tool does it yet, for you or the AI. It is done on the portal's disk (data/_tools/muninn/projects/<project>/), with OVERVIEW.md's folder column changed to match.
- **Masks:** edited as JSON in `_project.json`; there is no form for them yet.
- **Deleting a file:** done on disk; every earlier version stays in the project's .muninn/history.
- **The AI's share:** it reads and changes only what its mask and its reach both allow, and only on behalf of whoever started its turn.
