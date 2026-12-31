# Prescription paper

The notes are printed on the clinic's own paper, or on one of three ready templates.

A paper is **a picture** and **positions**: where each item (Name, Chief complaints, Rx and so
on) stands, in percent of the page. Because it is in percent, the same positions work on the
screen and on A4.

## Three steps

1. **Set up** (doctor, once): choose a template or upload a picture, move the items, save.
2. **Write**: Patient Intake puts each box of the form at its position on the picture.
3. **Print**: `../print.js` puts the saved text at the same positions.

## Files

| File | Used in | What it does |
| --- | --- | --- |
| `paper.js` | all steps | Reads the paper in use and places one item on the page |
| `template_blocks.js` | set up, print | Copies of the form's blocks |
| `paper_sheet.js`, `paper_sheet.css` | write | Places the form on the paper |
| `template.css` | all steps | How the blocks look |
| `setup/setup.js`, `setup/setup.css` | set up | The screen: templates, upload, save, versions |
| `setup/marks.js` | set up | Drag, resize, remove and add back an item |
| `setup/snap.js` | set up | Fits a dragged label to a printed line |
| `setup/blank_area.js` | set up | Finds the empty area of an uploaded picture |
| `templates/` | all steps | Pictures and positions of the ready templates |

The blocks are written **once**, in the intake form of `../../pages/doctor_dashboard.html`.
The server side is `backend/prescription_paper/`.
