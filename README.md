# Sandu Sena Family App (Updated)

The included `seed_family.json` corresponds to `Sandu_Sena_Family_Updated.xlsx`: 33 member entries, 16 parent-child links, 12 marriage links, plus the four brothers' sibling connections.

## Run locally

1. Extract the ZIP into a new directory.
2. Open a terminal in that directory.
3. Run:

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Open the localhost URL shown by Streamlit.

## Important

- A fresh `sandu_sena.db` is built from `seed_family.json` on first launch.
- If you have an older test database, run this in a **new folder**, or stop the app and rename `sandu_sena.db` before launching. Keep your old database as backup.
- Editing the Excel workbook does NOT automatically update the SQLite app database. Use the app editing screens; Excel import is a future feature.
- Unnamed spouses were not fabricated. 'X' is only the first-wife placeholder explicitly supplied for Rasool.
- The second Abdul Patel, mentioned after Budhan, is an **unlinked provisional entry**. Confirm the identity and relationship before adding any link.
- All life statuses default to Unknown. The dua only displays when a profile is deliberately marked Deceased.
- Keep it local until authentication, consent, and privacy controls are implemented, particularly for children.
