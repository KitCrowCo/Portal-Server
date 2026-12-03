# Your primary AI - one assistant that grows with you
**What you get:** one AI on your Portal Server that is always the same "someone": its own account, one conversation stream that is never wiped, a name you choose, its own core texts, a long-term memory, and (later) adapters trained on how you work. It runs on your own machines.
**Needs first:** Corvid and Aviary installed, at least one machine (Magpie) with a chat model, Kimi working (for memory).
**Skip if:** you only want plain chat - Corvid > Chat is enough.

See also [[Information/getting_started|Getting Started]] and [[Information/projects_with_ai|Projects with your AI]]. Names used here: the AI's face is shipped as Tessa and shows your AI's name everywhere once you name it (before that: *Your AI*); this guide writes **<AI>** for that name. Screens are named Face > View > Panel title, fields by their label.

## How it fits together
Three layers, each set in its own place:

| Layer | What it is | Changes | Where |
|-|-|-|-|
| **Who it is** (identity) | its name, its account, its own context blocks, the model it thinks with, its memory, its voice, its adapters | rarely: it is the same someone over time | <AI> > <AI> > *Who <AI> is* |
| **The AI as a user** (scope) | what it may reach: as a portal user, of its own, what you share with it, work it starts | when you decide to trust it with more or less | <AI> > <AI> > *<AI> as a user: what she may reach* |
| **How its turns run** (operations) | thinking, effort, context window, requests at once, precision, draft model, an override of its model, who reads pictures for it | every turn: decided when it runs, within what you set | <AI> > <AI> > *How <AI>'s turns run* |
| **This window** (collaboration space) | how many messages you see, how much of today a turn you start is given | yours, per person | <AI> > Collab > *This window* |

- **Account:** the AI is a user of the portal like a person, trusted by degrees: a user is a user, whoever acts through it. What differs is the medium (tools and text instead of a screen), not the access: every action goes through the same user scope as a person's. One account per identity, its own: its stream, its own space and its reach belong to it. It never gets a person's password, yours least of all; if it should ever log in, it gets a password of its own.
- **Tools are not who it is:** eyes or ears of a model that is not its own are another AI's output it reads; skills are reference guides it may consult; a voice it puts on in one conversation is an imitation, not its own voice.
- **Aviary** (the shipped identity `aviary`, account `aviary`): an AI user for the engine's own work, given the same triggers (placing work, priorities) a person could be given, only as far as you grant them. Not a conversation partner. Your AI is a separate identity with its own account.
- **Stream:** its one conversation. Every device, every day, the same stream. A turn is given today's part of it (Tessa's day); the stream keeps everything.

## 1. Its account
1. Settings > Users and scopes > *Who may do what - people and AI alike* > the row under *Accounts and their sub-users*: its name (for example the name you will give it), a password of its own if it should ever log in (optional), *Make the account*. It starts with no grants, like any new user. An account made in User Management works the same.
2. Anyone besides you who should talk with it: the grant *use* on `ai:<account>` (same panel, *Grants*).

## 2. Who it is
<AI> > <AI> > *Who <AI> is*. Every change is saved at once into the identity (as a new version; the earlier stays), by a portal admin.
- **Who it is:** *Name* and *Who this is* (the face takes the name); *Its account* (the account from step 1: only accounts that are not a primary user's are offered; changing it later starts a new stream, and the old stream file stays in Corvid's data, `streams/stream-<old account>.json`); *Notes* (why this model, what changed).
- **What it is made of:**
  - *Its own context blocks: system prompt, opening, on hand* - what it is told in every use of it (step 5).
  - *The model it thinks with (or a pool)* - step 4.
  - *Its long-term memory* - a knowledge group (step 6). A name written before the group exists is kept; the stream says so above its messages until it exists.
  - *Its own voice* - by how it sounds, with filters (sex, language, engine, made here or shipped, machine) and, for a voice made by several engines, which one. Where it is spoken is decided when it speaks.
  - Tuning: *LoRAs built for it* (step 7), *How its voice is made*.
  - Advanced: *A mode in place of its face's own way of answering* - most identities need none.
- *As JSON* at the bottom shows every value of this window; pasting JSON there applies it with the same checks (to keep a set-up, or move it to another portal).

## 3. The AI as a user: what it may reach
<AI> > <AI> > *<AI> as a user: what she may reach*. The account shown is its own (from the identity). Each part is *open* (everything, and what is added later, less what you untick) or *closed* (only what you tick); switching between them ticks everything or nothing at once, and a group of tools has a box of its own. With nothing saved yet: what any user has and its own space are open; what you share and work it starts are closed.
- **As a portal user:** *The portal's shared files* (Shared files, Made media) and *Tools (pipelines)*, grouped *common / ...* (shipped) and *yours / ...* (made or changed here).
- **Of its own:** *Its own space*, its notes and drafts, written without asking.
- **What you share with it:** *Your files* (My files, folders of yours made spaces) and *Projects* (Muninn, through each project's mask - Tuning says where the mask is). It reads them; every change waits for your review unless a project's mask lets it write directly.
- **Work it starts:** *Sub-agents*, *Tasks it starts*.
- *Save*.

## 4. The model it thinks with
<AI> > <AI> > *Who <AI> is* > *The model it thinks with (or a pool)*. A pool of its own (for example named after it, members only on the machine it should run on) keeps the model and where it runs in one place: Settings > Operations > *Resource pools*.
- Choose for the long term: memories, adapters and drafts are tied to one model family. Changing family later means retraining adapters.
- Speed matters more than size for talking: about 7 tokens per second is roughly reading speed. A larger model can sit behind it as an agent or sub-task.
- Pictures: if its model can see, it reads them itself. If not, another model reads them for it - a tool acting in its place, whose reading it passes on (*How <AI>'s turns run* > Tuning > *Pictures read by*; Auto by default).
- One stream can be answered by another model for a while: *How <AI>'s turns run* > Tuning > *This stream answered by* (an override; clear it to go back).

## 5. Its core texts (context blocks)
Everything the model is given besides the conversation is a context block: prompts, skills, reference pieces and assemblies alike. What differs is the group a block is placed in:
- **System prompt:** goes with the model every turn; not part of the conversation. Who it is and how it works with you.
- **Opening (user prompt):** placed with the conversation's first message - a warm-up, a starting template, a specialist's brief.
- **On hand:** named to the model and read whole when it needs it - a skill's reference beside its tool, condensed background (world building, a long guide).

Its own blocks: <AI> > <AI> > *Who <AI> is* > *What it is made of* > *Its own context blocks*. In each group: pick from the pool (the library, grouped by tag) and *Add*, or *Write one here* (kept only there, or tick *also keep it in the pool*). *order* sorts a group; the *group* choice moves a block. *Arranging*: its own values for `{{keys}}`.
The stream's own (after its own; the morning note of a new day lands here): <AI> > Collab > *This stream's context blocks (after <AI>'s own)*; there also *Keep this conversation's blocks as an assembly*.
The pool's texts are written and changed in <AI> > <AI> > *The pool: contexts, prompts, skills, assemblies*.

## 6. Long-term memory
1. Kimi > Groups > *Knowledge groups*: make a group (for example the AI's name). Its *chat*, *embedding* and (optional) *vision* models are the group's own: they read what is added, separately from the model that answers you.
2. <AI> > <AI> > *Who <AI> is* > *Its long-term memory*: the group.
3. Each turn of the stream is now given what the group holds on your latest message, after its system prompt.
4. Add to the memory: Kimi > Add and sync (files, notes, exports of past chats). Start small; check what it finds (Kimi > Ask) before adding a lot.

## 7. Adapters and the draft model
- **LoRA adapters (applying ready):** put the adapter `.gguf` into the machine's *loras* place (Settings > Machines > *What each machine runs* > where it keeps things), and its name in *Who <AI> is* > Tuning > *LoRAs built for it* (with or without `.gguf`). Every turn uses it where a machine holds it; a machine without it answers without it. It must be trained for the same base model.
- **Training:** the stream itself (`streams/stream-<account>.json` in Corvid's data) holds your conversations in the chat format training uses, and <AI> > <AI> > *What <AI> learns from* gathers examples from it. A training pipeline on your own machines is planned.
- **Draft model (faster answers):** an operations choice, not part of who it is. A small model of the same family (same vocabulary) in the machine's text models, then <AI> > <AI> > *How <AI>'s turns run* > Tuning > *Draft model*: its file name. Check the speed in Asio > Now; clear it if answers get slower.

## 8. How its turns run, and this window
<AI> > <AI> > *How <AI>'s turns run* (operations: not who it is; values are starting points and bounds for its stream):
- *Thinking*; *Reasoning effort* (the portal's levels, the same for every model: each model gets its own word for the nearest level its chat template knows); *Context window: at least* (empty: the machine plans it).
- Tuning: *Requests at once on its server: at most*, *Context memory precision: preferred*, *What to favour*, *Draft model*, *This stream answered by*, *Pictures read by*.
- Advanced: every value of the pipeline, and the models by role.
Not set anywhere, by design: how many rounds it may take with tools (it goes on while it judges it is progressing; only a high safety cap stands), and how long a tool result may be (a default length; it reads on with read_more as far as it judges useful).

<AI> > Collab > *This window* (yours, per person): *Messages shown* (200 when empty) and, under Tuning, *Messages of today a turn you start is given* (all, fitted to the model's window, when empty).

## 9. Wake word (its name)
1. On a machine with 12 GB or more of memory: Settings > Machines > *What each machine runs* > install **wake_train**. Its first training fetches about 15 GB of training data (once).
2. Lyrebird's lab > *Train a wake word*: the phrase (two or three syllables or more wake more reliably: "hey <AI>" rather than a single syllable), near-misses that must not wake it (optional), the machine, *Train*. It goes on there if you close the page; hours on a CPU.
3. When it says *done*, the word is on that machine. Lyrebird > *Listen to*: *only after a wake word*, then pick it as the *Wake word model*. For another speech machine, copy the word there (Settings > Models).
4. Find its threshold with the lab's *Wake word scores*: say it a few times, and say other things, and pick a level between.

## Ready check
- [ ] Its own account made; others who may talk with it granted *use*
- [ ] Identity named, its account picked, notes written
- [ ] Its reach set, part by part
- [ ] The model or pool it thinks with, in *Who <AI> is*
- [ ] Its own core blocks placed
- [ ] (optional) memory group made and named in the identity; nothing "left out" above the stream
- [ ] (optional) adapter applied; draft model faster in Asio
- [ ] (optional) its own wake word trained and picked in Lyrebird
- [ ] Talked with it from two devices: same stream on both

<details><summary>More detail</summary>

- A turn is given everything said today, whoever it was said with: the AI decides itself what to share, as a person would. People other than primary users still only *see* their own part of the stream.
- Its own blocks come first, then the conversation's: one block can be at the system level in one and at another level elsewhere.
- A kept prompt or contexts a face or mode still names (the older form) are placed as system blocks before the conversation's own.
- An adapter set in a conversation's own values wins over the identity's.
</details>
