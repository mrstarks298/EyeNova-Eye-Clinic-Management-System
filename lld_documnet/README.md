# EyeNova Low Level Design

Current document: **Consolidated final draft — 27 December 2026**. Senior review/approval is pending.

- `EyeNova_Low_Level_Design_Final_Draft.docx`: editable Word document.
- `EyeNova_Low_Level_Design_Final_Draft.pdf`: review PDF; pagination can differ from Word.
- `EyeNova_Low_Level_Design_Final_Draft.md`: searchable text companion.

This self-contained document covers the current registration, authentication, doctor-managed staff accounts, clinic branding, staff navigation, patient registration/search/correction/matching, visit creation and daily queue implementation. It includes screen/control names, use cases, business rules, four-layer mappings, APIs, schemas, relationships, error/E2E paths, test evidence and deployment prerequisites. Future catalogue, prescriptions, inventory, dispensing and billing designs are explicitly labelled as planned. It contains no document revision history or references to previous drafts.

The performance section explains observed request paths and the measurements needed to diagnose frontend data-loading delay. No unmeasured root cause or live deployment status is asserted. Real application screenshots remain pending user supply.

After editing the Markdown file, rebuild the Word and PDF copies with `python build_lld.py` (needs python-docx and reportlab).
