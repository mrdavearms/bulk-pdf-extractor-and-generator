# On-screen checklist for the `excellence` branch

Written 26 December 2026. Branch `excellence` at commit `8bbf49a`.

Every fix on this list passed its automated tests. None has been seen on
screen by a person. Tick each step, and write down anything that looks wrong.

## Before you start

Use the app GitHub built from this branch, not the copy in the project folder.
The GitHub build uses the same window toolkit (Tk 8.6) that teachers get. The
project folder copy uses a newer one (Tk 9) and can look different.

1. Open https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/actions/runs/51909517858
2. Scroll to "Artifacts" at the bottom of the page.
3. Download the macOS artifact, unzip it, and open the app. If macOS blocks
   it, right-click the app and choose Open.
4. For Part F, download the Windows artifact on a Windows computer.

You need three files of your own making, with invented students only:

- **Clean**: a spreadsheet with 5 to 10 good rows.
- **Problems**: a copy of Clean with one blank surname and one value that is
  far too long for its field.
- **Second**: any other spreadsheet with different students.

## Part A. Overall look (5 minutes)

1. Open the app. The Home page shows three numbered steps and fits the window.
2. Look at every tab. Buttons, tabs and dropdowns look right, with no clipped
   text and no odd colours. This is the check `CLAUDE.md` requires before any
   release.
3. Open About. "dev" appears once. The line "For educators and school leaders"
   replaced "Principal-developed". Decide whether you want the old wording.

## Part B. Home and the sample

4. Click "Try it with a sample form". Five invented students load, and a line
   says they are invented.
5. Open the Analyse tab. The line reads "Found 6 fields", not "Choose a PDF
   form".
6. Go back to Home and choose your Clean spreadsheet. The line about invented
   students disappears.
7. Make the sample PDFs, then click the Home tab. The page appears at once,
   not blank.
8. Press Tab until "How it works" is highlighted, then press Return. The help
   opens.

## Part C. Analyse, Map and templates

9. Analyse a good form. Then choose a file that is not really a PDF and
   analyse it. The old fields and form name are gone, the old form's picture
   is gone, and the bottom bar is red.
10. Analyse with "Choose a name" selected. The button in the small window says
    "Use this name".
11. Open the Map Fields and Analyse tabs with nothing loaded. No sentence is
    shown twice.
12. On Map Fields, leave one field unmatched and press Auto-Map All. The line
    names the unmatched field and is teal, not amber.
13. Save a template named `2026/27 SEA form`. The message shows
    `2026-27 SEA form.json`.
14. Save a second, different template under a name that already exists. The
    app saves it as "name (2)" and says so. The first template is unchanged.
15. Analyse one form, browse to a different form, then press Save Template.
    The app refuses and says why.

## Part D. Loading data and the row check

16. Load Clean. The bottom bar is plain grey, not orange.
17. Load Problems. The bottom bar is amber. The list and the Validation box
    use the same words for the same row: "a problem" or "to check". The
    Status column is wide enough to read.
18. Press Generate with Problems loaded. Only "Go back and fix the rows" is
    filled. The main Generate button is switched off. The count in the
    question includes both faulty rows.
19. Press "Go back and fix the rows". Generate is filled and usable again.
20. Press Deselect All. Every row says "No" in the Include column.
21. With Clean loaded, browse to Second but do not press Load. Generate goes
    grey and tells you to load the data. **This is the most important step:
    before the fix, the app made the first file's PDFs.**
22. With a spreadsheet loaded, untick one row, then load a saved template.
    The row counts update and that row stays unticked.
23. Load a spreadsheet, fix a row in Excel and save it. On Home, press "Check
    and create the PDFs". The corrected row is used.
24. Save a CSV where one row has an extra cell after the last heading, and
    load it. The app refuses it and names the row number.

## Part E. Generating

25. Start a batch, stop it part way, then untick a row. The stopped run's
    results disappear.
26. Finish a batch, then change tab. The bottom bar says "Ready".
27. Load a second spreadsheet. While it reads, the button says "Generate
    PDFs", not the old row count.
28. On the Mac, start a large batch and press Command+Q. "Stop and close?"
    appears. Try Quit from the Dock too.
29. In Finder, press Shift+Command+G and paste this path:

    ```
    /Users/davidarmstrong/Library/Application Support/Claude/side-session-notes/local_9d48f09d-6df8-4e04-8380-1aacdf07aac6/boxed-letters-check.pdf
    ```

    Open the file in Preview. Surname reads "Zoë O'Brien", one letter in each
    box, with the "Z" in the first box.
30. Open the same file in Adobe Acrobat Reader. Check the same fields before
    clicking any of them. Then click into Surname and click away. The letters
    stay in their boxes.
31. Generate a batch from the real VCAA form and open one PDF in Preview and
    in Adobe Reader. The boxed fields read correctly.

## Part F. On a Windows computer

32. The app opens and Part A looks right.
33. Turn Num Lock on. Press Tab to reach a button, then press Return. The
    button works.
34. Repeat steps 18 and 21.

## Part G. File names and a moved form

This feature was merged into `excellence` after the build linked above. Use a
build made from commit `868af81` or later.

35. On the Generate tab, the "File names" row fits and reads clearly.
36. Pick `{Last Name}` in the list and press "Add to name". The example line
    changes.
37. Type `{Hosue}` in the box. The line turns amber and says the standard
    names will be used.
38. Fix the pattern and generate. The files have the names shown.
39. Close and reopen the app. The pattern is still there.
40. Empty the box and generate. The standard names come back.
41. Move a saved template's PDF to your Documents folder, then load the
    template. The app offers the moved form and waits for you to accept.
    Note whether macOS asks permission to read Documents, Downloads or
    Desktop.

## Known and not fixed

- Layout faults from the screenshot review are untouched, because they need
  eyes on the screen: text running into the next column, lists given too
  little room, controls cut by the bottom bar, and the main button hidden at
  150% text size. See items 4, 6, 7, 8, 13, 14, 16, 25 and 26 in
  `screenshots/after/DESCRIPTIONS.md`. If you see them, note which ones
  bother you most.
- An edited spreadsheet is re-read from Home step 3 only. Pressing Generate
  on the Generate tab uses the rows as first loaded.
- The warning "may print as ?" for unusual letters is still wrong for some
  PDF viewers.
- The sample files in `samples/Sample Files.zip` still hold PDFs made before
  the boxed-letters fix.
