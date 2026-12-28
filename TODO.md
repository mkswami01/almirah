# Almirah: what's next

This project comes first: other people rely on it.

## Make it dependable

- [ ] Regular backup to a second place. Everything is on one disk; today you download the backup by hand.
- [x] Start by itself after the computer restarts, with Docker. (The vault still needs the passphrase.)
- [ ] Make you choose whose document it is when uploading. The form starts on the first person, which put documents under the wrong name.
- [ ] Warn when a title has someone else's name in it, with a button to move it.

## Make it public

- [x] Run by itself, without the second brain.
- [x] Settings on the page: local or hybrid, endpoint, model, token.
- [x] Setting up and signing in by phone.
- [ ] Try both with a real WhatsApp number, and hybrid with a real API key.
- [x] Hybrid with a Claude subscription, by running Claude Code.
- [x] Docker, tested on x64 Linux. Not yet on a Mac or Windows.
- [ ] Try tagging the agent in a real WhatsApp group.
- [x] `CLAUDE.md`, so somebody's Claude can set it up for them.
- [x] A demo with an invented family, without WhatsApp: `demo/`.
- [x] Security review, by Claude. Not yet by an independent expert.
- [x] A README for strangers, screenshots.
- [x] Licence: MIT.
- [ ] Automatic tests on GitHub.
- [x] A fresh history with GitHub's private email address.

## Ideas, not decided

- [ ] Add a document by forwarding it to the agent.
- [ ] Note where the paper original is kept.
- [ ] A printed recovery code, in case the passphrase is lost.
- [ ] One number instead of two: the admin's own, in the groups it is linked to.
