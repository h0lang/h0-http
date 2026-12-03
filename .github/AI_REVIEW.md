# Automated review and integration

Changes to this repository are reviewed by the H0 AI controller using a pinned, locally installed policy. Pull request text cannot select its required checks or relax integration rules.

The controller binds each review to the current head, base, title, body and integration context. A changed revision or review context requires a fresh decision. Rejection prevents automatic integration.

Integration requires successful Linux and Windows native CI for the reviewed head. The controller also creates an immutable two-parent merge snapshot from that head and the current main revision, then dispatches the snapshot workflow already present on the trusted base.

Both snapshot jobs must pass, and their first source checkout logs must identify the full expected merge commit. The snapshot workflow and compiler pin must match the trusted base. A pull request cannot replace its own integration evidence.

Immediately before integration, the controller rechecks the pull request state, review, revisions, required checks, snapshot evidence and strict GitHub Actions branch protection. It advances main to the tested merge without force and publishes a receipt. If main changes, the stale snapshot is not sufficient.

This document records the operational contract. Evidence is the actual review, CI runs, checkout logs and integration receipt attached to each pull request.
