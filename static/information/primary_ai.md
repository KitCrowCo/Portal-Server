# Your primary AI - one assistant that grows with you
**What you get:** one AI on your Portal Server that is always the same "someone": one conversation stream that is never wiped, a name you choose, a long-term memory, and (later) adapters trained on how you work. Like a personal Jarvis, running on your own machines.
**Needs first:** Corvid and Aviary installed, at least one machine (Magpie) with a chat model, Kimi working (for memory).
**Skip if:** you only want plain chat - Corvid > Chat is enough.

See also [[Information/getting_started|Getting Started]]. Names used here: the face starts as **Tessa** (Corvid > Tessa) and takes your AI's name once you name it (step 2); this guide says Tessa for it. Screens are named Face > View > Panel title, fields by their label.

## How it fits together
- **Account** - the AI is a user of the portal (an AI account). What it may see and do is set like any user's.
- **Identity** - who it is over time: its name, the model it answers with, how it answers (a *mode*), its memory, its adapters, its draft model.
- **Stream** - its one conversation. Every device, every day, the same stream. A turn is given the latest part of it (you choose how much); the stream keeps everything.
- **What it grows with** (each optional, add any time):

| Part | What it does | Ready now? |
|-|-|-|
| Contexts and skills | Standing texts it is always given (who you are, how you like answers) | yes |
| Memory (a knowledge group) | What it keeps between conversations, found again by meaning | yes, through a mode (step 5) |
| Draft model | A small model that guesses ahead so answers come faster | yes (step 6) |
| LoRA adapters | Small trained add-ons to the model: your style, your vocabulary | applying yes; training not yet in the portal (step 7) |
| Wake word | Wakes when you say its name | yes: trained on your own machine (step 8) |

## 1. Its account and reach
1. In the shared `.env`, `AI_USER` names the AI account (empty: `aviary`).
2. Settings > Users and scopes > *What AI may reach (by account)*: what files, tools and projects it may use. Default for the owner's AI: everything a user would reach plus AI-general files; narrow it by tools, skills or folders if you want.
3. Anyone else who should talk with it needs the grant *use* on `ai:<account>` (same screen). People who should not share your AI get their own AI account with their own reach (Athena).

## 2. Name it
Tessa > Tessa > *Who Tessa is: identity and the modes it can answer in* > the identity > *Name* and *Who this is*. The face, its views and its standing words take that name from then on. Write down in *Notes* why you chose its model; you will want that later.

## 3. Its base model
Tessa > Tessa > *Who answers for it* > the *main* role > pin the model.
- Choose for the long term: memories, adapters and drafts are tied to one model family. Changing family later means retraining adapters.
- Speed matters more than size for talking: about 7 tokens per second is roughly reading speed. A larger model can sit behind it as an agent or sub-task.
- Pictures you attach are read by the *eyes* role (any model that can see) and passed on as text, so the base model does not need vision. For the base model to see pictures itself, a model file alone is not enough: it needs its projector file beside it (Settings > Models > the model > *Look for its projector*, then *Fetch*); then Settings > Models lists it with vision.
- Several things at once (its stream, a knowledge pass, an agent run), all with the same model: put the model in a pool (Settings > Operations > Resource pools) and set that member's *requests at once* (start with 4). Each request gets its own share of the context window, so give each the window it needs (a 50 000-token stream and three 16 000-token side tasks is about 100 000 in all). Asio > Now shows every stream's speed: more at once is more work done in total, but each stream is somewhat slower.

## 4. Standing texts
Tessa > Tessa > *Contexts and skills it can be given*: write a context about you (work, how you like answers, what to never do). Then *How it answers now* > *System prompt, part 2: contexts*: tick it.

## 5. Long-term memory
1. Kimi > Groups > make a group, for example `<name>-memory`. Its *chat*, *embedding* and (optional) *vision* models are the group's own: they read what is added, separately from the model that answers you.
2. Corvid > Chat > new conversation > *What answers*: *Chat with knowledge*; *library* role: the memory group; set the values you want (thinking, context window).
3. *Save as a mode* (name it, e.g. `<name> with memory`).
4. Tessa > Tessa > identity > *How it answers*: that mode; *Its long-term memory*: the group.
5. Add to the memory: Kimi > Add and sync (files, notes, exports of past chats). Start small; check what it finds (Kimi > Ask) before adding a lot.

## 6. Draft model (faster answers)
1. Put a small model **of the same family** (same vocabulary; usually the 0.5-2B sibling of the base model) into the machine's text models (Settings > Models: copy one there, or *Download a model file onto a machine*).
2. Identity > *Draft model*: its file name.
3. Every turn of the stream is now drafted. The machine plans memory for both models. A machine that cannot take a draft answers without it.
4. Check it helps: Asio > Now shows the speed while it streams. If the speed drops, the draft guesses badly for your use: clear the field.

## 7. LoRA adapters
**Applying (ready):** put the adapter `.gguf` into the machine's *loras* place (Settings > Machines > *What each machine runs* > where it keeps things), list it in identity > *LoRAs built for it*. Every turn uses it. An adapter must be trained for the same base model.
**Training (not yet in the portal):**
- **Data comes first and is already collecting:** the stream itself (`streams/stream-<account>.json` in Corvid's data) holds your conversations in the chat format training uses. Keep using it.
- Training needs much more memory than answering. On machines without a large graphics card, plan for adapters on small models (up to about 9B) rather than the largest.
- A training pipeline that runs on your own machines is planned; until then, training happens outside the portal and the resulting adapter is applied as above.

## 8. Wake word (its name)
1. On a machine with 12 GB or more of memory: Settings > Machines > *What each machine runs* > install **wake_train**. Its first training fetches about 15 GB of training data (once).
2. Lyrebird's lab > *Train a wake word*: the phrase (two or three syllables or more wake more reliably: "hey tessa" rather than "tess"), near-misses that must not wake it (optional), the machine, *Train*. It goes on there if you close the page; hours on a CPU (fewer *spoken examples* and *training steps* are quicker and less accurate).
3. When it says *done*, the word is on that machine. Lyrebird > *Listen to*: *only after a wake word*, then pick it as the *Wake word model*. For another speech machine, copy the word there (Settings > Models).
4. Find its threshold with the lab's *Wake word scores*: say it a few times, and say other things, and pick a level between.

## Ready check
- [ ] AI account set; its reach checked
- [ ] Identity named; base model pinned; notes written
- [ ] A context about you ticked
- [ ] Memory group made, mode saved, identity uses the mode
- [ ] (optional) draft model set and faster in Asio
- [ ] (optional) adapter applied
- [ ] (optional) its own wake word trained and picked in Lyrebird
- [ ] Talked with it from two devices: same stream on both

<details><summary>More detail</summary>

- The identity's mode wins over the face's own pipeline: what you set in *How it answers now* are the stream's values on top of the mode.
- *Messages of its stream given each turn* (identity): 0 gives all, fitted to the context window. A number gives only the latest that many.
- *With others, recall only what was said with them* (identity): on by default, so a guest never gets your private part of the stream.
- A draft model or adapter set in a conversation's own values wins over the identity's.
</details>
