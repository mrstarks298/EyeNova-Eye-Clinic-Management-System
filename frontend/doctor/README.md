# Doctor screens

| File | What it does |
| --- | --- |
| `workspace.js` | Switches between the doctor's screens |
| `todays_opd.js` | Today's list on the dashboard: Call, Complete, Cancel |
| `intake.js` | Opens a patient, phrase buttons, saves the notes |
| `history.js` | "Last visit": earlier notes, and copying them into today's sheet |
| `diagnosis.js`, `diagnosis_rank.js` | "Possible diagnosis" panel and its ranking rules |
| `paper.js` | The paper in use: the clinic's own, or a ready template |
| `template_blocks.js` | Copies of the template's blocks for print and paper setup |
| `paper_sheet.js` | Intake: puts each block at its place on the paper |
| `prescription_paper.js` | Paper setup: templates, upload, save, versions |
| `paper_marks.js` | Paper setup: drag, resize, remove and add back items |
| `paper_snap.js`, `blank_area.js` | Find a printed line, and the empty area of a paper |
| `rule_files.js` | Clinic settings: diagnosis and Rx Excel files; `files/` holds the starter files |
| `print.js` | Print / Save PDF on A4 |

The template's blocks (Chief complaints, VA, Rx and so on) are written **once**, in the intake
form of `../pages/doctor_dashboard.html`. Their look is in `template.css`.
Each template is a picture and a list of positions in percent of the page
(`sample_paper`, `template_side`, `template_simple`).
