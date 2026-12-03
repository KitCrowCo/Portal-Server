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
| A context block | Tessa > Tessa > *The pool: contexts, prompts, skills, assemblies (their texts)* | Standing text put before the AI every turn: here, how projects are run. |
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
4. **What your AI may do here: its mask.** In the same file, under `"masks"`, add one for the AI's own account (the one in Tessa > Tessa > *Who Tessa is* > *Its account*; empty there means `aviary`). Here it is `Tessa`; use yours:
   ```json
   "masks": {"ai:Tessa": {"read": ["*"], "write": ["*"], "how": "propose", "direct": ["tessa/*", "LOG.md", "*/LOG.md"]}}
   ```
   - **read / write:** the files it may see and change; `*` matches any path, folders included.
   - **how "propose":** a change is kept as a proposal you answer on the project's page (*Proposals (N)*: Accept or Decline). "direct" would write at once.
   - **direct:** files it writes at once even so. Here: its own notes and every LOG, so keeping the log never waits on you.
   - Save. *Who sees what*, on the page, now shows it.
   - Widen it as trust grows: putting `"*/PLAN.md"` into direct lets it mark steps done itself. Narrow it the same way.
5. **Let the AI reach projects.** Tessa > Tessa > *Tessa as a user: what she may reach* > *What you share with it* > *Projects*: open (every project whose mask lets it in), or only this one. *Save*.
   - Under *As a portal user* > *The portal's shared files* in the same panel, the space *Shared files* (the portal's data/_common) lets it read this guide and the other information pages (Information/...). Its changes there are proposals too.
6. **Its tools come with its account.** Its stream answers with its own account's reach: nothing to set.
7. **Check.** In its stream: "List the projects you can reach and the files in Projects." It should name your files.
   - It answers without them: step 5, and *Tools (pipelines)* under *As a portal user* in the same panel.
   - It says the project refused it: step 4, the account's name in the mask.

## Part 2. Telling the AI how projects are run here
Your AI needs, every turn, a short standing text: where projects live, what to read first, what it writes and what it proposes. You write it in your words; it is yours to change any time.
1. **Make the text.** Tessa > Tessa > *The pool: contexts, prompts, skills, assemblies (their texts)* > Contexts > *New*: a name (for example "Helping run my projects") and the text. What it needs to say:
   - the project's name and that its project tools reach it;
   - the file to read first (`HOW_WE_WORK.md`) before helping with any project;
   - how files are laid out (a folder per project, PLAN / LOG / GUIDE);
   - what it writes itself (LOG, its notes) and what it proposes (everything else);
   - how to answer "where was I?" and "what next?";
   - to propose a fix when a guide no longer matches what you see.

   The example's version is `data/_tools/aviary/library/context/tessa-projects.json` in the example zip.
2. **Put it before the AI.** Tessa > Tessa > *Who Tessa is* > *What it is made of* > *Its own context blocks* > *System prompt*: pick it from the pool, *Add*; its *order* after her core text. It is then part of Tessa wherever Tessa works, not only in the stream. (A long guide she only needs at times goes under *On hand* instead: she reads it when the work comes up.)
3. **A state to come back to.** Its own blocks are part of the identity: the library keeps the identity as it was before each change (Tessa > Tessa > *All identities and modes* shows its versions). For the stream's own set, the same panel's *Keep these blocks as an assembly (to use whole elsewhere)*, with a name such as `tessa-standard`.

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

## Part 6. Handing a step to a sub-agent
Your AI can give a step that stands on its own to a sub-agent: another run of itself, with only the part of its reach the step needs, which works the step and comes back with a summary and what it proposed. Use it for work with many tool uses (reading and changing code, going through many files), so the main conversation stays short.
1. **Open it, once.** Tessa > Tessa > *Tessa as a user: what she may reach* > *Work it starts (operations)* > *Sub-agents*: open. The numbers there:
   - *most*: how many sub-agents one answer may start (default 3).
   - *rounds*: how many tool rounds each sub-agent may take (default 30). Code work in a large file needs more: 60 to 100.
   - *Save*. *Tasks it starts* in the same part is the other way: a tool started in the background that it checks on later, without waiting.
2. **Give it the files the step needs.** A sub-agent reads and proposes only within what your AI has.
   - Project files: *What you share with it* > *Projects* (Part 1).
   - Code or other folders: make the folder a space, once. Designer > Parts > *Parts pipelines are made of* > *space* > *New*, as JSON: `{"id": "books_code", "name": "Books module code", "root": "./modules/books", "about": "The Books module's code"}` (root: the folder, from the portal's own folder). Then tick it under *What you share with it* > *Your files* and *Save*.
3. **Check.** In its stream: "What may you do? Say whether you can hand work to a sub-agent." It names its grants (my_grants) and says it may delegate.
   - It may not: step 1 was not saved, or the portal still runs code from before Aviary could give sub-agents to an AI working as itself.
4. **Ask for the step.** "Do step <n> of <folder>/PLAN.md with a sub-agent. Give it the task so it stands on its own: what to change, in which files, how to check it. Files: yes; projects: Projects. When it is back, write the LOG line and tell me what it proposed."
   - Your AI writes the task, the sub-agent works, and your AI's answer waits until it is back. Its rounds show under Tessa > Collab > *Its work now: steps, tasks handed on, rounds*.
   - Several independent steps can go at once ("steps 2 and 3, a sub-agent each"), each with different files.
5. **Answer what it proposed.**
   - Changes to a space (code): Tessa > Lab > *Proposed changes* (also Tessa > Agents > *Proposed changes to review*), under the space's name: the difference, then Accept or Decline.
   - Changes to project files: Muninn > the project > *Proposals (N)*.
   - Accept code changes when no answer is running: a portal that restarts when its code changes ends the work under way.
6. **Test it and say so.** Try the change where it shows, and tell your AI what you saw. It writes the LOG line and proposes the step's status.

## Limits as built (December 2026)
- **Moving a project folder:** no tool does it yet, for you or the AI. It is done on the portal's disk (data/_tools/muninn/projects/<project>/), with OVERVIEW.md's folder column changed to match.
- **Masks:** edited as JSON in `_project.json`; there is no form for them yet.
- **Deleting a file:** done on disk; every earlier version stays in the project's .muninn/history.
- **The AI's share:** it reads and changes only what its mask and its reach both allow, and only on behalf of whoever started its turn. A sub-agent has the same limits and only the part of them its task was given.
- **A sub-agent's answer waits:** the conversation's answer is held until every sub-agent it started is back. For work that should go on while you talk, *Tasks it starts* runs a tool in the background instead.
