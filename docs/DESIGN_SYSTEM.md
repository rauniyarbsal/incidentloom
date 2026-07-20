# IncidentLoom Design System

IncidentLoom is a professional investigation workspace, not a monitoring dashboard. Its interface prioritizes evidence, chronology, operational context, and human-controlled actions. Visual restraint, dense-but-readable information, and predictable interaction are more important than decoration.

## Principles

1. **Investigation first.** Critical incident context and the path back to source evidence remain obvious.
2. **Hierarchy through tone.** Layered surfaces and whitespace carry structure; borders and color are supporting signals.
3. **State is explicit.** Every status uses text and a semantic tone. Color is never the only differentiator.
4. **Both themes are designed.** Light mode uses a cool neutral canvas and elevated white surfaces. Dark mode uses blue-charcoal layers instead of pure black.
5. **Motion explains change.** Short transitions support dialogs, loading, and expansion. Decorative motion is excluded and reduced-motion preferences are honored.

## Token architecture

Tokens live in `frontend/src/app/globals.css`; Tailwind mappings live in `frontend/tailwind.config.ts`. Components consume semantic names rather than raw colors.

### Surfaces

| Token | Purpose |
| --- | --- |
| `background` | Application canvas |
| `surface` / `card` | Standard content surface |
| `surface-elevated` | Dialogs, menus, and elevated controls |
| `surface-inset` | Filters, secondary regions, and empty states |
| `surface-interactive` | Hover, selected, and interactive backgrounds |

Light mode uses a cool-tinted canvas with white elevated surfaces, restrained shadows, and tonal inset regions. Dark mode uses layered charcoal-blue surfaces with fewer high-contrast divider lines.

### Structure and text

- `border` is used for control boundaries and important separation.
- `border-subtle` is used for surface edges and row dividers.
- `foreground`, `secondary`, and `muted-foreground` form the text hierarchy.
- Muted text must remain readable at normal body sizes; it is not decorative low-contrast text.

### Actions and feedback

`primary`, `primary-hover`, `focus`, `success`, `warning`, `danger`, and `information` each have explicit light and dark values. Feedback colors also have paired surface tokens. `primary-foreground` must be used for text or icons on the accent.

### Shape and depth

- Small radius: compact badges and identifiers.
- Medium radius: controls and buttons.
- Large radius: cards and panels.
- Extra-large radius: reserved for major framing surfaces, not nested content.
- `shadow-surface` separates cards in light mode without heavy borders.
- `shadow-elevated` is reserved for dialogs and overlays.

## Typography

The application uses Inter with feature variants enabled. Shared roles are:

| Role | Class | Usage |
| --- | --- | --- |
| Page eyebrow | `.page-eyebrow` | Product-area context above a title |
| Display heading | `.display-heading` | Overview and flagship incident title |
| Page title | `.page-title` | List, detail, and operations pages |
| Section title | `.section-title` | Major panel headings |
| Body | Tailwind `text-sm` or default body | Primary reading content |
| Compact body | `text-xs` with readable line height | Dense tables and secondary details |
| Metadata | `.metadata` | Timestamps, actors, and supporting facts |
| Identifier | `.identifier` | Incident numbers, UUIDs, slugs, and versions |

Headings use balanced wrapping; body copy uses comfortable line heights and controlled maximum widths. Uppercase is limited to eyebrows, compact state labels, and table headers.

## Layout and spacing

- Content width is capped at 90rem.
- Horizontal gutters use `--page-gutter` and scale from mobile to desktop.
- Major page sections use `--section-gap` or 1.25–2rem spacing.
- Standard card padding is 1.25rem; major content surfaces may use 1.5–2rem.
- Filters stack before their fixed-width desktop columns are introduced.
- Tables are horizontally scrollable only when a compact card treatment would obscure operational data.

Avoid nested cards when a tonal inset region, divider, or whitespace communicates the same hierarchy.

## Status badges

`StatusBadge` is the single state presentation component. It maps domain values to six semantic tones:

- Danger: SEV1, triggered, failed, dead letter.
- Warning: SEV2, acknowledged, pending, queued, deprecated.
- Information: SEV3, investigating, processing, running, indexing, staging.
- Success: mitigated, resolved, completed, indexed, accepted, published, production.
- Neutral: SEV4, closed, draft, archived, retired.
- Accent: non-state classification when product emphasis is useful.

Every badge includes a text label and a restrained dot, so meaning is not conveyed by color alone. New states must be added to the centralized map rather than styled locally.

## Components and interaction states

- `.btn-primary`, `.btn-secondary`, `.btn-ghost`, and `.icon-button` define button hierarchy.
- Inputs, textareas, and selects share hover, focus, disabled, and placeholder behavior.
- `.alert-*` classes pair feedback text with a low-emphasis semantic surface.
- `.empty-state` and `.skeleton` define quiet empty and loading treatments.
- `.modal-backdrop` and `.modal-panel` define restrained dialog transitions and surface elevation.

Interactive elements require default, hover, active, focus-visible, and disabled states. Async actions must expose a loading label or disabled state. Focus rings use the dedicated focus token and must not be removed.

Dialogs trap focus, restore prior focus, close with Escape, and may close from a backdrop click. Icon-only controls require accessible labels and useful titles where discovery matters.

## Theme behavior

The theme follows the operating system until the user explicitly switches it. Theme preference is persisted by `next-themes`. Components must be evaluated in both themes; adding a dark modifier to compensate for a light-only raw color is not an acceptable token strategy.

## Accessibility expectations

- Maintain logical landmarks and one clear page-level heading.
- Support complete keyboard navigation and visible focus.
- Associate form controls with visible labels or explicit accessible names.
- Keep status meaning textual.
- Use semantic alerts/status regions for mutation feedback.
- Preserve deep links and focusable source citations.
- Honor `prefers-reduced-motion` for transitions, shimmer, and scrolling.
- Target WCAG AA contrast for normal text and meaningful controls.

See [VISUAL_REVIEW.md](VISUAL_REVIEW.md) for the release checklist.
