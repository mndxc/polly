# 0006: Repo and team workflow
**Date:** 2026-12-11 · **Status:** decided (auto-deploy: replaced by 0020)

- Public GitHub repo on the owner's personal account, with the collaborator added. It's public because a free account only enforces branch rules on public repos. Clips, sounds and tokens never go in the repo.
- Branch rule on `main`: pull requests need an approval. The owner approves the collaborator's PRs and may bypass to merge their own.
- Each developer has their own test bot and private test Discord server.
- Merging to `main` auto-deploys the live bot (once milestone 4 exists).
