# How it works

**Bulk PDF Generator** takes one PDF form and one spreadsheet, and makes a filled-in copy of the form for every row of the spreadsheet. Nothing leaves your computer.

## The quick way: the Home tab

* **Step 1: Choose your PDF form.** It must be a PDF with boxes you can type into (a fillable form), not a scan or a photo of a form.
* **Step 2: Choose your spreadsheet.** An Excel or CSV file with one row for each student and a heading on each column.
* **Step 3: Check and create the PDFs.** This opens the **Generate PDFs** tab and loads your spreadsheet. Every row is checked and listed. Nothing is made until you press **Generate PDFs**.

Not sure yet? Press **Try it with a sample form** on the Home tab. It makes a practice form and five invented students, so you can see every step without using real data.

## What the app checks before it makes anything

When the spreadsheet loads, the Generate PDFs tab tells you how many rows are ready, how many have a problem that would change what is printed (for example a student number too long for its boxes), and how many have something to check (for example a date it cannot read). Rows with a problem are marked in the list, and the Validation box says what to fix. If you choose a different spreadsheet on this tab, the Generate button stays off until you press **Load & Preview Data**.

* Click a row in the list to include it or leave it out. That is how you choose who gets a PDF.
* If some rows have problems, the app asks before it goes on. **Go back and fix the rows** is always the safe choice.
* **Cancel** stops a run. The PDFs already made are kept.

## Where the PDFs go

The PDFs are saved in a folder called **Completed Applications** beside your spreadsheet, unless you choose a different **Output folder**. When the run ends, press **Open Output Folder** to see them. A run summary workbook is saved with them, and you can tick **Also make one combined PDF for printing** before you start.

## How columns are matched to the form

The app matches each column heading in your spreadsheet to a field on the form with the same name. Capital letters do not matter, so a column called "surname" matches a field called "Surname".

* The **Map Fields** tab shows every field and the column it is matched to. Change any of them there.
* A field with no column is left blank on the PDF.
* The easiest way to get the headings right is the **Analyse Form** tab: choose the form, press **Analyse Fields**, then press **Export Mapping File**. You get a workbook with a **Data Entry** sheet that already has the right headings, and a **Field Mapping** sheet that says what each column accepts (tick boxes, dropdown choices, dates).

## The tabs

* **Home**: the three steps, the sample, and this page.
* **1 Analyse Form**: shows every field the app found on the form, with a picture of the page. To change how a field is filled, double-click its "Filled as" cell, or select the row and press Return. **Save Template** keeps your choices for next time.
* **2 Map Fields**: match fields to columns by hand.
* **3 Generate PDFs**: load the spreadsheet, check the rows, and create the PDFs.
* **About**: the version, updates, and who to contact.

## Using the keyboard

* **Tab** and **Shift+Tab** move between buttons and boxes. **Return** or **Space** presses the button that has the dark outline.
* In the list of rows, the **arrow keys** move, **Space** includes a row or leaves it out, and **Ctrl+A** (**Cmd+A** on a Mac) includes them all.
* **Ctrl+O** chooses the PDF form, **Ctrl+L** loads the spreadsheet, and **Ctrl+G** or **Ctrl+Return** creates the PDFs. On a Mac, use **Cmd** in place of Ctrl.
* **Escape** closes a window, or answers a question with its safe choice.

## If your form's fields have unhelpful names

Some forms have fields called "Text1" or "field_42". The app can still fill them, but you will have to match each one by hand on the Map Fields tab. If you would like to rename them, or your PDF has no fillable fields at all, you can fix the form in **Adobe Acrobat Pro** (the free Acrobat Reader cannot edit fields). Department of Education staff can install Acrobat Pro from [Adobe Creative Cloud](https://creativecloud.adobe.com/apps/download/creative-cloud) by signing in with their department email and password.

### See and edit the fields

* Open the PDF in **Adobe Acrobat Pro**.
* Go to **All Tools** (or **Tools**) and choose **Prepare Form**, then **Start**. Every field now shows with a coloured outline.
* **Double-click** a field to open its Properties. On the **General** tab, give it a clear name such as **Surname**, **First name** or **Student ID**.
* To add a field, choose its kind from the toolbar (text field, checkbox, dropdown) and click where it should go.
* Press **Preview** to try the form, then save the PDF.

### Things that catch people out

* **Cannot change a field?** Make sure you chose **Prepare Form**, not **Edit PDF**. Edit PDF changes the page, not the fields.
* **A field cannot be typed into?** It may be set to **Read-only** in its Properties.
* **Boxes for single letters or digits** (a student number, one character per box) are found by the app automatically when the boxes are named in order, such as **StudentNumber[0]**, **StudentNumber[1]** and so on.

### More help from Adobe

* [Work with form fields: a quick tutorial](https://experienceleague.adobe.com/en/docs/document-cloud-learn/acrobat-learning/advanced-tasks/workforms)
* [What each form field property does](https://helpx.adobe.com/nz/acrobat/using/pdf-form-field-properties.html)
