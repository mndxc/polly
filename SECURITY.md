# Security

## Reporting a problem

Please don't open a public issue for a security problem. Use **[Report a vulnerability](https://github.com/mndxc/polly/security/advisories/new)**, which only the maintainer can see. Say what you found and how to reproduce it. Leave out real tokens and other people's recordings.

Polly is a hobby project with one maintainer, so there's no guaranteed response time. Only the latest `main` gets fixes.

## If you run Polly

- **The bot token is a password.** It belongs only in `.env`, which Git ignores. If it ever gets out, reset it at once in the Discord Developer Portal (your app → Bot → Reset Token).
- **The `data/` folder is private.** It holds people's voices, names and activity. Git ignores it too.
- Turn off **Public Bot** in the Developer Portal if only you should be able to add your bot to servers.
- Give Polly only the permissions listed in [Running Polly](docs/running-polly.md#2-invite-it).
