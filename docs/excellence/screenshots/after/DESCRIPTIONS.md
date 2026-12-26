# Screenshot check: Bulk PDF Generator, "after" set

96 screenshots in `docs/excellence/screenshots/after/`. A_ is 1000x800, B150_ is text at 150%, C768_ is 1000x648.
Banding from the reduced colours is ignored.

## A: 1000x800 window

**A_01_home_first_run.png**
Home tab on first run: a school name bar, three numbered steps, a sample button and a keyboard hint.
- "Add your school" link sits top right while the school bar is already open below it. Two ways to do the same thing on one screen.
- "No form analysed yet" is shown twice (header and status bar). "Analysed" means nothing to a teacher who has not started.
- The "2 Map Fields" tab is a pale teal with grey text; the other unselected tabs are beige with dark text. It reads as either disabled or highlighted, and nothing says which.
- The lower 40% of the window is empty.
- Step 3 heading and its button carry the same words ("Check and create the PDFs") side by side.

**A_01b_home_school_problem.png**
Same screen after pressing Save with no school name: a red line says to enter the name then Save, or press Not now.
- The message says what to do. The status bar still says "Ready" beside a red error. Minor.
- Same tab colour and duplicate "Add your school" issues as A_01.

**A_02_home_empty.png**
Home tab with the school bar dismissed; step 1 Browse has the focus ring.
- Lower half of the window is empty.
- Status bar: "You can add your school at any time from the top right corner." Fine here, but it stays on every later tab (see A_03 to A_07b).

**A_02b_home_last_time.png**
Home tab offering last time's form and output folder, and saying last time's spreadsheet was not found.
- "Last time's spreadsheet, Year 10 students term 2.xlsx, was not found." It does not say what to do next (press Browse).
- "Use last time's output folder: out" sits under step 3 with no step of its own; a teacher has not been told what an output folder is yet.

**A_03_how_it_works.png**
Help page "How it works" inside the Home tab, with a Back to Home button.
- Says "Nothing is made until you press Generate PDFs", but the Home button is "Check and create the PDFs". Two names for one job.
- "the Validation box" is app jargon.
- Stale status bar message about adding your school.

**A_03b_how_it_works_mid.png**
Help page scrolled to "The tabs" and "Using the keyboard".
- "Export Mapping File", "Field Mapping sheet", "Data Entry sheet": three new terms in one bullet.
- Keyboard section leads with Ctrl on a Mac; the Home tab says Cmd. Tacked-on "On a Mac, use Cmd" is easy to miss.

**A_04_analyse_empty.png**
Analyse Form tab with nothing chosen: file box, template name, saved templates, Analyse Fields button, empty fields table.
- The Template name box ends about 8 px short of the Browse and Load buttons above and below it. Right edges do not line up.
- The fields table is cut off by the bottom bar after its header row. Only a sliver shows.
- A thick dark bar runs down the right side of the table, next to the page scrollbar. Two scrollbars side by side, one much heavier than the other.
- "Template name", "Saved templates", "Export Mapping File (.xlsx)": a teacher is not told what a template or a mapping file is.
- Load, Export Mapping File, Save Template and Go to Generate PDFs all look pressable with nothing loaded.
- "No form has been analysed yet" (panel), "No form analysed yet" (header) and again (status bar): said three times.
- Status bar still talks about adding your school.

**A_05_map_empty.png**
Map Fields tab with nothing loaded.
- The same sentence ("The form's fields will be listed here. Start on the Analyse Form tab...") appears twice, in the panel and in the bottom banner.
- Large empty panel.
- Button labels "Auto-Map All" and "Clear All Mappings" use "map"; the heading says "Match fields to columns". Two words for one idea.

**A_06_generate_empty.png**
Generate PDFs tab with nothing loaded: three file boxes, Load & Preview Data, a combined-PDF tick box and a greyed Generate PDFs button.
- "Validation" heading is cut off by the bottom bar; its content is hidden until you scroll.
- "Load a saved template..." is the first control on the tab, before the files. A new teacher has no template.
- Disabled Generate PDFs button is pale teal on pale teal; the label is low contrast.

**A_07_about.png**
About tab: logo, one-line description, developer name, email and GitHub link in a centred card.
- Card is cut off at the bottom; Check for Updates is out of sight until you scroll.
- "Principal-developed" is said twice within four lines.
- Stale status bar message about adding your school.

**A_07b_about_bottom.png**
About tab scrolled down: disclaimer, version line and Check for Updates.
- Version line reads "dev · dev · local build". "dev" twice. (May only be the development build.)
- A small mark sits inside the GitHub link text between "mrdave" and "arms".

**A_07c_home_focus_ring.png**
Home tab, named as a focus ring shot.
- I cannot see a focus ring on any control. In A_02 the Browse button has a clear double outline; here nothing does. Either focus is on a tab with no visible ring, or the shot missed it.

**A_08_home_sample.png**
Home tab after pressing "Try it with a sample form": both files chosen, step 3 says Ready, and its button is now the one filled button.
- "Template: Sample Form" in the header. "Template" is not explained.
- "Add your school" link is still the top-right item though the banner says it is optional.
- Otherwise no defect seen.

**A_09_generate_sample_loaded.png**
Generate PDFs tab with the sample loaded: "5 rows ready" banner and a filled "Generate 5 PDFs" button.
- "Review field types" is jargon.
- The row list and Validation section are below the fold; the banner is the only sign the rows were checked.
- Long file paths are shown in full with the start cut off. The file name is visible, which is the part that matters.

**A_10_generate_sample_results.png**
Generate PDFs tab after the run: "5 PDFs created", Open summary, Open Output Folder and a results box.
- The results panel slices through the Output folder row of the files section above it. Half a text box and half a Browse button show above the line.
- "Open summary" is sentence case; "Open Output Folder" is title case, side by side.
- "All records generated cleanly." Elsewhere they are "rows" or "students". "Records" is a third word.
- "Generate 5 PDFs" is still the one filled button after the job is done. The obvious next step (open the folder) is an outline button.
- Results box is mostly blank with a heavy dark bar down its right side.

**A_11_analyse_sample.png**
Analyse Form tab after the sample was analysed: 6 fields found, Save Template is filled.
- The bottom banner still says "Choose a PDF form, then press Analyse Fields." The form is chosen and analysed. The banner contradicts the screen.
- Only one table row fits above the bottom bar. Six fields are found; five are hidden.
- "Combed: 1" and "Total Fields: 6 | Pages: 1 |" use jargon and pipe characters.
- Status bar says "Finished: every PDF was created" on a tab that has nothing to do with it.
- Template name box still ends short of the buttons.

**A_12_map_sample.png**
Map Fields tab with all six sample fields matched to columns.
- Status bar still says "Finished: every PDF was created".
- "by name" in the Note column is terse; it means "the names matched".
- Otherwise no defect seen.

**A_13_analyse_error.png**
Analyse Form tab after a PDF path that does not exist: a red banner says the form could not be found and to choose it with Browse.
- The old form's results stay on screen: "Template: Sample Form | Total Fields: 6" and its rows. They belong to a different file from the one in the PDF form box.
- The table header row turns pink. It looks like the table itself is in error.
- Status bar says "Finished: every PDF was created" in green under a red error. The two say opposite things.
- Header still says "Template: Sample Form".

**A_14b_analyse_selected.png**
Analyse Form tab after analysing the real VCAA form: 29 fields found, green banner, Save Template filled.
- The template name is shown as "Evidence Application Sample Pdf From Vcaa". "PDF" and "VCAA" have been turned into "Pdf" and "Vcaa". Shown in three places.
- "Text-Combed" and "(10 combed)": jargon.
- One table row is visible out of 29. The banner says "Check them below" but below is one row.
- The file name says a row is selected; no selected row can be seen.

**A_15_reading.png**
Generate PDFs tab while a spreadsheet is being read: banner "Reading students.xlsx...", buttons greyed.
- The greyed button says "Generate 5 PDFs". Five is the count from the earlier sample, not from the file being read.
- "Validation" heading cut off by the bottom bar.

**A_16_clean_top.png**
Generate PDFs tab with the VCAA form and a nine-row spreadsheet loaded: banner "9 rows ready. 1 field has no column and stays blank." and a filled "Generate 9 PDFs".
- Status bar "Loaded 9 rows from students.xlsx" is in orange-brown, a warning colour, for a plain success message.
- "Validation" heading cut off by the bottom bar.
- Header shows "Pdf From Vcaa".

**A_16b_clean_mid.png**
Same tab scrolled to Validation: "9 rows ready", a note that the Signature field has no column, Select All / Deselect All, and the top of the row list.
- The first row of the list is sliced in half by the bottom bar. Half-height text shows above the line.
- Status bar still in warning colour.
- The row list gets about 50 px of height. The Validation box above it holds four lines and a lot of blank space.
- Heavy dark bars down the right of both the Validation box and the row list.

**A_16c_clean_bottom.png**
Same tab scrolled to the row list: every row says "Missing: First name" in orange, under a banner saying 9 rows are ready.
- Known stale image: rows say "Missing: First name" while the banner says they are ready. Already fixed in the code, noted once here.
- "9 have a blank identifier, shown as Missing." "Identifier" is not a teacher's word.
- The Row column runs 2 to 10 while the text says 9 rows. Nothing explains that the number is the spreadsheet row.
- The list box has a large empty area below the last row while the rows above were squeezed in A_16b.

**A_17b_map_automap.png**
Map Fields tab for the VCAA form: 28 of 29 fields matched, orange banner asking for a column for the last one.
- "Choose a column for the other 1, or leave them blank on the PDF." "The other 1 ... them" is clumsy.
- The one unmatched field is not on screen. It is somewhere in 29 rows and the teacher must scroll to find it. Unmatched fields are not listed first and not named in the banner.
- Six rows show. There is about 40 px of dead space between the panel and the bottom bar.
- Status bar in warning colour.

**A_17c_map_long_field.png**
Map Fields tab with one very long field name.
- The long name is shortened to "Student_Declar...n_Year_Eleven" and still runs under the dropdown; the last letter is clipped.
- The banner is now teal and reads "1 field has no column and will be left blank on the PDF." A_17b shows the same fact in orange with different words. Same state, two colours, two wordings.

**A_17d_analyse_long_field.png**
Analyse Form tab with the same long field name in the fields table.
- The field name runs straight into the next column: "Student_Declaration_Of_Previous_SpeciaText-Combed". No gap, no ellipsis.
- Status bar shows "Loaded 9 rows from students.xlsx" in warning colour on the Analyse tab.
- One row visible out of 29.

**A_18_problems_top.png**
Generate PDFs tab with a 209-row spreadsheet that has faults: red two-line banner, red status bar, filled "Generate 209 PDFs".
- The banner says 204 rows are ready; the button says "Generate 209 PDFs". The five faulty rows are included by default.
- Status bar "Loaded 209 rows from problem data.xlsx" is red. Loading worked; red says it failed.
- "Validation" heading is half cut by the bottom bar.
- The red banner takes two lines and pushes the scroll area smaller.

**A_18b_problems_mid.png**
Same tab scrolled to Validation: the faults listed in red, then Select All / Deselect All and the row list header.
- The Validation box shows six lines and stops at "• Row 3: Missing surname". The rest is hidden inside a small box that scrolls inside a page that scrolls.
- "3 record(s) have missing critical fields:" Jargon, "record(s)", and a different name for what the banner calls "something to check".
- Everything is red, both the two real problems and the three things to check. Nothing tells them apart.
- The same red summary appears twice on screen (Validation box and bottom banner).
- Table header row is tinted pink.
- The row list shows only its header above the bottom bar.

**A_18c_problems_bottom.png**
Same tab scrolled to the row list: ready rows in black, faulty rows in red.
- A long surname runs straight into the first name: "XXXXXXXXXXXXXXXXXXXXXXXXMinim". No gap.
- "Problem: see Validation" sends the teacher to a box that is scrolled off the top of the screen.
- "Missing: surname" rows are orange-red and "Problem" rows are dark red. The two are hard to tell apart and colour is the only difference.
- "3 have a blank identifier, shown as Missing." Jargon.
- The top row is sliced by the edge of the scroll area.

**A_19_generate_anyway.png**
Same list after pressing Generate with faulty rows: a red bar asks "Generate anyway?" with Generate anyway and Go back buttons.
- Three buttons now offer to generate or not: "Generate anyway", "Go back" and the filled "Generate 209 PDFs" still sitting below. The filled one is the loudest and it is not the one to press.
- "Go back" does not say where to. "Fix the rows first" would say it.
- The question mentions the 2 problem rows but not the 3 rows with a missing surname.

**A_20_mid_batch.png**
Generate PDFs tab part way through a run: "Creating PDFs: 21 of 209", a progress bar, a red-outlined Cancel button and the name of the last file made.
- The file name is "Fixture011_Testy_Evidence Application Sample Pdf From Vcaa School 2026.pdf". The mangled "Pdf From Vcaa" goes into every file name, and the word "School" stands in for a school name that was never entered.
- "[21/209] Created:" repeats the count already in the banner one line above, in a programmer's bracket style.
- The greyed tick box sits hard under the file name line with no gap.
- A small stray mark sits at the right end of the progress bar.

**A_21_cancelled.png**
Same tab after pressing Cancel: orange bar "Stopped. 24 of 209 PDFs created. 5 to check.", Open summary, Open Output Folder and a results box.
- The last line of the results box is cut off at the right edge: "...is too long (37". It does not wrap.
- "These files WERE created" shouts in capitals.
- The results box shows five lines; the rest needs scrolling inside a small box.
- "Generate 209 PDFs" is filled again. Pressing it would remake the 24 already made. Nothing offers "carry on from row 25".
- "Open Output Folder" is grey-filled and "Open summary" is white. They look like different kinds of button.
- The panel slices through row 10 of the list above it.
- "5 to check" does not say five what.

**A_23_none_selected.png**
Same tab with every row deselected: orange bar says no rows are selected and how to select them; the Generate button is greyed and says "(no rows selected)".
- The results text and the Open summary / Open Output Folder buttons from the earlier stopped run are still on screen under the new message. Two unrelated things share one panel.
- The message says "press Select All". Select All is scrolled off the top of the screen.
- The Include column is blank for deselected rows. A blank does not say "No".
- Status bar still says "Stopped: 24 of 209 PDFs created".

**A_24_bad_file.png**
Same tab after loading a file that is not a real workbook: red bar explains and says to re-save it from Excel.
- The message is clear and says what to do. It starts with a lower-case file name ("not a workbook.xlsx could not be loaded"), which reads oddly; quote marks around the name would fix it.
- "The rows loaded earlier are still listed", yet the button says "no rows selected" and the Include column is blank. The old rows are listed but cannot be used without reselecting.
- Otherwise no defect seen.

**A_25_long_name.png**
Same tab with a long spreadsheet file name loaded: nine ready rows, teal two-line banner.
- The file name is shortened in the middle ("file n…mester two"). Readable.
- Status bar "Loaded 9 rows from..." is grey here. In A_16 the same kind of message is orange. Same event, two colours.
- The list box has a large empty area under nine rows.

**A_26_home_long_name.png**
Home tab with the VCAA form and the long-named spreadsheet chosen.
- The teal banner says "The sample form and its 5 students are loaded. They are invented, not real people." The files chosen are not the sample. The banner is left over and is false. A teacher could believe real students are invented, or the reverse.
- Otherwise no defect seen.

**A_dlg_field_types.png**
"Review field types" window over the Analyse tab: one row per field with Kind of field, Filled as and Boxes.
- The window has no border or shadow and is the same colour as the app behind it. Bits of the main window poke out on both sides ("Bu", "Choos", "PDFs"). It is hard to see where the window ends.
- The last visible row ("Date implemented 1") is sliced by the bottom of the list.
- "Text-Combed" is explained in one line at the top but is still a made-up word.
- Long field names are shortened in the middle ("how has each of t... issues impacted").
- "Skip: keep these types" and "Apply" do not say how they differ if nothing was changed.

**A_dlg_school.png**
"School details" window over the About tab: school name, year, Cancel and Save.
- Same borderless window problem. It merges with the About card behind it and looks like part of the page.
- Otherwise no defect seen.

**A_dlg_sheet_picker.png**
"Choose a sheet" window over the row list.
- Same borderless window problem; list rows show through at both sides.
- Otherwise no defect seen.

**A_dlg_template_name.png**
"Name this template" window over the Analyse tab, with a suggested name.
- The filled button says "Analyse". The window asks for a name, so a teacher expects "Save" or "OK". It is not clear that pressing it starts the analysis.
- The suggested name is "Evidence Application Sample Pdf From Vcaa".
- Same borderless window problem.

## B150: text at 150%

**B150_01_home_first_run.png**
Home tab on first run with large text: school bar, three steps, sample button.
- The app icon beside the title did not grow with the text. It is now tiny next to a very large title.
- The keyboard hint line is pushed off the bottom; a scrollbar appears on the Home tab.
- In steps 2 and 3 the bold "Not chosen yet." sits between the two lines of the wrapped hint, lined up with neither.
- The sample button row touches the bottom edge of the panel with no margin.
- All three step buttons are still visible.

**B150_02_home_empty.png**
Home tab, school bar dismissed, large text.
- Same misaligned bold label beside wrapped text in steps 2 and 3. Step 1 is on one line, so the three steps do not match.
- Tiny app icon.
- Otherwise no defect seen.

**B150_02b_home_last_time.png**
Home tab with last time's files offered, large text.
- Keyboard hint pushed off screen; the sample row touches the bottom edge.
- "was not found" line gives no next step (same as A_02b).
- Main buttons all visible.

**B150_03_how_it_works.png**
Help page at large text.
- No defect seen beyond the wording points in A_03. The last visible line is cut by the box edge, which is normal for a scrolling page.

**B150_04_analyse_empty.png**
Analyse Form tab, nothing chosen, large text.
- The fields table is gone from view. Only the heading "Fields found on the form" shows above the bottom bar.
- Template name box still ends short of the buttons.
- Analyse Fields button is visible.

**B150_05_map_empty.png**
Map Fields tab, nothing loaded, large text.
- The duplicated sentence now takes four lines of the screen between its two copies.
- Greyed buttons are pale on pale.

**B150_06_generate_empty.png**
Generate PDFs tab, nothing loaded, large text.
- The "Load & Preview Data" button is hidden below the bottom bar. It is the button the banner tells you to press ("then press Load & Preview Data") and it is not on screen.
- The help line under Output folder is cut in half by the bottom bar.
- The tick box did not grow with the text; it is small beside its label.

**B150_07_about.png**
About tab, large text.
- Card cut at the bottom mid-line; Check for Updates is two screens down.
- Otherwise no defect seen.

**B150_07c_home_focus_ring.png**
Home tab, large text, named as a focus ring shot.
- No focus ring can be seen on any control (same as A_07c).

**B150_08_home_sample.png**
Home tab after the sample is loaded, large text.
- The keyboard hint's second line is sliced in half at the bottom of the panel.
- "Check and create the PDFs" filled button is visible.

**B150_10_generate_sample_results.png**
Generate PDFs tab after the sample run, large text: "5 PDFs created", two buttons and the results box.
- Same wording and button points as A_10 ("All records generated cleanly", mixed capitals, Generate still filled).
- The files section is completely covered; only "Load a saved template..." remains above the results.
- Buttons all fit and are visible.

**B150_13_analyse_error.png**
Analyse Form tab with the "PDF form could not be found" error, large text.
- Status bar says "Finished: every PDF was created" in green under the red error.
- Header still says "Template: Sample Form" for a form that was not found.
- The fields table is out of view.

**B150_14b_analyse_selected.png**
Analyse Form tab after analysing the VCAA form, large text.
- The heading "Fields found on the form" is sliced in half by the bottom bar.
- The banner says "Check them below". Nothing below is visible.
- The header template name wraps to two lines and pushes "Add your school" up towards the window edge.
- In the status bar the left and right messages nearly touch.
- "Pdf From Vcaa" again.

**B150_16b_clean_mid.png**
Generate PDFs tab at the Validation section, large text.
- The Select All and Deselect All buttons are sliced in half by the bottom bar.
- The row list is not visible at all.
- Status bar in warning colour with nothing wrong.

**B150_17b_map_automap.png**
Map Fields tab for the VCAA form, large text.
- Two rows are visible out of 29. A third is sliced at the bottom of the panel.
- "by name" wraps onto two lines in the Note column.
- About 45 px of dead space sits between the panel and the bottom bar while the list is starved of room.
- Same clumsy "the other 1 ... them" wording.

**B150_17c_map_long_field.png**
Map Fields tab with the long field name, large text.
- The shortened name touches the dropdown with no gap.
- Two rows visible; same banner colour mismatch with B150_17b.

**B150_18_problems_top.png**
Generate PDFs tab with the faulty spreadsheet, large text.
- "Load & Preview Data" is hidden below the bottom bar.
- Red status bar for a successful load.
- "Generate 209 PDFs" is visible.

**B150_18b_problems_mid.png**
Same tab at the Validation section, large text.
- The same red summary is on screen twice, four lines in all.
- "3 record(s) have missing critical fields" as in A_18b; the list stops at Row 3.
- Rows to include and the row list are out of view.

**B150_19_generate_anyway.png**
Row list with the "Generate anyway?" bar, large text.
- Long surname runs into the first name: "XXXXXXXXXXXXXXXXTesty".
- Three generate-or-not buttons, the wrong one filled (same as A_19).
- All buttons visible.

**B150_20_mid_batch.png**
Mid-run progress, large text.
- The created-file line fills the full width; a longer school or student name would be cut.
- The greyed tick box did not scale and sits tight under the file line.
- Cancel is visible.

**B150_21_cancelled.png**
Stopped run, large text: orange bar, two buttons, results box.
- The last results line ends at "..._Minim: surname:" with the rest out of sight.
- "These files WERE created" in capitals; "5 to check" does not say five what.
- "Generate 209 PDFs" filled again after a stop (same as A_21).
- "Open Output Folder" is grey-filled, "Open summary" white.
- Four list rows left visible above the panel.

**B150_23_none_selected.png**
No rows selected, large text.
- Old run's results and buttons still shown under the new "No rows are selected" message (same as A_23).
- Include column blank; Select All is off screen.
- Greyed Generate button is visible and says why.

**B150_24_bad_file.png**
Bad spreadsheet file error, large text.
- Message runs to three lines but is all visible and says what to do.
- "Rows loaded earlier are still listed" beside "no rows selected" (same as A_24).
- Otherwise no defect seen.

**B150_25_long_name.png**
Long spreadsheet name loaded, large text.
- The status bar message is chopped off mid-word by the right-hand text: "Loaded 9 rows from A very long spreadsheet file n". No ellipsis.
- List box has a large empty area under five visible rows.

**B150_dlg_field_types.png**
"Review field types" window at large text; it now covers almost the whole app.
- Two short teal line stubs from the app header poke out at the left and right edges of the window.
- The ninth row is sliced through the middle by the bottom of the list.
- Eight rows visible out of 29.
- Skip and Apply are visible.

**B150_dlg_school.png**
"School details" window at large text over the About tab.
- The "Check for Updates" button from the page behind shows, sliced, directly under the window's Save button. It looks like part of the window.
- The window has no edge; the tab labels behind it show as faint ghosts.

**B150_dlg_sheet_picker.png**
"Choose a sheet" window at large text.
- A sliced line of text from the page behind runs right under the window's buttons, and a stray red "n" shows at the right.
- Status bar text is chopped mid-word: "Reading A very long spreadsheet file n…mester tw".
- No window edge.

**B150_dlg_template_name.png**
"Name this template" window at large text.
- Filled button says "Analyse" in a naming window (same as A_dlg_template_name).
- The heading behind ("Fields found on the form") is sliced along the window's lower edge.
- No window edge.

## C768: 1000x648 window

**C768_01_home_first_run.png**
Home tab on first run in the small window; everything fits, including the keyboard hint.
- A scrollbar is drawn down the right side though nothing is cut off.
- Same points as A_01 (duplicate "Add your school", pale Map Fields tab).
- All main buttons visible.

**C768_02_home_empty.png**
Home tab, school bar dismissed, small window.
- No defect seen beyond those in A_02.

**C768_02b_home_last_time.png**
Home tab with last time's files offered, small window; all of it fits.
- "was not found" line gives no next step (same as A_02b).
- Otherwise no defect seen.

**C768_03_how_it_works.png**
Help page in the small window.
- No defect seen beyond the wording points in A_03.

**C768_04_analyse_empty.png**
Analyse Form tab, nothing chosen, small window.
- The whole "Fields found on the form" section is below the fold. Nothing on screen hints that it exists.
- Template name box ends short of the buttons.
- Analyse Fields button is visible.

**C768_05_map_empty.png**
Map Fields tab, nothing loaded, small window.
- Same sentence shown twice.
- A full-height scrollbar is drawn though there is nothing to scroll.

**C768_06_generate_empty.png**
Generate PDFs tab, nothing loaded, small window.
- "Load & Preview Data" is hidden below the bottom bar. The banner tells the teacher to press a button that is not on screen.
- The Output folder row touches the bottom bar; its help line is hidden.

**C768_07_about.png**
About tab, small window.
- The last visible line is sliced through the middle of its letters.
- Check for Updates is well below the fold.

**C768_07c_home_focus_ring.png**
Home tab, small window, named as a focus ring shot.
- No focus ring can be seen on any control (same as A_07c).

**C768_08_home_sample.png**
Home tab after the sample is loaded, small window; everything fits.
- No defect seen.

**C768_10_generate_sample_results.png**
Generate PDFs tab after the sample run, small window.
- The results panel covers the whole files section. A thin empty box outline is left under "Choose the files".
- Same wording and button points as A_10.
- All buttons visible.

**C768_13_analyse_error.png**
Analyse Form tab with the "PDF form could not be found" error, small window.
- Green "Finished: every PDF was created" in the status bar under the red error.
- Header still says "Template: Sample Form".

**C768_14b_analyse_selected.png**
Analyse Form tab after analysing the VCAA form, small window.
- The banner says "Found 29 fields ... Check them below". No field is on screen and nothing shows there is more below.
- "Pdf From Vcaa" in three places.
- Buttons all visible.

**C768_16b_clean_mid.png**
Generate PDFs tab at the Validation section, small window.
- Select All and Deselect All are sliced in half by the bottom bar.
- The row list is out of view.
- Status bar in warning colour with nothing wrong.

**C768_17b_map_automap.png**
Map Fields tab for the VCAA form, small window.
- Two full rows of 29 show; the third is sliced through its dropdown.
- The unmatched field is not on screen and not named.

**C768_17c_map_long_field.png**
Map Fields tab with the long field name, small window.
- The shortened name is still clipped by the dropdown ("Elever").
- Same banner colour mismatch with C768_17b.

**C768_18_problems_top.png**
Generate PDFs tab with the faulty spreadsheet, small window.
- The Output folder row is sliced in half by the red banner. Half-height text and half a Browse button show.
- "Load & Preview Data" is hidden.
- Red status bar for a successful load. Button says 209 while the banner says 204 ready.

**C768_18b_problems_mid.png**
Same tab at the Validation section, small window.
- Only the top edge of the Select All and Deselect All buttons shows; the "Rows to include" label is cut off completely.
- The same red summary is on screen twice.
- "3 record(s) have missing critical fields" as in A_18b.

**C768_19_generate_anyway.png**
Row list with the "Generate anyway?" bar, small window.
- Three generate-or-not buttons, the wrong one filled (same as A_19).
- Long surname runs into the first name.
- Six rows visible; all buttons visible.

**C768_20_mid_batch.png**
Mid-run progress, small window.
- Same file name points as A_20 ("Pdf From Vcaa School 2026.pdf", "[21/209]").
- Cancel is visible.

**C768_21_cancelled.png**
Stopped run, small window.
- The results box shows three lines. The part that says which files need checking is hidden inside it.
- Row 12 of the list is sliced by the panel.
- "Generate 209 PDFs" filled again after a stop; "Open Output Folder" grey-filled beside a white "Open summary".

**C768_23_none_selected.png**
No rows selected, small window.
- Old run's results and buttons still under the new message; Include column blank; Select All off screen (same as A_23).

**C768_24_bad_file.png**
Bad spreadsheet file error, small window.
- Message is whole and says what to do. Same "still listed" beside "no rows selected" point as A_24.
- Otherwise no defect seen.

**C768_25_long_name.png**
Long spreadsheet name loaded, small window.
- List box is mostly empty under three visible rows.
- Otherwise no defect seen.

**C768_dlg_field_types.png**
"Review field types" window in the small window.
- It rises over the app's title and tabs; pieces of the app show at both sides.
- Ninth row sliced at the bottom of the list. Eight of 29 rows show.
- Skip and Apply visible.

**C768_dlg_school.png**
"School details" window in the small window.
- Its title bar sits on top of the tab strip and hides three tabs. No edge to the window.
- An empty outlined box from the page behind hangs under the Cancel and Save buttons.

**C768_dlg_sheet_picker.png**
"Choose a sheet" window in the small window.
- No window edge; list rows show at both sides.
- Otherwise no defect seen.

**C768_dlg_template_name.png**
"Name this template" window in the small window.
- Its title bar overlaps the tab strip. Filled button says "Analyse".
- No window edge.

## Before and after

Twelve before-screenshots opened from `docs/excellence/screenshots/before/`: A_01_tab0_getting_started, A_02_tab1_empty, A_03_tab3_empty, A_05_audit_dialog, A_06_tab1_analysed_top, A_09_tab3_loaded_top, A_10_tab2_mapped, A_11_tab3_results, A_13_tab3_problem_top, A_13b_tab3_problem_bottom, C768_09_tab3_loaded_top, B150_03_tab3_empty. The before B150 shots were taken in a bigger window (1500 wide), so the 150% comparison is rough.

**Better**
- The first screen is now three steps with buttons. Before, it was a long "Getting Started" page about installing Adobe Acrobat Pro, with nothing to press.
- A sample form and five invented students can be tried in one press. Before, there was none.
- Spelling is Australian. Before: "Analyze Template", "Analyze Fields". I found no American spelling in any after-screenshot.
- Plainer labels: "PDF form" (was "PDF Template"), "Spreadsheet" (was "Excel Data File"), "Kind of field", "Boxes", "Filled as" (were "Type", "Length/Size", "Data Type"), "33 boxes" (was "33 chars"), "Fields found on the form" (was "Analysis Results").
- One filled button per screen in most states. Before, Analyse Fields and Save Template Config were both filled, and Load & Preview Data and Generate were both filled.
- File boxes now show the end of the path, so the file name is visible. Before, they showed the start and the name was cut off.
- A banner above the main button says what state things are in and what to do. Before, that strip was an empty grey bar.
- The generate button now says how many ("Generate 9 PDFs", "no rows selected"). Before: "Generate PDFs for Selected Records".
- No emoji ticks or warning triangles, no "PDF(s)", no "Tab 2". "Open summary" is new.
- Error messages say what to do next (missing form, bad workbook, long surname).
- The Map Fields tab lost its separate "Data File" box and the cut-off "Sta" column heading.

**Worse**
- Less of each list is visible. Before, the fields table showed four rows at 1000x800; now it shows one. The new banner and the bottom bar take the height.
- Pop-up windows have lost their edge. Before, the Review Field Types window was white on a grey app with a clear outline. Now window and app are the same colour and merge.
- In the small window, Load & Preview Data was half visible before. Now it is fully hidden while a banner tells you to press it.
- The school name is gone from the header in every after-shot ("Add your school" throughout), so the file name gets the word "School" in its place. (This may be only how the shots were set up.)
- More messages now, and several are stale or repeated: the same sentence twice on one screen, a status bar that keeps an old message on other tabs, a sample banner left over after real files are chosen.
- Red and orange are used more, including when loading worked.

**Unchanged**
- "Pdf From Vcaa" in the template name, header, status bar and file names.
- "Text-Combed", "Combed: 10", "Export Mapping File (.xlsx)", "Template", "Validation".
- "These files WERE created" in capitals.
- The results panel still covers the files section after a run.
- A page that scrolls, holding boxes that scroll.
- The Generate button stays filled after a run finishes.
- The Template name box is still a few pixels out of line with the buttons around it.

## Defects ranked

Most serious first.

1. **False banner about invented students.** Home says "The sample form and its 5 students are loaded. They are invented, not real people" when the real VCAA form and a real spreadsheet are chosen. A_26_home_long_name.
2. **Old results left beside a new error, with a green "Finished" underneath.** After "The PDF form could not be found", the previous form's field count and rows stay on screen, the header still names the old template, the table header goes pink and the status bar says "Finished: every PDF was created". A_13_analyse_error, B150_13_analyse_error, C768_13_analyse_error.
3. **Banner contradicts the screen on Analyse.** "Choose a PDF form, then press Analyse Fields" shows after the form has been analysed and six fields found. A_11_analyse_sample.
4. **The main action button is hidden at 150% and in the small window.** "Load & Preview Data" is below the bottom bar while the banner says to press it. B150_06_generate_empty, C768_06_generate_empty, B150_18_problems_top, C768_18_problems_top.
5. **Faulty rows are generated by default, and the confirm step has three competing buttons.** Banner says 204 ready, button says "Generate 209 PDFs". Then "Generate anyway", "Go back" and the filled "Generate 209 PDFs" all sit together, with the filled one being the wrong one. "Go back" does not say where. The question leaves out the 3 rows with a missing surname. A_18_problems_top, A_19_generate_anyway, B150_19_generate_anyway, C768_19_generate_anyway, C768_18_problems_top.
6. **Text runs into the next column or is clipped.** Long surname into first name ("XXXX...Minim"): A_18c, A_19, A_20, A_21, A_23, A_24, B150_19, B150_20, B150_24, C768_19, C768_20, C768_21, C768_24. Long field name into "Text-Combed": A_17d. Long field name clipped by the dropdown: A_17c, C768_17c, B150_17c (touching).
7. **Controls and rows sliced in half by the bottom bar or the results panel.** Select All / Deselect All: B150_16b, C768_16b, C768_18b. Output folder row: A_10, C768_18. First list row: A_16b. Headings: A_18, B150_14b. List rows under the results panel: A_21, C768_21.
8. **Lists get almost no room.** One field row of 29 on Analyse: A_14b, A_17d, A_11 (one of six). None at all: B150_04, B150_14b, C768_04, C768_14b, where the banner says "Check them below". Two rows of 29 on Map: B150_17b, B150_17c, C768_17b, C768_17c. Row list is a 50 px strip or absent: A_16b, A_18b, B150_16b, B150_18b, C768_16b, C768_18b. Meanwhile the list box is mostly empty in A_16c, A_25, B150_25, C768_25.
9. **Warning and error colours when nothing is wrong, and no consistency.** Orange status bar on a clean load: A_16, A_16b, A_16c, A_17b, A_17c, A_17d, B150_16b, B150_17b, B150_17c, C768_16b, C768_17b, C768_17c. Same message in grey: A_25, C768_25. Red status bar for a load that worked: A_18, A_18b, A_18c, A_19, B150_18, B150_18b, B150_19, C768_18, C768_18b, C768_19. Same "1 field has no column" fact in orange (A_17b, B150_17b, C768_17b) and teal (A_17c, B150_17c, C768_17c, A_16).
10. **"Pdf From Vcaa" and a stand-in "School" go into every file name.** "Fixture011_Testy_Evidence Application Sample Pdf From Vcaa School 2026.pdf". A_20, B150_20, C768_20; name shown in A_14b, A_dlg_template_name and every later header and status bar.
11. **After a stopped run, the only filled button remakes everything, and old results linger.** "Generate 209 PDFs" filled after 24 were made; nothing offers to carry on. Then the stopped run's text and buttons stay under a new "No rows are selected" message. A_21, A_23, B150_21, B150_23, C768_21, C768_23.
12. **Problems and things-to-check look the same and are named three ways.** All red in the Validation box; "something to check" in the banner, "3 record(s) have missing critical fields" in the box, "Missing: surname" in the list, "blank identifier" under it. Row colours for the two kinds are near-identical reds. "Problem: see Validation" points to a box that is off screen. A_18b, A_18c, B150_18b, C768_18b, A_19.
13. **Results text cut off or hidden in a small inner box.** "...is too long (37" at the right edge: A_21, A_23. Cut after "surname:": B150_21, B150_23. Only three lines shown: C768_21, C768_23. Validation list stops at Row 3: A_18b, B150_18b, C768_18b.
14. **Pop-up windows have no edge and merge with the app.** A_dlg_field_types, A_dlg_school, A_dlg_sheet_picker, A_dlg_template_name, B150_dlg_field_types, B150_dlg_school (Check for Updates pokes out under Save), B150_dlg_sheet_picker, B150_dlg_template_name, C768_dlg_field_types, C768_dlg_school, C768_dlg_sheet_picker, C768_dlg_template_name. Rows sliced at the bottom of the field types list: A_, B150_, C768_dlg_field_types.
15. **The unmatched field is not shown or named.** "28 of 29 matched" and the teacher must scroll 29 rows to find the one. "the other 1 ... them" wording. A_17b, B150_17b, C768_17b.
16. **Status bar text chopped mid-word at 150%.** B150_25_long_name, B150_dlg_sheet_picker. Left and right messages nearly collide: B150_14b.
17. **Stale counts and stale status messages.** Greyed "Generate 5 PDFs" from the sample while a different file is read: A_15. "Finished: every PDF was created" on Analyse and Map tabs: A_11, A_12. "You can add your school..." on every tab: A_03 to A_07b, A_dlg_school, B150_03 to B150_07, C768_03 to C768_07. "Stopped: 24 of 209" after deselecting: A_23.
18. **"Rows loaded earlier are still listed" but none are selected.** Include column goes blank instead of saying "No". A_24, B150_24, C768_24, A_23, B150_23, C768_23.
19. **"Analyse" as the button in a window that asks for a name.** A_dlg_template_name, B150_dlg_template_name, C768_dlg_template_name.
20. **Jargon a teacher will not know.** "Text-Combed", "Combed: 10", "(10 combed)", "Template", "Saved templates", "Export Mapping File (.xlsx)", "Review field types", "Validation", "identifier", "by name". A_04, A_09, A_11, A_14b, A_16c, A_18c, A_dlg_field_types, A_03, A_03b.
21. **Same thing said twice or three times.** Empty Map tab sentence twice: A_05, B150_05, C768_05. Red summary twice: A_18b, B150_18b, C768_18b. "No form analysed yet" three times: A_04. "Add your school" link beside the open school bar: A_01, A_01b, B150_01, C768_01.
22. **No visible focus ring in the shots named for it.** A_07c, B150_07c, C768_07c.
23. **Two names for one action, and mixed capitals.** "Check and create the PDFs" / "Generate PDFs"; "Match" / "Map"; "rows" / "records" / "students"; "Open summary" beside "Open Output Folder"; "These files WERE created". A_03, A_05, A_10, A_21, B150_10, B150_21, C768_10.
24. **"Was not found" with no next step.** A_02b, B150_02b, C768_02b.
25. **Things that did not grow with the text at 150%.** Header icon and tick boxes; bold status label out of line with wrapped hint; keyboard hint sliced or pushed off. B150_01, B150_02, B150_02b, B150_06, B150_08, B150_20.
26. **Layout loose ends.** Template name box out of line with buttons: A_04, A_11, A_13, A_14b, B150_04, C768_04. Heavy dark inner scrollbars beside the page scrollbar: A_04, A_10, A_16b, A_17b. Dead gap under the Map panel: A_17b, B150_17b. Pale "Map Fields" tab with no explanation: A_01, A_02, A_04, B150_01, C768_01. Empty lower half of Home: A_01, A_02. Scrollbar drawn with nothing to scroll: C768_01, C768_05. Pink table header: A_13, A_18b.
27. **About page.** "dev · dev · local build", "Principal-developed" twice, stray mark in the GitHub link, Check for Updates below the fold. A_07, A_07b, B150_07, C768_07.
28. **Known stale image.** "Missing: First name" rows under a "9 rows ready" banner. Already fixed in code. A_16c_clean_bottom.
