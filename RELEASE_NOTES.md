<!-- Release notes for the next tagged release.
     The GitHub Actions workflow reads this file and injects it into the
     release page. Write in plain English for teachers — no jargon.

     If this file is empty (just this comment), release notes are
     auto-generated from conventional commit messages. You only need
     to write here if you want custom wording for a release.

     Format: Markdown bullet list. Bold the headline, em-dash, then explain.
     Example:
       - **New feature name** — What it does and why teachers care.
       - **Fixed: bug description** — What was broken and how it's fixed.
-->

## What's new

- **A new Home screen.** Three steps: choose your PDF form, choose your spreadsheet, then check and create the PDFs.
- **Try it with a sample form.** A practice form and five invented students, so you can have a go without real data.
- **Every row is checked before anything is made.** You see where text will be cut off, a tick box will not work or a name is missing.
- **A run summary.** A spreadsheet in your output folder lists each row you chose and its file.
- **One combined PDF for printing**, if you tick the box.
- **Your own file names.** Build the PDF names from headings in your spreadsheet. Leave the box empty to keep the standard names.
- **Cancel** part way through. Files already made are kept.
- **No more pop-up message boxes.** Messages appear inside the window.
- **Keyboard shortcuts** for the main steps. They are listed on the Home screen.

## What's fixed

- **Letters in boxed fields.** Fields with one box per letter now show every letter in its own box in Preview on a Mac. Before, the start of a name could be cut off.
- **Choosing a different spreadsheet.** Generate now waits until you load the new spreadsheet. Before, it could make PDFs from the one loaded earlier.
- **A CSV row with an extra cell** is now refused with a message that names the row. Before, a value such as a student number could be lost without warning.
- **Saving a template** no longer replaces another template that has the same name.
- Words such as "None" and "N/A" are now printed in text boxes, and a student named Nan is no longer treated as blank.
- Real date cells print as DD/MM/YYYY.
- A spreadsheet the app cannot read now gives a plain message.

## What to expect

- The app looks different, and the tabs are now Home, 1 Analyse Form, 2 Map Fields, 3 Generate PDFs and About.
- Your saved templates and settings are still used.
- Row numbers now match Excel's, so the first student is row 2.
- Old `.xls` spreadsheets cannot be read. Save them as `.xlsx`.
- Some characters, such as Vietnamese or Chinese ones, may print as "?". The check warns you. Open one PDF in the program you will print from before printing the batch.
- If a saved template's PDF form has moved, the app looks for it in a few likely folders and asks before using it. A Mac may ask your permission for this.
- Once a day the app asks github.com whether a newer version exists. It sends nothing about you or your students.
