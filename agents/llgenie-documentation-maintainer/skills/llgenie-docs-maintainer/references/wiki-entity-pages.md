# Fleet entity pages: generated lane records in the wiki (issue #6215)

`agent-wiki/entities/<lane>.md` is **generated**. `scripts/wiki_entities.py` renders one page per
profile in `agents/manifest.json` from four local sources: the manifest's rule flags, the lane's own
`SOUL.md` and skill text, the Makefile plus `mk/*.mk` (so only targets that actually exist are
advertised), and the `agent-wiki/` notes that mention the lane. Never hand-edit a page; the gate
byte-compares the committed file against the render.

| Target | Behaviour |
|---|---|
| `make wiki-entity-build` | Write every lane's page into `agent-wiki/entities/` |
| `make wiki-entity-report` | Print the lane census and every defect; **always exits 0** |
| `make check-wiki-entities` | Fail RED on: a lane with no page, a page that does not match the render, a page with fewer than two `[[wikilinks]]` or two sources, a wikilink to a lane that is not in the manifest, a source link to a note that does not exist, or an entity page for something the manifest does not list |
| `make check-fleet-entity-pages` | Fail RED when `docs/ARCHITECTURE.md`'s `## Host lane fleet` roster names a lane without a `../agent-wiki/entities/<lane>.md` pointer |

Both checks run in `ci-unit` immediately after `make check-architecture-census` and are classified
`DEFERRED` in `scripts/issue_bot_gates.py`.

**When a lane's SOUL, rules, hand-offs or make targets change**, run `make wiki-entity-build` in the
same commit batch and commit the regenerated pages — a stale page is a gate failure, not a cosmetic
diff. When you add a lane to `agents/manifest.json`, its page appears on the next build; add the
roster pointer in `docs/ARCHITECTURE.md` in the same change or `check-fleet-entity-pages` reddens.

Related lanes: entity expansion for engines and gates is a separate issue
(https://github.com/asimov-agent/llgenie/issues/6195); the wikilinks these pages create are the
substrate for the graph lane (https://github.com/asimov-agent/llgenie/issues/6186), and the topical
index of the wiki itself is `make wiki-index-build` (issue
https://github.com/asimov-agent/llgenie/issues/6194).
