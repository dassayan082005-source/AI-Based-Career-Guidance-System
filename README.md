# Build Your Career

Run from this folder with python -m pip install -r requirements.txt and python app.py.
Open http://127.0.0.1:5000 and start a new assessment. Existing reports are snapshots.

## Dataset
14,000 synthetic profiles, 700 per career. Constructed from the project career catalogue, additional skill synonyms and overlapping subject vocabulary. Each profile includes its career field and up to two other interests. Blank skills represent optional input. Age and marks are sampled independently of the label. Counts and distributions are illustrative. No surveyed student outcomes or measured admission requirements are represented.

The classifier ranks careers. A category filter limits new reports to at most five careers from selected fields. Match percentages use the original display formula and do not estimate career success. Evaluation measures performance on simulated data only. The existing salary, college and exam examples are illustrative. Verify details with the relevant institution.

Career descriptions and display fields are loaded from `career_catalog.csv`. Training profiles remain in `career_dataset.csv`. Update the catalogue CSV to change career details without editing Python source.
