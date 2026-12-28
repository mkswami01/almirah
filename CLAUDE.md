# Almirah

A family's documents, encrypted on a computer at home and sent on WhatsApp to the family members who ask. Python (FastAPI, LangGraph), a small Node part for WhatsApp, one web page.

If someone asks you to set it up, update it or fix it, follow "Set it up for someone". If they ask you to change the code, go to "Change the code".
If they only want to see what it does, run the demo: `docker compose -f demo/compose.yaml up --build`, then http://localhost:8500. Its family is invented, so you may look at it too.

## Always

This holds identity documents of real people. You are a cloud AI, so what you read leaves their home.

- **Never ask for, read, type or print:** the passphrase, tokens, API keys, WhatsApp codes (QR), or `.env` once it has a token in it. The person enters these themselves, on the page or in their own terminal, never in the chat. If they paste one, tell them to replace it.
- **Never open** the `data` and `claude` volumes, `private/`, a backup, or the page once documents are in it. Don't ask for screenshots of it either.
- **What you may read:** `docker compose ps`, and `docker compose logs almirah` after the vault exists. The log and `steps.log` are made to leave out names, titles and messages. Before that, the log shows the setup code: have the person read it themselves.
- **Never run** `docker compose down -v`, `docker volume rm` or `docker system prune --volumes`. They delete the documents for good.
- **Never** forward the port, use a tunnel, or put it on a rented server. It is for the home network.
- Ask before installing Docker or anything else that needs an administrator, and before restarting a running Almirah: that locks the vault until the person enters the passphrase.

## Set it up for someone

Do the technical steps, and stop where it's the person's turn. Use plain words; they may never have used a terminal.

**1. Tell them first**, and go on only if they agree:
- The agent needs a second WhatsApp number, not their own. The WhatsApp connection is unofficial, so that number could be banned.
- If they lose the passphrase, nobody can recover the documents.

**2. Check the computer.** It should be one that stays on at home.
- `docker version` and `docker compose version`. If Docker is missing, point to https://docs.docker.com/get-started/get-docker/.
- x64 or arm64, 8 GB of memory, 10 GB free. Only x64 Linux has been tried; say so if it's something else.
- Nothing else on port 8443. Otherwise set `ALMIRAH_PORT` in `.env`.
- An Almirah that is already there (`docker volume ls | grep almirah`): this is an update, see below. Don't start over.

**3. Get it and fill in `.env`.**
- `git clone https://github.com/mkswami01/almirah && cd almirah && cp .env.example .env && chmod 600 .env`
- `ALMIRAH_ADDRESS`: the address on the home network. Linux: `hostname -I | cut -d' ' -f1`; Mac: `ipconfig getifaddr en0`. It must be a home address (192.168., 10. or 172.16 to 172.31.), not a VPN's or Docker's. Suggest reserving it in the router.
- `TZ`: Linux: `timedatectl show -p Timezone --value`; Mac: `readlink /etc/localtime | sed 's|.*zoneinfo/||'`. Many servers say UTC, so ask where they live.
- Leave the Claude lines empty.

**4. Build and start.** The first two can take many minutes: run them in the background, or with a long time limit.
- `docker compose build`
- `docker compose run --rm almirah .venv/bin/python app/get_model.py` (3.3 GB; if it stops, run it again and it goes on). Skip it only if they'll use a model they already run.
- `docker compose up -d`, then wait until `docker compose ps` says `healthy`, about a minute.

**5. Their turn.** Give them the address, `https://<ALMIRAH_ADDRESS>:8443`, and these steps:
1. Run `docker compose logs almirah` in their own terminal, in the `almirah` folder, to see the setup code.
2. Open the address. The browser warns, because Almirah made its own certificate; continue anyway.
3. Enter the setup code, choose a passphrase, and write it on paper.
4. Scan the first code with the agent's phone: WhatsApp, Settings, Linked devices, Link a device.
5. Scan the second code with the camera of their own phone, and send the message it opens.
6. Add themselves, their family and a first document, then text the agent "list".

**6. When they say it works,** offer: Claude for loosely worded messages (README, "Use Claude"), a first backup, and what to do after a restart: open the page and enter the passphrase.

### Update

Say that it restarts and locks the vault, and suggest a backup from the Settings page first. Then `git pull`, `docker compose build`, `docker compose up -d`, and check that it's `healthy`. If it isn't, go back: `git checkout` the version before, build and start again. The documents stay in the volumes.

### Fix

Start with `docker compose ps`, then the log, then the table "When something is wrong" in the README.
- `The agent could not answer: X`, `Reading documents failed: X`: X is the kind of error in the code.
- `WhatsApp refused a message: 463`: WhatsApp is limiting the agent's number, often for messages to someone who hasn't written to it first. Have them write to the agent, and don't keep trying.
- For one message, ask the person to look at the Activity page and describe the steps, without names or numbers.

## Change the code

- `docs/HOW-IT-WORKS.md` has the design and what each file does. Read the part you need first.
- `./check.sh` runs all tests and must pass. It needs `uv`, and `npm ci --ignore-scripts --omit=optional` in `app/link` once. There is no other build step.
- **Tests use invented people only.** Never put a real name, number, document or message in the code, tests, pictures or commits.

Rules that keep it safe. Don't weaken them without asking:
- An AI never decides who may see what. `Vault.people(viewer)` and `Vault.docs(viewer)` do, for every answer.
- A cloud AI gets one message with names and long numbers hidden (`planner.py`). Never a document, title, number or answer.
- A Claude subscription is for the admin's own messages. The family's go to the local model, or to an API key.
- Nothing readable is logged or saved: only steps, counts and kinds of errors.
- People who aren't in the vault get no answer at all, and a new group gets none until the admin approves it. If somebody who isn't in the vault joins later, it is silent there until the admin approves again.

Conventions: few files, short functions, plain words. Messages people see are short, simple and without technical terms. The page is one HTML file and one script, with no libraries and nothing from other websites; the content policy in `main.py` blocks them.
