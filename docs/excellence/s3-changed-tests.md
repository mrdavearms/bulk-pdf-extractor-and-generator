# Tests changed in steps S3, S5 and S6

Step S3 changed the words a teacher reads: "Analyze" became "Analyse", and the
"Analyze Template" tab became "Analyse Form". Six existing tests quoted the old
words in a message they expect. In each, only the quoted text was changed, to
the new spelling or tab name. No assertion was added, removed or loosened, and
no test was deleted or skipped. Steps S5 and S6 changed no existing test.

Eight strings in six tests, in two files:

| # | File | Test | Old text | New text |
| --- | --- | --- | --- | --- |
| 1 | `tests/test_s2_inline_messages.py` | `TestAnalyseTab::test_no_pdf_chosen` | `"...then press Analyze Fields."` | `"...then press Analyse Fields."` |
| 2 | `tests/test_s2_inline_messages.py` | `TestAnalyseTab::test_export_before_analysis` | `"...Analyze Fields first."` | `"...Analyse Fields first."` |
| 3 | `tests/test_s2_inline_messages.py` | `TestAnalyseTab::test_save_before_analysis_and_without_a_name` | `"...Analyze Fields first."` | `"...Analyse Fields first."` |
| 4 | `tests/test_s2_inline_messages.py` | `TestAnalyseTab::test_save_before_analysis_and_without_a_name` | `"This template has no name. Press Analyze Fields again and ..."` | `"This template has no name. Press Analyse Fields again and ..."` |
| 5 | `tests/test_s2_inline_messages.py` | `TestLoadingATemplate::test_a_moved_pdf_is_named_without_its_folder` | `"Browse on the Analyze Template tab and press Analyze Fields."` | `"Browse on the Analyse Form tab and press Analyse Fields."` |
| 6 | `tests/test_s2_inline_messages.py` | `TestDialogs::test_template_name_cannot_be_blank` | `"Enter a name for this template, then press Analyze."` | `"Enter a name for this template, then press Analyse."` |
| 7 | `tests/test_saved_files.py` | `TestAppSaveTemplateGuards::test_nothing_is_saved_before_analysis_or_without_a_name` | `'...Analyze Fields first.'` | `'...Analyse Fields first.'` |
| 8 | `tests/test_saved_files.py` | `TestAppSaveTemplateGuards::test_nothing_is_saved_before_analysis_or_without_a_name` | `'This template has no name. Press Analyze Fields again and ...'` | `'This template has no name. Press Analyse Fields again and ...'` |

To check: `git diff fc0cf09 -- tests/test_s2_inline_messages.py tests/test_saved_files.py`
shows these eight lines and nothing else.

## Messages that changed but that no existing test quoted

These were reworded in the same steps. No existing test asserted the old text,
so no test changed; the new tests (`tests/test_s3_home.py`,
`tests/test_s5_keyboard.py`, `tests/test_s6_one_look.py`) cover the new words.

- The Generate button: "Generate PDFs for N Records" is now "Generate N PDFs".
- The strip after a load: "Also read the note under Validation." is now
  "Read the note under Validation.", and fields with no column are said in the
  strip itself ("2 fields have no column and stay blank.") in the info colour.
- The results detail: "Saved to <full path>" is now "Saved in the folder
  <folder name>."; the full path shows when the pointer rests on Open Output
  Folder.
- The Map tab's top banner is gone; its sentences are now in the strip at the
  foot of that tab.
