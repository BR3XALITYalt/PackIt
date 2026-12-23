# PackIt design direction

Reading this as: a Windows desktop installer builder for small game teams, in a
Material Design 3 light language, with dial ENERGY 1 / RHYTHM 2 / MOTION 1.

The user asked for a Material Design 3 look during the project and for antislop
to run while building. Material Design 3 is the visual direction; the existing
PackIt name, teal brand mark and workflow supply the product identity.

## Dials

- **ENERGY 1**: calm utility. One headline, one main action, no decoration that
  does not carry state or meaning.
- **RHYTHM 2**: the top bar, rail and footer stay constant. Each step changes its
  composition to fit its content: a form with a file summary, a selection list,
  a form with a preview, a short options list, then a review with log and result.
- **MOTION 1**: state changes only (hover, press, focus, selected). There are no
  timed animations, so there is no motion to reduce or pause.

## Decisions and reasons

- **Color**: PackIt teal (`#006A60`, Material 3 primary) keeps the existing
  brand. A single light scheme uses tonal surfaces to separate regions, so no
  borders or shadows are needed. Secondary container marks the current rail step
  and the selected compression row. Error and warning colors appear only for
  real status. The user's brand color belongs to the generated installer and
  preview, not to the wizard chrome.
- **Typography**: the platform UI font (Segoe UI on Windows, Ubuntu or DejaVu on
  Linux) keeps the desktop app native and readable. The existing `Inter` style
  fallback was removed because it had no brand reason. Monospace is limited to
  the build log.
- **Layout**: a compact left navigation rail shows the five steps with icons and
  labels, because the wizard is a linear task with persistent step access. Each
  step sits directly on the surface. There is no outer card, no dark sidebar and
  no nested card stack. A top bar holds project actions; a footer holds "Step N
  of 5" and Back/Next.
- **Components**: buttons are pills (M3 button shape). Filled text fields take
  their height, label, entry and helper positions, padding, top radius and
  indicator widths from the measured font metrics, so they scale with display
  DPI (about 8px radius at 100 percent). Helper text wraps to the field width.
  List rows and panels are tonal surface containers, and swatches are circles.
  Radius varies by component rather than making every element a pill.
- **Icons**: five custom outline icons map one to one to the steps: folder for
  Game, archive box for Compression, picture for Artwork, checklist for
  Shortcuts and install tray for Build. They are drawn with Pillow in `icons.py`
  and use no third-party icon set.
- **Copy**: sentence case, concrete verbs and values. No em dashes, decorative
  arrows, uppercase eyebrows or "RECOMMENDED" capsules. "Recommended" is a plain
  inline label next to Balanced because it is real guidance. Status text names
  the actual tool state.
- **States**: the build log starts with "No build output yet."; build progress
  shows stage, percent, bar and Cancel; success and error use tonal result
  banners with an icon and text. Validation and missing tools show written
  errors, not color alone.
- **Accessibility**: every interactive control takes keyboard focus, has a
  visible teal focus ring, and works with Enter or Space. Focus order follows
  visual order: rail, top bar, page controls, footer. Text and control color
  pairs are checked in `tests/test_theme.py` against WCAG AA.
