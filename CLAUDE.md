See [AGENTS.md](AGENTS.md) for the working contract of this repository.

Note in particular its **Verification discipline** section: every task must be verified
divergently before being reported done — assert the user-visible outcome rather than an
internal flag, check the inverse and boundary cases, ask what else the change touches,
and prefer a real browser (Playwright, `.cjs`) for anything visual.
