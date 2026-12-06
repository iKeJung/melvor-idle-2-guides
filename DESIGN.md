---
name: Melvor Idle 2 Route Library
description: A specimen index in deep pine and cool paper.
colors:
  accent: "#d9e58e"
  paper: "#eff1e8"
  field: "#f8f9f3"
  pine: "#142b2b"
  ink: "#172c28"
  muted: "#485b53"
  link: "#285641"
  link-hover: "#13382a"
  line: "#b6c0b4"
  control: "#74877a"
  cover-text: "#f7f5e8"
  cover-muted: "#d6e0d7"
  cover-line: "#657d74"
  focus: "#366845"
  print-paper: "#ffffff"
  combat-attention: "#7d3024"
  combat-highlight: "color-mix(in srgb, #f8f9f3 78%, #d9e58e)"
typography:
  display:
    fontFamily: "Alegreya, Georgia, serif"
    fontSize: "clamp(3.1rem, 7.25vw, 6rem)"
    fontWeight: 500
    lineHeight: 0.98
    letterSpacing: "-0.04em"
  headline:
    fontFamily: "Alegreya, Georgia, serif"
    fontSize: "clamp(2.15rem, 4vw, 3rem)"
    fontWeight: 500
    lineHeight: 1
    letterSpacing: "-0.025em"
  title:
    fontFamily: "Alegreya, Georgia, serif"
    fontSize: "clamp(1.75rem, 2.9vw, 2.25rem)"
    fontWeight: 500
    lineHeight: 1.02
    letterSpacing: "-0.025em"
  body:
    fontFamily: "system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: "system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 650
    lineHeight: 1.55
  guide-display:
    fontFamily: "Alegreya, Georgia, serif"
    fontSize: "clamp(2.65rem, 5.2vw, 4.8rem)"
    fontWeight: 500
    lineHeight: 0.98
    letterSpacing: "-0.04em"
  guide-headline:
    fontFamily: "Alegreya, Georgia, serif"
    fontSize: "clamp(1.95rem, 3.5vw, 2.75rem)"
    fontWeight: 500
    lineHeight: 1.05
    letterSpacing: "-0.025em"
  guide-title:
    fontFamily: "Alegreya, Georgia, serif"
    fontSize: "1.5rem"
    fontWeight: 500
    lineHeight: 1.14
  guide-body:
    fontFamily: "system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.6
  guide-lead:
    fontFamily: "system-ui, sans-serif"
    fontSize: "clamp(1rem, 1.6vw, 1.125rem)"
    fontWeight: 400
    lineHeight: 1.6
  guide-table-text:
    fontFamily: "system-ui, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 400
    lineHeight: 1.6
    fontFeature: '"tnum"'
  guide-formula:
    fontFamily: "ui-monospace, Consolas, monospace"
    fontSize: "0.92rem"
    fontWeight: 400
    lineHeight: 1.65
  combat-run-label:
    fontFamily: "system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 750
    lineHeight: 1.6
rounded:
  control: "0.25rem"
spacing:
  label-gap: "0.375rem"
  control-inset: "0.75rem"
  row-padding: "1.375rem"
  page-gutter: "clamp(1.25rem, 5vw, 4rem)"
components:
  browse-link:
    textColor: "{colors.accent}"
    typography: "{typography.label}"
    height: "2.75rem"
  search-field:
    backgroundColor: "{colors.field}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.control}"
    padding: "0.625rem 0.75rem 0.625rem 2.5rem"
    height: "2.875rem"
  topic-select:
    backgroundColor: "{colors.field}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.control}"
    padding: "0.625rem 0.75rem"
    height: "2.875rem"
  guide-action:
    backgroundColor: "{colors.pine}"
    textColor: "{colors.cover-text}"
    typography: "{typography.label}"
    rounded: "{rounded.control}"
    padding: "0 0.75rem"
    height: "2.75rem"
  guide-action-hover:
    backgroundColor: "{colors.link-hover}"
    textColor: "{colors.cover-text}"
  guide-action-active:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.pine}"
  clear-filters:
    textColor: "{colors.link}"
    typography: "{typography.label}"
    height: "2.75rem"
  guide-entry:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    padding: "1.375rem 0"
  guide-cover:
    backgroundColor: "{colors.pine}"
    textColor: "{colors.cover-text}"
    typography: "{typography.guide-display}"
  guide-contents:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.link}"
    width: "11.5rem"
  guide-table:
    backgroundColor: "{colors.field}"
    textColor: "{colors.ink}"
    typography: "{typography.guide-table-text}"
  session-calculator:
    backgroundColor: "{colors.field}"
    textColor: "{colors.ink}"
    padding: "1rem"
  combat-run:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.ink}"
    typography: "{typography.combat-run-label}"
    rounded: "{rounded.control}"
    height: "2.85rem"
  combat-run-hover:
    backgroundColor: "{colors.pine}"
    textColor: "{colors.cover-text}"
  combat-run-disabled:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.muted}"
  combat-leader:
    backgroundColor: "{colors.combat-highlight}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "0.95rem 1.1rem"
---

# Design System: Melvor Idle 2 Route Library

<!-- impeccable:design-map -->
Name: Melvor Idle 2 Route Library
Colors: primary: accent #d9e58e; neutral: paper #eff1e8; primary: pine #142b2b; neutral: field #f8f9f3; neutral: ink #172c28; neutral: muted #485b53; neutral: link #285641; neutral: link-hover #13382a (+9 more in the sidecar)
Fonts: Alegreya (display, headline, title, guide-display, guide-headline, guide-title); system-ui (body, label, guide-body, guide-lead, guide-table-text, combat-run-label); ui-monospace (guide-formula)
Spacing: label-gap 0.375rem, control-inset 0.75rem, row-padding 1.375rem, page-gutter clamp(1.25rem, 5vw, 4rem)
Radius: control 0.25rem
North Star: "The Specimen Index"
Rules:
- The Focus Rule. Draw a 2px outline with a 4px offset in forest green on paper and citron on pine.
- The Comparison Rule. Use tabular figures for counts, level ranges, update dates and numeric table values.
Map: guides/index.html
Map: .impeccable/surfaces/guides-index-html.md
Map: .impeccable/surfaces/guide-reading-pages.md
Map: tools/character_state/combat-comparison.html
Map: .impeccable/surfaces/tools-character-state-combat-comparison-html.md
Full: .impeccable/design-full.md (read a section when you need its detail)
