# Staff accounts

`routes.py` lists and creates staff through GET/POST `/api/staff`. Only a verified doctor can manage staff, and the clinic comes from that doctor’s authenticated membership. `StaffCreateRequest` contains the current shared name/User ID/password validation reused by registration.
