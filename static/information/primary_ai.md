# Your primary AI - one assistant that grows with you
**What you get:** one AI on your Portal Server that is always the same "someone": its own account, one conversation stream that is never wiped, a name you choose, its own core texts, a long-term memory, and (later) adapters trained on how you work. It runs on your own machines.
**Needs first:** Corvid and Aviary installed, at least one machine (Magpie) with a chat model, Kimi working (for memory).
**Skip if:** you only want plain chat - Corvid > Chat is enough.

See also [[Information/getting_started|Getting Started]] and [[Information/projects_with_ai|Projects with your AI]]. Names used here: the AI's face is shipped as Tessa and shows your AI's name everywhere once you name it (before that: *Your AI*); this guide writes **<AI>** for that name. Screens are named Face > View > Panel title, fields by their label.

## How it fits together
Three layers, each set in its own place:

| Layer | What it is | Changes | Where |
|-|-|-|-|
| **Who it is** (identity) | its name, its account, its way of answering, its own core blocks, its memory, its adapters, its own voice | rarely: it is the same someone over time | <AI> > <AI> > *Who <AI> is* |
| **What it may reach** | as a portal user, of its own, what you share with it, work it starts | when you decide to trust it with more or less | <AI> > <AI> > *What <AI> may reach* |
| **How each turn runs** (operations) | context window, requests at once, context memory precision, thinking, draft model, which machine | every turn: decided when it runs, within what you set | <AI> > <AI> > *How it answers now* > *Operations*; *Who answers for it* |

- **Account:** the AI is a user of the portal like a person, trusted by degrees: a user is a user, whoever acts through it. What differs is the medium (tools and text instead of a screen), not the access: every action goes through the same user scope as a person's. One account per identity, its own: its stream, its own space and its reach belong to it. It never gets a person's password, yours least of all; if it should ever log in, it gets a password of its own.
- **Tools are not who it is:** eyes or ears of a model that is not its own are another AI's output it reads; skills are reference guides it may consult; a voice it puts on in one conversation is an imitation, not its own voice.
- **Aviary** (the shipped identity `aviary`, account `aviary`): an AI user for the engine's own work, given the same triggers (placing work, priorities) a person could be given, only as far as you grant them. Not a conversation partner. Your AI is a separate identity with its own account.
- **Stream:** its one conversation. Every device, every day, the same stream. A turn is given today's part of it (Tessa's day); the stream keeps everything.

## 1. Its account
1. Settings > Users and scopes > *Who may do what - people and AI alike* > the row under *Accounts and their sub-users*: its name (for example the name you will give it), a password of its own if it should ever log in (optional), *Make the account*. It starts with no grants, like any new user. An account made in User Management works the same.
2. Anyone besides you who should talk with it: the grant *use* on `ai:<account>` (same panel, *Grants*).

## 2. Who it is
<AI> > <AI> > *Who <AI> is: identity and the modes it can answer in* > *Identities* > **Your AI** > *Open*:
- *Name*, *Who this is*: the face, its views and titles take the name from then on.
- *Its account*: the account from step 1 (a primary user's account is never offered: an AI does not act as its owner). Changing it later starts a new stream for the new account (the old stream file stays in Corvid's data, `streams/stream-<old account>.json`).
- *Its way of answering (a mode)*: leave empty. The face's own pipeline (Chat turn) has its tools, its blocks and its memory.
- *Its own voice*: the name Lyrebird lists for it (clone:<name>, a trained voice); *How its voice is made*: the program, the reference or training, the settings, so it can be made again. Every conversation of it speaks with this voice unless that conversation puts on another; which machine speaks is chosen per conversation.
- *Its long-term memory*: the knowledge group (step 6). A name not made yet is kept; the stream says so above its messages and answers without it until the group exists.
- *LoRAs built for it*: file names, one a line (step 7). Same as memory: a name no machine holds yet is kept and left out.
- *Notes*: why this model, what changed. You will want it later.
- *Save as mine*.

## 3. What it may reach
<AI> > <AI> > *What <AI> may reach: as a portal user, of its own, what you share, and work it starts*. The account shown is its own (fixed by the identity). Each part is *open* (everything, and what is added later, less what you untick) or *closed* (only what you tick). A new account starts closed everywhere.
- **As a portal user:** *The portal's shared files* (spaces in the portal's own stores: Shared files, Made media) and *Tools (pipelines)* it may call.
- **Of its own:** *Its own space*, its notes and drafts, written without asking.
- **What you share with it:** *Your files* (My files, folders of yours made spaces) and *Projects* (Muninn, through each project's mask). It reads them; every change waits for your review unless a project's mask lets it write directly.
- **Work it starts:** *Sub-agents*, *Tasks it starts*. Granted here for now; planned: asked of Aviary instead.
- *Save*.

## 4. Its base model
<AI> > <AI> > *Who answers for it* > the *main* role: a model, or a pool.
- Choose for the long term: memories, adapters and drafts are tied to one model family. Changing family later means retraining adapters.
- Speed matters more than size for talking: about 7 tokens per second is roughly reading speed. A larger model can sit behind it as an agent or sub-task.
- Pictures you attach are read by the *eyes* role (any model that can see) and passed on as text, so the base model does not need vision.
- Several things at once (its stream, a knowledge pass, an agent run) with the same model: put the model in a pool (Settings > Operations > *Resource pools*). The machine works out how many requests fit at once.

## 5. Its core texts (blocks)
<AI> > Collab > *Context blocks: <AI>'s own (in every use) and this stream's*:
- **<AI>'s own** are kept in the identity and placed in every use of it (its stream now; its runs as an agent later). Put who it is and how it works with you here.
- **This conversation's** are added after them: the morning note of a new day lands here, and so does anything only for the stream.
- To add: pick a library text (or *Write a new block*), its level (*system* for the system prompt), and where: *its own* or *this conversation only*. Values for `{{keys}}` in the texts go under *Values for {{keys}} in these blocks*.
- Texts are written and changed in <AI> > <AI> > *Contexts and skills it can be given* (or Kimi > Prompts and contexts > *Prompts, contexts and skills*).

## 6. Long-term memory
1. Kimi > Groups > *Knowledge groups*: make a group (for example the AI's name). Its *chat*, *embedding* and (optional) *vision* models are the group's own: they read what is added, separately from the model that answers you.
2. Identity (step 2) > *Its long-term memory*: the group.
3. Each turn of the stream is now given what the group holds on your latest message, after its standing instructions.
4. Add to the memory: Kimi > Add and sync (files, notes, exports of past chats). Start small; check what it finds (Kimi > Ask) before adding a lot.

## 7. Adapters and the draft model
- **LoRA adapters (applying ready):** put the adapter `.gguf` into the machine's *loras* place (Settings > Machines > *What each machine runs* > where it keeps things), and its name in identity > *LoRAs built for it* (with or without `.gguf`). Every turn uses it where a machine holds it; a machine without it answers without it. It must be trained for the same base model.
- **Training:** the stream itself (`streams/stream-<account>.json` in Corvid's data) holds your conversations in the chat format training uses, and <AI> > <AI> > *What <AI> learns from* gathers examples from it. A training pipeline on your own machines is planned.
- **Draft model (faster answers):** an operations choice, not part of who it is. A small model of the same family (same vocabulary) in the machine's text models, then <AI> > <AI> > *How it answers now* > *Operations* > *Draft model*: its file name. Check the speed in Asio > Now; clear it if answers get slower.

## 8. How each turn runs
<AI> > <AI> > *How it answers now (this stream's values; under Operations: starting points and bounds)* > *Operations*:
- *Context window: at least*: empty lets the machine plan it; a number is the least each request gets (the machine may give more).
- *Requests at once on its server: at most*: empty is as many as fit.
- *Context memory precision: preferred*: the machine may go lower when the window would not fit otherwise.
- *Thinking*, *Reasoning effort*, *What to favour*, *Draft model*.
How much of the stream the page shows (default 200 messages) and how many of today's messages a turn is given (default all, fitted to the window) belong to the window, not to the AI: the face's stream panel, `show_last` and `recall_last` (Designer > Parts > *Parts pipelines are made of* > Faces > Tessa > *Open* > *As JSON*).

## 9. Wake word (its name)
1. On a machine with 12 GB or more of memory: Settings > Machines > *What each machine runs* > install **wake_train**. Its first training fetches about 15 GB of training data (once).
2. Lyrebird's lab > *Train a wake word*: the phrase (two or three syllables or more wake more reliably: "hey <AI>" rather than a single syllable), near-misses that must not wake it (optional), the machine, *Train*. It goes on there if you close the page; hours on a CPU.
3. When it says *done*, the word is on that machine. Lyrebird > *Listen to*: *only after a wake word*, then pick it as the *Wake word model*. For another speech machine, copy the word there (Settings > Models).
4. Find its threshold with the lab's *Wake word scores*: say it a few times, and say other things, and pick a level between.

## Ready check
- [ ] Its own account made; others who may talk with it granted *use*
- [ ] Identity named, its account picked, notes written
- [ ] Its reach set, part by part
- [ ] Base model or pool in *Who answers for it*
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
