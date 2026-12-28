<h1><picture><source media="(prefers-color-scheme: dark)" srcset="brand/header-dark.svg"><img src="brand/header-light.svg" alt="Almirah" width="300"></picture></h1>

**Your family's documents, one message away.**

Mom needs dad's insurance number at the hospital desk. She texts "dad's health insurance" to a WhatsApp number, and gets it in seconds.

Almirah keeps your family's documents encrypted on a computer in your home, and answers your family on WhatsApp. An almirah is the steel cupboard
where Indian families lock their papers.

![The overview: what needs your attention, what was sent, and the status](docs/overview.png)

*Everyone in these pictures is invented.*

## What it does

- **Answers on WhatsApp:** "dad's passport", "mom's aadhaar number", "list", "what's expiring?". In groups too, if you approve the group.
- **Knows who is who:** each person sees only their own families' documents, and can say "dad" or "papa" in their own way.
- **Reminds you before things expire:** a model at home reads the dates from your documents, and you confirm them.
- **Keeps documents at home:** no cloud AI ever gets a document, a title or an answer.
- **Shows you everything:** who got what, and what the agent did with each message.

## Try it first

A demo with an invented family runs on your computer with one command. It uses the real page and rules, but no WhatsApp, no AI and no real documents:

```bash
git clone https://github.com/mkswami01/almirah
cd almirah
docker compose -f demo/compose.yaml up --build
```

Then open http://localhost:8500 and text Almirah as the admin, as mom, or as somebody who isn't in the vault. Nothing is kept: every start is new.
Without Docker, with [uv](https://docs.astral.sh/uv/): `uv run --no-project --python 3.12 --with-requirements requirements.txt demo/demo.py`

![The demo: Meena asks for her husband's health insurance and gets it](docs/demo.png)

![Documents, with search and filters](docs/documents.png)

## Before you start

You need:

- **A computer at home that stays on**, with [Docker](https://docs.docker.com/get-started/get-docker/) and Docker Compose, 8 GB of memory and 10 GB of free space. An old laptop is fine; no graphics card needed.
- **A second WhatsApp number** for the agent, on any phone. It can't be your own number.
- **Your own phone**, on the same Wi-Fi.

Please know this first:

- **WhatsApp doesn't allow it.** Almirah uses [Baileys](https://github.com/WhiskeySockets/Baileys), an unofficial library, so the agent's number could be banned. Don't use a number you can't lose.
- **Answers travel through WhatsApp** and stay on the phones that get them. The agent deletes its own after an hour, but saved copies remain.
- **If you lose the passphrase, the documents are gone.** Nobody can recover it.
- **It is new.** It has run on x64 Linux only; Docker on a Mac, Windows or arm64 hasn't been tried. Its security was reviewed by the AI that helped write it, not by an independent expert: see [what it doesn't protect against](docs/HOW-IT-WORKS.md#what-it-doesnt-protect-against).

## Install it

### With Claude Code

On that computer, open [Claude Code](https://code.claude.com) and say:

> Set up Almirah from https://github.com/mkswami01/almirah on this computer. Follow its CLAUDE.md.

It checks the computer, installs and starts Almirah, and tells you when it's your turn. You enter the passphrase and scan the codes yourself; never paste them in the chat.

### By hand

```bash
git clone https://github.com/mkswami01/almirah
cd almirah
cp .env.example .env
```

In `.env`, fill in `ALMIRAH_ADDRESS` (this computer's address at home, such as `192.168.1.20`) and `TZ` (your time zone, such as `Asia/Kolkata`). Then:

```bash
docker compose build
docker compose run --rm almirah .venv/bin/python app/get_model.py
docker compose up -d
docker compose logs almirah
```

The second line downloads the model that runs at home (3.3 GB). The last one shows the page's address and your setup code.

## Set it up

1. Open the address from the log. Your browser warns about the certificate, because Almirah made its own. Continue anyway.
2. Enter the setup code and choose a passphrase. Write it on paper.
3. With the **agent's phone**, scan the first code: WhatsApp, Settings, Linked devices, Link a device.
4. With **your own phone's camera**, scan the second code and send the message it opens. That makes you the admin.
5. Add yourself, then your family with their numbers, then the first document.

Now text the agent "list". Tell your family its number.

## Living with it

- **After a restart** the vault is locked. Open the page and enter your passphrase; until then nobody gets a document.
- **Signing in:** scan the code on the page with your phone. The passphrase always works too.
- **Groups:** add the agent to a group, and it asks you privately. Reply "approve". People then tag it: "@Almirah dad's passport". Everyone in the group sees the answer. If somebody new joins, it stops there until you approve again.
- **To stop someone:** text the agent "block mom", or use the page.
- **Backup:** download it under Settings and keep it on another device. It opens only with your passphrase.
- **Update:** `git pull`, `docker compose build`, `docker compose up -d`. Your documents stay.
- **Stop:** `docker compose down` keeps your documents. **`docker compose down -v` deletes them for good.**

## Use Claude (optional)

Almirah understands most messages with plain rules, and a model at home helps with the rest. That takes about 20 seconds on a laptop. Claude is
faster and better with loosely worded messages. It gets the message with the names it recognises and long numbers hidden, and nothing else.

**With a Claude subscription.** Only for your own messages; your family's stay at home.

1. Run `docker compose exec almirah claude auth login`, open the link it shows, and paste the code back.
2. On the page: Settings, Hybrid, "Claude, with your subscription". Test it, then save.

Without a browser at hand, run `claude setup-token` on any computer with Claude Code, put the token after `CLAUDE_CODE_OAUTH_TOKEN=` in `.env`,
run `chmod 600 .env`, then `docker compose up -d`. It lasts a year. Never put it on GitHub or on the Settings page.

**With an API key,** from Anthropic or a service that works like OpenAI's: Settings, Hybrid, then the service. This can also answer your family. It has been tried only with made-up services so far.

**With a model you already run,** such as Ollama: Settings, "Use a local model you already run". From Docker, this computer is `http://host.docker.internal`.

## When something is wrong

| What you see | What to do |
| --- | --- |
| The page doesn't open | Use `https://`, not `http://`. Check that the computer's address hasn't changed; reserve it in your router. |
| "The vault is locked" | Almirah restarted. Enter your passphrase. |
| The agent doesn't answer | Look at Overview: is the vault open and the agent connected? The Activity page shows each message. |
| It ignores a person | Their number must be in the vault with the country code, and not blocked. |
| It ignores a group | Approve it under WhatsApp, Groups. Tag the agent, choosing it from the list after "@". |
| Reminders come at night | Set `TZ` in `.env`, then `docker compose up -d`. |
| Anything else | `docker compose logs almirah`. It is made to leave out names, titles and messages. |

## Keep it safe

- Never forward its port on your router. It is for your home network only. Docker opens the port past a firewall such as ufw.
- Don't share a built image: it has Claude Code in it, which is Anthropic's to hand out. Share this repository.
- Anyone who can use this computer as an administrator could read documents while the vault is open.

## Without Docker

For Linux, with Python 3.11 or newer, Node.js 24 and `pdftoppm`. On a Mac it works too, except for the included model.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
(cd app/link && npm ci --ignore-scripts --omit=optional)
cp .env.example .env
./run.sh
```

The model goes in `~/local-model`, with [llama.cpp](https://github.com/ggml-org/llama.cpp) and the files that `app/get_model.py` fetches.

## More

- [How it works](docs/HOW-IT-WORKS.md): what is encrypted, who sees what, what an AI gets, and the code.
- [What's next](TODO.md)

## Licence

[MIT](LICENSE): use it, change it and share it, as long as you keep the copyright notice. It comes without any warranty. The parts it downloads,
such as the model, Baileys and Claude Code, have their own licences and terms.

Almirah isn't connected with WhatsApp, Meta or Anthropic.
