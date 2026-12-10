# Biological Pathway Failure Modes & Exception Handling Guide (`v5.6.5`)

Structured guide for diagnosing and transparently resolving the 7 core failure and exception modes encountered in real-world biological pathway creation and surgical editing tasks.

## 1. Missing or Corrupt Primary vs. Supplementary Inputs (`blocked` vs. `partial`)

- **Primary input missing or corrupt** (truncated PDF, malformed XML, zero usable source materials): stop immediately, emit **zero fabricated figures**, and run `audit_export.py --mode blocked` with file-level byte/magic diagnostics in `exceptions`.
- **Supplementary table or external asset missing** (e.g., an auxiliary phosphoproteomics `.xlsx` or external vector motif file omitted while primary pathway text/slides exist): draw only source-grounded entities, mark unmeasured entries explicitly as `NA` (`is_na=True`), set `status="partial"`, and log each missing item in `result.json["exceptions"]` distinguishing:
  1. `MISSING_SUPPLEMENTARY_INPUT` (absent material),
  2. `UNDETERMINED_EVIDENCE` (unresolved causal direction or unmeasured PTM), and
  3. `EXPORT_OR_MOTIF_BOUNDARY` (unavailable proprietary font or external motif asset).

## 2. Unresolved Causal Direction (`unspecified`)

- When primary sources report an association, context-dependent link, or unresolved physical proximity without establishing causal direction, render a headless undirected edge (`polarity="unspecified"`, `directness="indirect"` or `"hypothetical"`).
- **Never** invent directional activation arrows or inhibitory T-bars to "complete" an unresolved edge. Record every `unspecified` link in `content_map.uncertainty`, `human_confirmation_items`, and `result.json["exceptions"]`.

## 3. Data-vs.-Diagram & Draft-vs.-Primary Conflicts

- Prioritize primary quantitative tables over narrative drafts for color fills and significance, and primary perturbation assays over draft schematics for edge polarity.
- Mark disputed nodes `conflict=True` so `add_conflict_callout` pairs with on-canvas `†` badges (avoid orphan `†` badges when no node carries `conflict=True`).
- **Never quote superseded erroneous draft wording verbatim on the final canvas** (describe the verified mechanism positively; log the superseded claim only in `edit_record.json` / `exceptions`).

## 4. Same-Name Gene vs. Protein & Cross-Species Homonyms

- Italicize gene symbols (`kind="gene"`, `add_dna_tss`) and keep proteins, complexes, and metabolites upright.
- Respect species-specific casing strictly: Human (`ALL-CAPS`: *`GENE1`* / `GENE1`), Mouse/Rat (`Title-case`: *`Gene1`* / `GENE1`), Zebrafish (`lowercase`: *`gene1`* / `Gene1`), Yeast (`*GENE1*` / `Gene1p`).
- Merge protein synonyms into one canonical node (`Canonical (Alias)` or `sublabel`); distinguish multi-subunit **complexes** (`shape="complex"`, dashed inner frame) from multi-member **protein families** (`shape="family"`, stacked cards).
- Never italicize generic process/pathway phrases (e.g., `autophagy`, `target locus`) as gene symbols.

## 5. High-Density Overcrowding Triage (`<= 35` Core Nodes)

- When dense review papers mention 50–100+ regulators, synthesize a legible modular core backbone (`<= 35` core entity nodes) instead of an unreadable hairball.
- Group peripheral or secondary cascades into concise summary nodes or modular sub-panels, and explicitly record all deferred branches in `result.json["exceptions"]` (`OVERCROWDING_TRIAGE_DEFERRED`) and `content_map.uncertainty`.

## 6. Third-Party `.svg`, Multi-Page `.drawio` & `.pptx` Surgical Preservation

- **Dirty Illustrator/Inkscape SVG:** Preserve XML namespaces, comments, `<style><![CDATA[...]]></style>`, `<use>`, and affine `transform="matrix(...)"`. When patching elements carrying a stylesheet `class="..."`, apply inline `style="..."` overrides (never rely on lower-specificity XML presentation attributes) and synchronize legend scales (`vlim`, units, newly added markers). Always export PNG/PDF through Playwright Chromium (`audit_export.py`) to prevent italic/filter drops.
- **Multi-page `.drawio`:** Target pages explicitly by `<diagram id=...>` or page name/index in `edit_drawio`, inspect all pages (`page_index="all"`), and keep flowchart control-flow arrows distinct from biological T-bar inhibitions.
- **Editable `.pptx`:** Preserve slide layouts, native tables, and speaker notes via `_svg_edit.edit_pptx`; replace unavailable proprietary fonts (e.g., `BioRender Sans`) with cross-platform sans-serif fonts and remove draft banners.

## 7. Runtime Budget, Font & Readability Safeguards (`64 reqs / 900s / 16,384 tokens`)

- Because `16,384` output tokens include reasoning tokens, never rehearse full scripts or coordinate tables in thinking; split heavy Matplotlib chart panels into `work/panel_b.py` + `work/build_figure.py`.
- Keep canvas width compact (`<= 1440 px`) with dynamic font floors (`>= 4.6 pt` at 180 mm print width) and Matplotlib chart text `>= 10 pt` so no panel shrinks to unreadable micro-text.
- Never print raw workspace filenames (`.csv`, `.xlsx`, `.pptx`, `.json`), `endArrow=`, `mxCell`, `case_id`, or internal rubric jargon on the rendered figure canvas.
