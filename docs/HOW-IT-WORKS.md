# How Almirah works

For people who want to check it or change it. To install it, see the [README](../README.md).

What happens to a message:

1. `app/link/` (Node, Baileys) receives it. Senders who aren't in the vault, and groups that aren't linked, are dropped there.
2. Plain rules (`asking.py`) look for a person and a document. Most messages end here.
3. If the rules aren't sure: a cloud AI, if you chose hybrid (`planner.py`), otherwise the model at home (`finding.py`).
4. `desk.py` checks what this sender may see, then answers. An AI never decides who may see something.

## The vault

- **Files:** `vault.py` (encryption), `asking.py` (matches names and documents with plain rules),
  `finding.py` (the local model, for questions the rules can't work out),
  `desk.py` (answers), `vault_page.py` and `vault.html/js` (the page), all in `app/`. Data is in `private/vault`.
- **Reading documents:** `papers.py` runs a second copy of the local model that can see pictures
  (`~/local-model/pictures/mmproj-F16.gguf`), only while the vault is open and something new is waiting. It takes
  3 to 5 minutes a page and pauses while the agent needs the computer. The owner confirms every result on the page.
- **Expiry dates:** `expiry.py`. Once you confirm a date, the agent reminds you on WhatsApp 30 days before, 7 days before and on the
  day, and for a passport also 180 days before. It also answers "what's expiring?". Reminders wait while the vault is locked.
- **Passphrase:** needed after every restart of the page. It isn't stored and can't be recovered.
- **Who sees what:** each person is in one or more families and sees the documents of everyone they share one with.
  Other people don't show up at all, not even by name. You see everything; your own documents are seen only by the
  families you tick for yourself. The checks are in `Vault.people(viewer)` and `Vault.docs(viewer)`.
- **Groups:** add the agent's number to a WhatsApp group and link that group to a family, on the page under WhatsApp. People tag the agent there
  ("@Almirah dad's passport") or reply to its message. **Everyone in the group sees the answer**, so only that family's documents can be sent there,
  whoever asks, you included. It answers only people in the vault. Messages that don't tag it are dropped (`link/commands.mjs`), and groups you
  haven't linked aren't even decrypted. When someone adds the agent to a new group, it asks you in your own chat: reply "approve" or "ignore". Test: `test_groups.py`.
- **Loose questions** ("dad's hospital policy", mixed Hindi or Telugu) go to the cloud AI, if you chose hybrid. It says what is wanted without
  seeing any name it could hide, title, document or result. One exact match is sent at once; anything less gets "Did you mean...?".
  Otherwise the local model picks (about 20 seconds), and that is always confirmed first.
- **Kind:** the cloud AI asks for, say, "health insurance". The kind is worked out from the title; correct it on the vault page.
- **Chat copies:** the agent deletes its answers after an hour. Copies saved or backed up on a phone remain.
- **Limits:** 20 documents per person per hour. You get a note each time someone else gets a document;
  text the agent "block mom" to stop a number.
- **Backup:** download it from the page. It is encrypted with the same passphrase and can be restored on the
  page when there is no vault.

## Activity: what the agent did with each message

`https://<this computer>:8443/vault#activity`, after opening the vault. Each message shows its steps (rules, cloud AI or local model), how long they took, and the reply. Kept seven days, and "Delete all" clears it.

- `private/vault/activity.bin` is encrypted with the vault's key and isn't in backups. Anything that looks like a document number is hidden before saving. While the vault is locked, only the steps are kept, not the words.
- `private/steps.log` is readable and has only step names, counts and times. It never has names, titles or messages, so it can be shown to someone fixing a problem.
- Code: `app/activity.py`, and the Activity part of `vault.html/js`; test: `test_activity.py`.

## A cloud AI plans (hybrid only)

Written and tested with Claude. Other services get the same instructions, but haven't been tested.

`app/planner.py`. Messages the rules can't settle are sent to the service you chose, one at a time, with names from the vault shown as PERSON_1 and long
numbers as NUMBER_1. Other names, and names in another script than the vault has, aren't hidden. It fills in a form and is never told the result.
The Activity page shows exactly what was sent. Test: `test_planner.py`.

Signing in to a subscription: see [the README](../README.md#use-claude-optional). A token in `.env` is given to Claude Code and nothing else, and Claude Code gets no tools and keeps no conversations.

Nothing is sent while the vault is locked, because the names to hide are in it, or for two minutes after it fails to answer.

## The agent is a LangGraph

To change what it does, add or move a node:

- `app/agent.py`, `_build()`: the whole agent (sender, open question, documents, reply).
- `app/desk.py`, `_build()`: the documents (rules, Claude and match, or local model and check, then confirm, list or send).
- `app/graph.py`: what they are made with. Every node is recorded on the Activity page. A new one needs a name in `LABELS` in `activity.py`; `test_activity.py` fails without it.

Nothing goes to LangSmith, LangGraph's cloud service: `graph.py` switches it off and `test_graph.py` fails if anything tries to leave the computer.

## Data

Everything is in one folder: the `data` volume in Docker, `private/` without it.

- `vault/`: encrypted, except `numbers.json` (who may ask) and `groups.json` (linked groups), which the agent needs while the vault is locked.
- `agent/`: the agent's WhatsApp login. Whoever has it can act as that number.
- `agent.db`: small notes, such as who the admin is.
- `cert.pem`, `key.pem`: the page's own certificate.

## Changing it

- `./check.sh` runs every test. It needs [uv](https://docs.astral.sh/uv/), and `npm ci --ignore-scripts --omit=optional` in `app/link` once.
- After changing `requirements.txt`, make the lock again: `uv pip compile requirements.txt -o requirements.lock --generate-hashes --universal --python-version 3.12 --no-header`
- Downloads in the `Dockerfile` are pinned with checksums. Change the version and both checksums together.
