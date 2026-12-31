# Prescription paper

The doctor uploads a picture of the clinic's blank prescription paper and marks its empty area.

- `routes.py`: list, upload, view and choose a saved version. Doctor only, own clinic only.
- `images.py`: checks the picture and saves a clean JPEG copy.

Run `db/migrations/010_prescription_paper.sql` and `013_paper_field_positions.sql` once. Screen files are `frontend/doctor/prescription_paper.js` and `blank_area.js` and `paper_marks.js` (dragging).
