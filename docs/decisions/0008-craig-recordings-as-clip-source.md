# 0008: Craig recordings are a main clip source, via a separate project
**Date:** 2026-12-11 · **Status:** decided (handoff format still a draft)

Polly's clip library has two main sources:
1. **Live clips:** "Polly, clip that" from Polly's own 60-second buffer.
2. **Recording clips:** the collaborator's existing project processes full Craig bot recordings into short clips. It runs on his PC after a session.

His project **stays in its own repo**. When it finishes, it **uploads clips to Polly automatically** in the agreed handoff format ([../clip-import-format.md](../clip-import-format.md)). Either project can change freely as long as the format holds.

**Why:** his pipeline already works, and Craig already records through Discord's encryption (DAVE), so recording clips don't depend on Polly's own recording working. Separate repos with a written contract are the easiest way for two people, each with their own Claude, to coordinate.
**Note on 0003:** the rolling buffer applies to Polly's own recording. Full sessions recorded with Craig are a separate, deliberate choice by the group.
