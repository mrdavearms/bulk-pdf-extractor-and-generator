# Bulk PDF Generator

<div align="center">

**Fills in a PDF form once for every row of your spreadsheet.**

[![Latest Release](https://img.shields.io/github/v/release/mrdavearms/bulk-pdf-extractor-and-generator?style=for-the-badge&color=0078d4)](https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/releases)

[![Build](https://img.shields.io/github/actions/workflow/status/mrdavearms/bulk-pdf-extractor-and-generator/release.yml?logo=github&label=build)](https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/actions/workflows/release.yml)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS-0078d4?logo=windows&logoColor=white)](https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/releases)
[![License](https://img.shields.io/badge/license-MIT-22c55e)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%2B-3b82f6?logo=python&logoColor=white)](https://python.org)
[![Tests](https://img.shields.io/github/actions/workflow/status/mrdavearms/bulk-pdf-extractor-and-generator/test.yml?logo=github&label=tests)](https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/actions/workflows/test.yml)

</div>

---

Built for the VCAA Special Examination Arrangements Evidence Application form, and works with any PDF form that has boxes you can type into: enrolments, leave applications, consent forms and more. You give it a blank form and a spreadsheet with one row for each person. It makes a filled-in PDF for each row.

> [!NOTE]
> A Principal-developed app for educators and school leaders. Always check the PDFs before you use them.

> [!IMPORTANT]
> **Student data never leaves your computer.** There is no cloud service, no AI tool and no account. The app makes one network call: once a day it asks github.com whether a newer version exists. That request sends nothing about you, your school or your students. GitHub sees the computer's internet address, as any website does, and keeps a total count of these requests. [You can turn the check off](#privacy-and-security).

<div align="center">
  <img src="docs/excellence/screenshots/after/A_08_home_sample.png" alt="The Home screen, with three steps and the sample form loaded" width="760">
</div>

---

## Contents

- [What it does](#what-it-does)
- [Download and open](#download-and-open)
- [Try it first](#try-it-first)
- [How to use it](#how-to-use-it)
- [Keyboard shortcuts](#keyboard-shortcuts)
- [Setting up your spreadsheet](#setting-up-your-spreadsheet)
- [Character boxes (combed fields)](#character-boxes-combed-fields)
- [What gets saved](#what-gets-saved)
- [Known limits](#known-limits)
- [Privacy and security](#privacy-and-security)
- [Troubleshooting](#troubleshooting)
- [Questions](#questions)
- [For developers](#for-developers)
- [Release notes](#release-notes)

---

## What it does

- **Three steps on the Home screen.** Choose your PDF form, choose your spreadsheet, then check and create the PDFs.
- **Checks every row first.** It lists rows where text will be cut off, a tick box or list value will not work, or a name is missing. Nothing is made until you say so.
- **One PDF for each row.** You can also make one combined PDF for printing.
- **A run summary.** A spreadsheet in the output folder lists each row you chose, the file made for it and anything to check.
- **Cancel** stops a batch after the PDF being written. The PDFs already made are kept.
- **Plain messages.** Problems are explained inside the window, not in pop-up alert boxes.
- **Character boxes.** It finds forms that give one box to each letter and spreads your text across them.
- **Templates.** Save a form's settings and load them next time.
- **A practice form.** "Try it with a sample form" makes a form and five invented students.
- **Works with** `.xlsx` and `.csv` spreadsheets.

```mermaid
flowchart LR
    PDF["Blank PDF form"] --> Check["Check every row"]
    XLS["Excel or CSV spreadsheet"] --> Check
    Check --> Make["Create the PDFs"]
    Make --> Out["One PDF per row\n+ run summary\n+ combined PDF (optional)"]
```

---

## Download and open

Go to the **[Releases page](https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/releases)** and download the file for your computer.

| Computer | File type | Needs |
|:---:|:---:|:---:|
| Windows | `.exe` | Windows 10 or 11 |
| Mac | `.dmg` (disk image) | macOS 12 Monterey or later |

You do not need Python or an installer. On Windows, double-click the file. On a Mac, open the disk image and drag **Bulk PDF Generator** into Applications.

The app is not code-signed. That means it has not been registered with Microsoft or Apple, so both show a security warning the first time you open it.

<details>
<summary><strong>Windows: "Windows protected your PC"</strong></summary>

<br>

1. Click **More info** (the small link under the message).
2. Click **Run anyway**.

You only do this once. If your school computer shows no **Run anyway** button, ask your IT staff to allow the app. They can read the source code at [github.com/mrdavearms/bulk-pdf-extractor-and-generator](https://github.com/mrdavearms/bulk-pdf-extractor-and-generator).

</details>

<details>
<summary><strong>Mac: the app is blocked</strong></summary>

<br>

- **macOS 14 and earlier:** right-click the app, choose **Open**, then click **Open**.
- **macOS 15 and later:** open **System Settings**, then **Privacy & Security**. Scroll down to the message about Bulk PDF Generator and click **Open Anyway**.

You only do this once.

</details>

On first run the Home screen offers to record your **school name** and **year**. Both are optional and are used in the names of the PDF files. Press **Not now** to skip. You can change them later with the link at the top right of the window.

---

## Try it first

On the Home screen, press **Try it with a sample form**. The app makes a practice form and five invented students, loads them, and waits for you to press **Check and create the PDFs**. The practice files, and the PDFs made from them, are kept in a `Sample` folder inside the `BulkPDFGenerator` folder in your Documents.

There are also [sample files to download (ZIP, 2 MB)](samples/Sample%20Files.zip): the VCAA sample form, two spreadsheets of made-up data and three filled-in PDFs from an earlier version. Unzip them, then choose the form and `Evidence Application spreadsheet with data.xlsx`. The workbook has several sheets, so the app asks which one; choose **Data Entry**.

---

## How to use it

The window has five tabs: **Home**, **1 Analyse Form**, **2 Map Fields**, **3 Generate PDFs** and **About**. For most jobs you only need Home. The **How it works** link there opens a guide inside the app about preparing forms and spreadsheets.

### 1. Choose your form and spreadsheet

On Home, press **Browse...** next to step 1 and step 2. The next time you open the app, links offer your last form, spreadsheet and output folder.

### 2. Check and create the PDFs

Press **Check and create the PDFs**. The **3 Generate PDFs** tab opens and loads your files. If you have not analysed the form, the app reads its fields itself and offers a **Review field types** button.

<div align="center">
  <img src="docs/excellence/screenshots/after/A_09_generate_sample_loaded.png" alt="The Generate PDFs tab with five sample rows loaded and ready" width="760">
</div>

- **Validation** counts the rows that are ready, the rows with a problem that will change what is printed, and the rows worth checking.
- **Rows in your spreadsheet** shows each row with its Excel row number and a status: Ready, Missing, Problem or Check. Every row is included at first. Click a row to leave it out, or use **Select All** and **Deselect All**.
- Tick **Also make one combined PDF for printing** if you want one file as well.
- Press the **Generate** button. If a row has a problem that would change what is printed (text too long for its boxes, or a tick box value the app does not understand), it asks first: **Generate anyway** or **Go back**. Other things to check are listed but do not stop you.

A progress bar shows each PDF as it is made, with a **Cancel** button. When it finishes, a line shows how many PDFs were made, with **Open summary** and **Open Output Folder** buttons.

<div align="center">
  <img src="docs/excellence/screenshots/after/A_10_generate_sample_results.png" alt="The result after a run: five PDFs created, with buttons to open the summary and the output folder" width="760">
</div>

### Analyse a form (tab 1)

Use this to look at a form closely, change how fields are filled, or make a spreadsheet for it.

<div align="center">
  <img src="docs/excellence/screenshots/after/A_14b_analyse_selected.png" alt="The Analyse Form tab after reading a form" width="760">
</div>

1. Choose the PDF form and press **Analyse Fields**.
2. **Review field types** opens. Set each text field to Text or Text-Combed (one box per letter, with the number of boxes), and to Text, Number or Date (DD/MM/YYYY). Press **Apply**, or **Skip: keep these types**.
3. The list shows each field's name, kind, page, boxes and how it is filled. Click a field to see it outlined in red on the page. To change how it is filled, double-click the **Filled as** cell, or press Return on the row.
4. **Export Mapping File (.xlsx)** makes a workbook with four sheets: **Field Mapping** (every field), **Data Entry** (column headings ready to fill in, with drop-down lists for tick boxes and lists), **Instructions** and **About**.
5. **Save Template** keeps the form's settings. Load it next time from **Saved templates**, or **Load a saved template...** on the Generate tab.

### Match fields to columns (tab 2)

This tab opens once a form has been read. Fields are matched to columns by name. Choose a column for any field that does not match, or choose **-- not mapped --** to leave it blank. **Auto-Map All** matches by name again; **Clear All Mappings** removes every match. A field with no match is left blank on the PDF. Matches are saved with the template.

### About

Version, a **Check for Updates** button and contact details.

---

## Keyboard shortcuts

Use **Cmd** on a Mac and **Ctrl** on Windows.

| Keys | What it does |
|---|---|
| Ctrl/Cmd + O | Choose the PDF form |
| Ctrl/Cmd + L | Load the spreadsheet |
| Ctrl/Cmd + G, or Ctrl/Cmd + Return | Create the PDFs |
| Ctrl + Tab | Move to the next tab |
| Return or Space | Press the button that has focus |
| Escape | Answer a question in the window with the safe choice |
| In the row list: Space | Include or leave out the row |
| In the row list: Ctrl/Cmd + A | Select all rows |

---

## Setting up your spreadsheet

- One row for each person, with a heading on each column.
- Name each heading after the PDF field it fills. Capitals do not matter, and an underscore in a field name matches a space in a heading. Or match them yourself on tab 2.
- Columns that match no field are ignored.
- For file names, the app looks for fields called surname, last name, family name, first name, given name, forename, full name, name, applicant name, student number, student ID, employee number, employee ID or ID number.
- Use `.xlsx` or `.csv`. An old `.xls` file cannot be read: open it in Excel and save it as `.xlsx`.
- If a workbook has more than one sheet, the app asks which one to use.
- Words such as "None" and "N/A" are kept as text. In a tick box or list column they mean "leave it blank", unless the form has a choice with that name.

The easiest way to start is **Export Mapping File** on tab 1, then fill in the **Data Entry** sheet.

### Field types and dates

| Filled as | What happens | Example |
|---|---|---|
| Text | Printed as typed | `John Smith` |
| Number | A trailing `.0` is removed | `12345.0` prints `12345` |
| Date (DD/MM/YYYY) | Written the Australian way | `45313` prints `22/01/2024` |

- A real Excel date cell prints as DD/MM/YYYY, whatever the field type.
- Excel stores dates as numbers. In a date field, only numbers from 10000 to 2958465 are turned into dates, so a day, month or year typed on its own is left as it is.
- Fields with "date", "DOB", "birth", "born", "expiry", "issued" or "due" in their name are suggested as dates. Names that also say "day", "month" or "year" are not.

### Tick boxes, choices and signatures

- Tick boxes: Yes or No (also Y/N, X, 1/0, TRUE/FALSE).
- Option buttons and drop-down lists: type one of the form's options.
- Signature fields are not filled.

---

## Character boxes (combed fields)

Many government forms give each letter its own box:

```
+-+-+-+-+-+-+-+-+-+-+
|V|C|A|A|1|2|3|4|5|6|
+-+-+-+-+-+-+-+-+-+-+
```

Put the whole value in one cell. The app recognises two kinds of text field:

- **One field per box**, named like `Surname[0]`, `Surname_0` or `Surname0`. The numbers must run in order. The last two styles must also sit on the same line.
- **One field the PDF marks as combed**, with a set number of boxes.

If it misses one, set the field to **Text-Combed** in **Review field types** and give the number of boxes. If a value is longer than the boxes, the check warns you before you generate.

---

## What gets saved

**PDFs** go in a `Completed Applications` folder beside your spreadsheet, or in the folder you choose. Each name is made from up to three name or number fields, the template name, your school and the year. If you have not entered a school, the name says `School`. Very long names are cut short.

```
Ex_Duis_Evidence Application Wangaratta High School 2026.pdf
```

The name parts follow the order of the fields on the form. With no name or number it uses the row number (`Row_5`). If a file already exists, the new one gets `(1)`, `(2)` and so on. Nothing is overwritten.

**Your own file names** (optional): on **3 Generate PDFs**, type a pattern in the **File names** box, or pick headings from the list beside it. A heading goes in curly brackets, for example `{Surname} {First Name} {form}`. You can also use `{form}`, `{school}`, `{year}` (your school year) and `{row}`. If your spreadsheet has its own Year column, use `{column:Year}`. The line under the box shows an example. If a pattern cannot be used, the line says why and the standard names are used.

**Run summary:** `Run summary <date> <time>.xlsx`, saved in the same folder, also when you cancel. It contains student names, so treat it like your spreadsheet.

**Combined PDF** (optional): `<template> - all for printing.pdf`.

**Settings, templates and the error log** are in a `BulkPDFGenerator` folder in your Documents. The error log (`app.log`) holds no student data: rows are recorded by number only. Preview pictures are cached in a local folder that is not synced.

---

## Known limits

- **Some scripts may print as "?".** The PDF form's built-in font cannot draw some characters, such as Vietnamese or Chinese ones. The check flags these rows before you generate. Check those PDFs.
- **Not code-signed.** Windows and macOS show a security warning on first open.
- **Scanned or picture-only PDFs** have no boxes to fill. Add form fields first, for example with Adobe Acrobat Pro.
- **Signatures** are not filled.
- **Password-protected files** cannot be read, either the PDF form or the spreadsheet.

---

## Privacy and security

- Your spreadsheet, PDFs and everything in them stay on your computer.
- No accounts, no analytics, no crash reporting, no AI.
- **One network call:** the daily update check to github.com. It sends nothing about you or your students. If there is no connection it is skipped and everything else works.
- **To turn the daily check off**, close the app, open `settings.json` in the `BulkPDFGenerator` folder in your Documents, add the line `"update_check_enabled": false,` just after the opening `{`, then save. There is no switch for this on screen. The **Check for Updates** button on About still works when you press it.
- When a newer version exists, a banner offers **Download** or **Not now**. Download opens the release page in your web browser.
- Spreadsheet values are treated as plain text. They are never run as code.
- The source code is public.

See [SECURITY.md](SECURITY.md) for the security policy.

---

## Troubleshooting

| Problem | What to do |
|---|---|
| Windows or Mac blocks the app | See [Download and open](#download-and-open) |
| Fields are blank in the PDFs | Check the headings against the field names, or match them on **2 Map Fields** |
| A date shows as a number such as `45313` | Set the field to **Date (DD/MM/YYYY)** |
| Text is cut off in character boxes | Check the number of boxes in **Review field types** |
| Character boxes are not split | Set the field to **Text-Combed** in **Review field types** |
| The spreadsheet will not load | Read the message in the window. Old `.xls` files and password-protected files need to be saved again as ordinary `.xlsx` |
| A "Choose a sheet" window appears | Your workbook has several sheets. Choose the one with your data and press **Load this sheet** |
| A saved template will not load | Read the message. The PDF it uses may have moved |
| Something went wrong | The details are in `app.log` in the `BulkPDFGenerator` folder in your Documents |

---

## Questions

<details>
<summary><strong>Does it change my blank form?</strong></summary>

<br>

No. Every PDF it makes is a new file.

</details>

<details>
<summary><strong>Can several people use it?</strong></summary>

<br>

Yes. Each person runs it on their own computer. There is no server.

</details>

<details>
<summary><strong>How do I add fields to a PDF that has none?</strong></summary>

<br>

Use Adobe Acrobat Pro (free for Department of Education staff): **Tools**, then **Prepare Form**. The **How it works** guide in the app has more detail.

</details>

---

## For developers

<details>
<summary><strong>Running from source and building</strong></summary>

<br>

Needs Python 3.10 or later with tkinter (on macOS with Homebrew: `brew install python-tk@3.xx`).

```bash
git clone https://github.com/mrdavearms/bulk-pdf-extractor-and-generator.git
cd bulk-pdf-extractor-and-generator
python -m venv venv

# Windows
.\venv\Scripts\activate

# macOS / Linux
source venv/bin/activate

pip install -r requirements.txt
python pdf_generator.py
```

Dependencies are pinned to exact versions in [requirements.txt](requirements.txt). The main ones are pypdf (filling), PyMuPDF (reading forms and previews), pandas and openpyxl (spreadsheets), Pillow (images) and ttkbootstrap (the window).

**Tests:** `python -m pytest tests/ -v`

**Build (Windows):**

```bash
pip install pyinstaller
python _generate_version.py
python -m PyInstaller BulkPDFGenerator.spec --clean
```

or double-click `build_windows.bat`. **Build (macOS):** on a Mac, run PyInstaller with `BulkPDFGenerator_mac.spec`.

### Modules

| File | What it does |
|---|---|
| `pdf_generator.py` | The main window and its tabs |
| `dialogs.py` | School details, template name and field type windows |
| `widgets.py` | Scrolling pages, status strips, links, keyboard shortcuts |
| `theme.py` | Colours, fonts and spacing |
| `data_loading.py` | Reads Excel and CSV files |
| `preflight.py` | The check before generating |
| `generation.py` | File names, value formatting and filling one PDF |
| `run_summary.py`, `combine_pdf.py` | The run summary and the combined PDF |
| `sample_files.py` | The practice form and students |
| `pdf_analyzer.py` | Reads form fields and finds character boxes |
| `combed_filler.py`, `field_values.py` | Character boxes, tick boxes and choices |
| `visual_preview.py`, `preview_renderer.py` | The page preview |
| `models.py` | Settings and template files |
| `updates.py` | The update check |
| `app_paths.py`, `diagnostics.py` | Folders and the error log |
| `markdown_renderer.py` | Shows the in-app guide |
| `smoke_mode.py` | Lets the build check start a built app and fill a test form |

See [ARCHITECTURE.md](ARCHITECTURE.md) for how the parts fit together.

</details>

---

## Release notes

See the [Releases page](https://github.com/mrdavearms/bulk-pdf-extractor-and-generator/releases) and [CHANGELOG.md](CHANGELOG.md).

---

## Developer

**Dave Armstrong**, Principal, Wangaratta High School. A Principal-developed app for educators and school leaders.

| | |
|---|---|
| Email | [Dave.Armstrong@education.vic.gov.au](mailto:Dave.Armstrong@education.vic.gov.au) |
| GitHub | [github.com/mrdavearms/bulk-pdf-extractor-and-generator](https://github.com/mrdavearms/bulk-pdf-extractor-and-generator) |

---

## Licence

MIT. See [LICENSE](LICENSE).

This project uses [PyMuPDF](https://pymupdf.readthedocs.io/), which is licensed under AGPL-3.0. If you plan to share a changed, closed-source version of this app, read PyMuPDF's [licensing terms](https://pymupdf.readthedocs.io/en/latest/about.html#license-and-copyright).
