# Agent instructions

Follow [CONTRIBUTING.md](CONTRIBUTING.md). In addition:

- Leave unrelated changes in the working tree untouched.
- Keep changes minimal and consistent with neighboring code.
- Update `src/loafer/.agents/skills/olist-loafer/SKILL.md` whenever a change affects how
  users integrate or use the library, including public APIs, configuration, and
  recommended usage.
- When a change requires users to change their code or settings to keep working, now
  or once a deprecation is removed, such as a removed, reworked or deprecated public
  API or setting, update the upgrade skill in
  `src/loafer/.agents/skills/olist-loafer-upgrade/SKILL.md`, creating it if it does not
  exist yet. Under a section for the release that introduces the change (`Unreleased`
  until it is published), describe how to find the affected code in the user's project
  and how to rewrite it, with before and after examples. Keep the usage skill describing
  only the current behavior.
- Run the focused test file first. Before finishing, run `hatch test --all` and every
  check in CONTRIBUTING.md, and report any failure instead of declaring the work done.
- Before committing, have the `code-reviewer` subagent (`.agents/agents/code-reviewer.md`)
  review the change, and fix or report what it finds.
- Release a new version following `.agents/skills/release/SKILL.md`.
- Prefix commit messages with the emoji for the type of change, e.g.
  `🐛 keep the message when the handler times out`:

  | Emoji | Type |
  |:--|:--|
  | ✨ | feat |
  | 🐛 | fix |
  | 📝 | docs |
  | 🎨 | style |
  | ♻️ | refactor |
  | ⚡ | perf |
  | ✅ | test |
  | 📦 | build |
  | 👷 | ci |
  | 🔧 | chore |
