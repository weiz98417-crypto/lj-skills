## UI Copy & Anti-Microcopy Rules

1. **No redundant explanatory copy**: Do not render helper text, subtitles, captions, or empty-state paragraphs that merely restate what a title, icon, label, or button already communicates.
2. **Apply the Deletion Test**: Before keeping any muted or small text (`<= 13px`), ask: *"If removed, would a user make a mistake or misunderstand the action?"* If no, delete it. Fix unclear UI through better labels, hierarchy, or layout rather than adding explanation text.
3. **Allowed microcopy (keep concise)**:
   - Input format or constraints (e.g., password rules, file size limits)
   - Irreversible action warnings and validation errors
   - Data scope, units, currency, timezone, or update timestamps
4. **Channel Separation (where explanations should go instead)**:
   - **For developers & future agents** (design intent, domain rules, edge cases): Write in component-level JSDoc or TypeScript prop docs — do NOT spam inline JSX comments.
   - **For accessibility & browser-agent semantics**: Use semantic HTML, `aria-label`, `aria-describedby`, or `sr-only` instead of visible helper text.
   - **For optional user context**: Use progressive disclosure (Tooltip / Popover on hover or click), not always-visible text.
5. **No invented copy**: Never fabricate marketing fluff, onboarding hints, or decorative footer notes unless explicitly specified in the spec.
6. **Avoid formulaic numbered packaging labels**: Replace generic numbered buzz-labels with concrete, domain-specific headings; keep numbers only for real specs, thresholds, or counts.
