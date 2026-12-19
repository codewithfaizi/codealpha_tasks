# CodeAlpha_DataRedundancyRemoval
Cloud Computing Internship - Task 1: Data Redundancy Removal System.

## What it does
- Normalizes incoming data (case, spaces, phone formats)
- Validates it (fake/invalid -> FALSE_POSITIVE)
- Compares against existing data (exact + near duplicates -> REDUNDANT)
- Appends only VALID_UNIQUE records; everything else is logged in `rejected_log`
- DB UNIQUE constraints act as a second safety layer

## Run
pip install -r requirements.txt
python app.py
python tests/test_app.py

## API
POST /add, POST /bulk, GET /records, GET /rejected, GET /stats
