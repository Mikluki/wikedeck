# Working rules for wikedeck and the wikis it builds

Each content repository's CLAUDE.md imports this file and adds its own Content rules.

## Names

- **One idea, one name, at every hop.** A name keeps its spelling everywhere it crosses a
  boundary: TOML key, graph.json field, JS property, URL hash key, CSS token, CLI flag. Locals
  are exempt.
- **A name stands on its own.** A word that could mean more than one thing here, or a generic
  one like `data`, `value` or `item`, carries its context every time, locals included. Two
  different things never share a name.
- **No single-letter names**, locals, closures and parameters included.

## Design

- **One engine, here.** The build, the viewer and the checks live only in wikedeck; a content
  repository holds its data/, its CLAUDE.md and a justfile that runs `wikedeck`. A feature found
  while writing content is built here, and every content repository has it at once.
- **Prevent drift by data shape, not by lint.** One fact, one place; derive, don't author
  (mentioned-by, the index, heading anchors are derived). Migration cost is not a reason to keep
  a fact in two places.
- **Minimal UI.** The smallest change, where the confusion happens: a few words in an existing
  control over a new panel or dialog.

## Working

- **Reports go in chat.** Nothing lands in the repo but the deliverable; no proposal, survey or
  worker report files.
- **README once, at the end** of a multi-step change, not at each step.
- **Test at the cost of the change.** While iterating, `just test` here and `just slides-fit <page
  ids touched>` in the content repository; `just test-all` here once before a commit, and whenever
  a change touches the viewer's behaviour broadly.
