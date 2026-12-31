# Clinic logo

`routes.py` handles GET/PUT `/api/clinic/logo`. It validates actual image contents, caps request/upload/pixel/storage sizes and stores normalized WebP Base64 in the authenticated clinic’s database row. Doctors can upload; staff can view their own clinic’s logo. Registration reuses the same normalizer.
