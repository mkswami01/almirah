<h1><picture><source media="(prefers-color-scheme: dark)" srcset="brand/header-dark.svg"><img src="brand/header-light.svg" alt="Almirah" width="300"></picture></h1>

**Your family's documents, one message away.**

Your family's documents and numbers, encrypted on a computer at home. Phone numbers you add can text the agent on WhatsApp
("dad's aadhaar card", "list", "what's expiring?") and get them straight away. Manage it at `https://<this computer>:8443`.
What's next is in [TODO.md](TODO.md).

Documents are only read by a model at home. You choose who works out what a message asks for: that same model, or a cloud AI, which
gets the message with names and long numbers hidden, and never a document, a title or the answer.

## Start it with Docker

Needs Docker with Compose, about 5 GB of space and 8 GB of memory, on a computer at home that stays on. The package is made for x64 and arm64, but has
only been run on x64 Linux so far.

```bash
docker compose build
docker compose run --rm almirah .venv/bin/python app/get_model.py
ALMIRAH_ADDRESS=192.168.1.20 TZ=Asia/Kolkata docker compose up -d
docker compose logs almirah
```

- The second line fetches the local model (3.3 GB). Skip it if you will use a model you already run: from Docker, this computer is `http://host.docker.internal`.
- `ALMIRAH_ADDRESS` is this computer's address at home. The log shows the page's address and the setup code.
- `TZ` is your time zone. Without it, reminders go by UTC and may come at night. Both can also go in a file named `.env` next to `compose.yaml`.
- It starts again with the computer, but nobody gets a document until you open the vault with your passphrase.
- **Update:** get the new version, then `docker compose build` and `docker compose up -d`. `docker compose down` keeps your documents; `down -v` deletes them.
- Docker opens the page's port to your whole home network, past a firewall like ufw. Never forward it on your router.

## Start it without Docker

Needs Linux, Python 3.10 or newer, Node.js 24 (`~/node` or on the path), `pdftoppm`. On a Mac it works too, except for the included model.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
(cd app/link && npm ci --ignore-scripts --omit=optional)
cp .env.example .env
./run.sh
```

## Set it up

1. Open the page and enter the setup code from the log. Choose a passphrase.
2. Scan the first code with the phone that has the agent's WhatsApp number, which must not be your own.
3. Scan the second code with your own phone and send the message it opens. That makes you the admin.
4. Add yourself, then your family, with their numbers and what they call each other.

- **Signing in:** scan the code on the page with your phone and send the message (`app/door.py`). The passphrase always works too, and only it opens the
  vault after a restart. Text the agent "sign out" to close every open page.
- **Settings:** local or hybrid, the service, API endpoint, model and token, or a local model you already run (`app/settings.py`, `app/services.py`).
  They are encrypted in the vault, and not in backups.
- **Local model:** `~/local-model` holds llama.cpp, `qwen3.5-4b.gguf` and, for reading documents, `pictures/mmproj-F16.gguf`. It runs only while needed.
- **WhatsApp:** it uses [Baileys](https://github.com/WhiskeySockets/Baileys), an unofficial library that WhatsApp doesn't allow, so the number could be banned.
- **Certificate warning:** the page uses its own certificate, so browsers warn the first time.
- **Tests:** `./check.sh`. They use invented families only. Never put a real document, number, name or message in this project.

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

**With your Claude subscription, without an API key:** Almirah runs Claude Code without a screen. Docker includes it; otherwise install it yourself.

1. Sign in once: `docker compose exec almirah claude auth login` (without Docker: `claude auth login`). Open the link it shows, then paste the code back.
2. On the Settings page choose Hybrid, then "Claude, with your subscription". Test it, then save.

Or with a token, for example on a server without a browser: run `claude setup-token` on any computer with Claude Code, put
`CLAUDE_CODE_OAUTH_TOKEN=` and the token in `.env` next to `compose.yaml` (`chmod 600 .env`), and run `docker compose up -d`. It lasts a year,
and Hybrid is then on until you save something else in Settings. Never put a token in GitHub, or on the Settings page.

- With the first way, Almirah never sees the sign-in. Claude Code keeps it, readable, in its own folder: in Docker the `claude` volume. `claude auth logout` ends it. A token in `.env` is given to Claude Code and nothing else.
- Claude Code gets no tools and keeps no conversations.
- A subscription is for your own messages only, so your family's stay on the local model. To change that, put an API key in `.env` (`AGENT_API_KEY`, not in Docker), or choose
  "Claude, with an API key" for everyone.
- Without Docker, `.env` can also have `AGENT_CLAUDE_MODEL`: default `claude-sonnet-5-6`; `off` hides this choice.
- Don't publish a built image: it has Claude Code in it, which is Anthropic's to hand out. Share the `Dockerfile`.

Nothing is sent while the vault is locked, because the names to hide are in it, or for two minutes after it fails to answer.

## The agent is a LangGraph

To change what it does, add or move a node:

- `app/agent.py`, `_build()`: the whole agent (sender, open question, documents, reply).
- `app/desk.py`, `_build()`: the documents (rules, Claude and match, or local model and check, then confirm, list or send).
- `app/graph.py`: what they are made with. Every node is recorded on the Activity page. A new one needs a name in `LABELS` in `activity.py`; `test_activity.py` fails without it.

Nothing goes to LangSmith, LangGraph's cloud service: `graph.py` switches it off and `test_graph.py` fails if anything tries to leave the computer.
