# Reproducible domain-specific bilingual segment retrieval and translation memory construction

Research companion for the ElCon-CP paper *A Reproducible Pipeline for Domain-Specific Bilingual Segment Retrieval and Translation Memory Construction*.

The study investigates English–Russian translation memory (TM) construction for digital image-processing software. It uses aligned OPUS releases, deterministic normalization, script and length filtering, term matching, and pair-level deduplication. Three retrieval modes share the same input and filtering rules.

| Mode | Retrieval rule | Unique candidates |
|---|---|---:|
| A0 | Formal filtering only | 141,573 |
| A1 | 58 English glossary expressions | 388 |
| A2 | English expressions plus 72 Russian expressions | 484 |

The bilingual glossary expands the candidate set by 96 pairs (24.7%). The three releases contain 218,991 aligned input pairs. Source releases, checksums, glossary and sampling configuration are frozen in [the manifest](results/manifest.json).

## Reproduce the experiment

1. Open [the Colab notebook](notebooks/ElCon_Image_Processing_TM.ipynb) in Google Colab. Run cells 1–7 to acquire the exact OPUS releases, verify checksums, construct A0–A2, reproduce the 150-pair stratified sample (seed 2027), and export the original candidate TMX.
2. Inspect [sample_annotations.csv](data/sample_annotations.csv), which records the manual annotation, revised AI-assisted annotation and archived ChatGPT pilot. Match entries using the stable pair ID. The labels are binary relevance and alignment, and usability is their conjunction. The three strata contain 50 pairs each.
3. Run `python reproduce_agreement.py` to recompute the agreement and weighted usability. Compare [annotation_metrics.json](results/annotation_metrics.json) for pairwise agreement, Cohen's kappa, stratum counts and weighted mode estimates. The original candidate export has 484 units.

## Reviewed translation memory

The full A2 pool received a conservative AI-assisted screening informed by the sample annotations. All 484 candidates have an operational decision in [candidate_review.csv](data/candidate_review.csv): 189 accept, 186 hold, and 109 reject. Hold includes uncertain context, mistranslation or formatting issues. Blank assessment fields mean that a criterion remains uncertain or was not assessed, while every row has a decision. Acceptance of sampled rows is consistent with criterion-wise majority voting. The judgments are preliminary, not specialist-certified ground truth.

To generate the screened TM locally, extract the original TMX from the notebook's output archive and run Python 3:

```bash
python export_reviewed.py elcon_image_processing_en_ru.tmx data/candidate_review.csv reviewed_image_processing_en_ru.tmx
```

Alternatively, use cell 9 in Colab and upload the original TMX and the CSV of review decisions. To correct a pair manually, preserve its ID, edit the decision and the two criteria, and optionally provide source_override or target_override. An accepted row requires both criteria to equal 1. The exporter checks the ID set, language variants, sizes, exact numbered Qt placeholder correspondence, and duplicate pairs after edits. It retains the original corpus provenance. The source text is regenerated from the original releases rather than redistributed in this repository.

## Evaluation and limitations

The first annotator worked manually, the second with AI assistance, and the AI pilot was produced before the completed human annotation files were returned. Human annotators were not specialists in image processing. The pilot model version and full prompt were not archived. Consequently, agreement with the AI-assisted file is affected by shared AI involvement. One manual source string contained a typo; the agreement sensitivity check excluding it changes kappa by less than 0.012. The original labels remain available by ID. The full-candidate screening is an operational export stage, separate from the article's stratified evaluation.

The original TMX round-trip was successful. On 10 December 2026, Plaia imported 180 of 189 reviewed units (95.2%). The 189 nonempty, distinct bilingual pairs contain 180 distinct English source strings; the application reported duplicate merging or empty-unit skipping. This count is consistent with merging alternative translations of identical source strings, though the handling of target variants remains to be verified by export comparison. See [the import results](results/plaia_import.csv). Retrieval on authentic text remains to be evaluated. Future work will integrate and calibrate an AI verification module against specialist-adjudicated annotations.

## Data provenance

OPUS: J. Tiedemann, “Parallel Data, Tools and Interfaces in OPUS,” LREC 2012, pp. 2214–2218. [Paper](https://aclanthology.org/L12-1246/). Sources: KDE4 v2, MDN Web Docs v2023-09-25 and PHP v1. See [source notices](source_notices/) and the manifest for origin and terms. Original corpus text remains subject to the original source licenses. Public CSVs include identifiers, label decisions and corpus metadata, not the original bilingual texts.

## Repository contents

- `notebooks/` — retrieval, evaluation and reviewed-export workflow
- `data/` — frozen sample labels and candidate decisions
- `results/` — retrieval counts, configuration, metrics and placeholder audit
- `reproduce_agreement.py` — recompute agreement and weighted usability
- `export_reviewed.py` — reproducible export with support for manual corrections
- `source_notices/` — original corpus notices

## Follow-up: genre-aware and document-aware search

The first Plaia test on a scientific article and the initial digiKam manual test returned no observed matches. A follow-up screens additional OPUS releases (see [extended_opus_screen.csv](results/extended_opus_screen.csv)) and adds manually selected pairs from Ubuntu, translatewiki and Wikimedia, as well as the translated PO entries of 12 relevant modules of the GIMP 3.0 user manual. The source snapshots and selected pair IDs are recorded in [expansion_manifest.json](data/expansion_manifest.json). The GIMP entries are structurally filtered and not independently expert-adjudicated. The optional document-aware search ignores glossary hits and uses token n-gram retrieval and a sequence-similarity threshold of 0.75, including conservative sentence splits. Candidate review is required before these pairs enter the TM.

Run notebook step 10, or use:

```bash
python expand_tm.py reviewed_image_processing_en_ru.tmx data/expansion_manifest.json expansion_results --query digiKam_Color_Tools_EN.docx --include-target-review
```

The resulting pilot TM contains 2,006 unique English source strings (179 reviewed baseline, 1,782 direct GIMP PO entries, 45 selected OPUS pairs). One previously accepted baseline pair was removed after discovering an alignment defect. The input document can optionally be supplied for a new search. Edit `document_candidates.csv` with `decision=accept` and any `target_override`, then rerun with `--reviewed-candidates`. The preselected digiKam review is an adaptive retrieval experiment on the same document, so subsequent results must be distinguished from independent held-out evaluation. Disable `--include-target-review` for the generic expansion. `--include-splits` optionally adds heuristic GIMP sentence pairs, requiring further review. Actual Plaia scores and import counts remain to be verified.

GIMP source: [GNOME translation portal](https://l10n.gnome.org/languages/ru/gnome-gimp/doc/), GIMP 3.0 help branch. The corpus texts remain under their original licenses. The repository stores source identifiers, checksums and code only.
