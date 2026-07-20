# Visual Review Checklist

Run the application with Docker, seed the canonical scenario, and verify the UI only after tests and the production frontend build pass.

```bash
make up
make migrate
make seed
make reindex
make demo-verify
```

Use the seeded `admin@incidentloom.local` account. Repeat role-specific checks with viewer or responder test data when permissions are relevant.

## Viewports

Capture and inspect at these CSS viewport sizes:

| Target | Width × height |
| --- | --- |
| Large desktop | 1440 × 1000 |
| Standard laptop | 1280 × 800 |
| Tablet | 768 × 1024 |
| Narrow mobile | 375 × 812 |

Browser zoom should be 100%. Also inspect at 200% zoom on a desktop viewport for reflow and control reachability.

## Pages

Review each page in both light and dark themes:

- `/login`
- `/` overview
- `/incidents`
- canonical `/incidents/{id}` workspace
- `/services` and one service detail
- `/runbooks` and one runbook detail
- `/search` with keyword results, semantic results, empty state, and fallback warning
- `/operations/outbox`
- `/operations/semantic-index`
- `/health`

## Theme checklist

- Canvas, standard surfaces, elevated surfaces, and inset surfaces are visually distinct.
- Light mode is cool-neutral rather than pure white and has restrained surface depth.
- Dark mode is layered rather than pure black or uniformly flat.
- Primary, secondary, and muted text hierarchy remains readable.
- Borders support structure without surrounding every nested element.
- SEV, lifecycle, async, AI, and indexing badges use the shared system and retain readable contrast.
- Inputs, dialogs, tables, links, menus, cards, alerts, empty states, and skeletons look intentional in both themes.
- No raw or one-off state colors appear.

## Responsive checklist

- The desktop sidebar becomes an accessible drawer below the large breakpoint.
- Navigation, theme switch, search entry, user identity, and logout remain reachable.
- No page produces viewport-level horizontal scrolling.
- Filter controls stack without clipping labels or values.
- Header and lifecycle actions wrap and remain tappable.
- Search input and submit action fit at 375px.
- Incident anchors scroll horizontally without clipping their labels.
- Timeline and evidence metadata wrap without overlapping.
- Dialogs fit within the viewport and their content scrolls internally.
- Operations tables use their intentional horizontal scroll container.

## Interaction and accessibility checklist

- Tab from the browser chrome through every visible control in logical order.
- Confirm the skip link appears on focus and reaches main content.
- Confirm active navigation uses `aria-current` and is not color-only.
- Confirm focus rings are visible in both themes.
- Open each dialog: focus enters it, Tab/Shift+Tab stay inside, Escape closes it, and focus returns to the trigger.
- Confirm icon-only buttons have accessible names.
- Confirm form errors are announced as alerts and mutation success uses status messaging.
- Confirm all controls have hover, active, disabled, and loading behavior where applicable.
- Enable reduced motion and verify scrolling, dialogs, skeletons, and expansion do not animate meaningfully.
- Inspect at 200% zoom and with increased text size.
- Run an automated browser accessibility audit when available, then manually verify headings, landmarks, names, contrast, and keyboard behavior.

## Flagship incident workspace

- Incident number, title, SEV, lifecycle status, impact, and lifecycle actions are visible quickly.
- Sticky section navigation preserves the Investigation, Evidence, Knowledge, and AI Briefing anchors.
- Timeline types are distinguishable through labels and restrained markers.
- Evidence exposes source, timestamp, service, creator, and external-source behavior.
- Runbooks and related incidents remain source-linked.
- AI draft content is visually separate from human-controlled data and retains its caution language.
- Citation controls are visibly interactive and focusable.
- The newest accepted artifact is prominent; older versions remain compact and expandable.

## Screenshot guidance

Use stable canonical seed data and hide browser extensions or unrelated windows. Capture the full viewport, not stitched pages, unless documenting the complete incident workspace. Use PNG at device pixel ratio 1 or 2 and name files consistently:

`{page}-{theme}-{viewport}.png`, for example `incident-workspace-light-1440.png`.

Do not update README screenshots until every item above passes in the same build.
