# MADTECH.AI Battlecard Dashboard

A single-workspace competitor research tool for iPaaS sales and product teams.

[Open MADTECH.AI Battlecard Dashboard on Streamlit](https://madtech-ai-battlecard-dashboard.streamlit.app/)

[Deploy to Render](https://render.com/deploy?repo=https://github.com/SumanBadakada/Signal-Desk) and grant Render access to this repository. Once the service is live, open its URL and sign in as `analyst` with the generated `MADTECH_PASSWORD` from the service’s Environment settings. The free instance sleeps when idle, and its local research history can reset on restart or redeploy.

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --port 8000
```

Open `http://localhost:8000`. The first launch researches an agency reporting scenario. Use **New research** to choose requirements, **Compare** to see coverage, and **Inspect** to review citations. Describe a buyer workflow and choose **Suggest requirements** to prefill recognized terms. Review the selections before running.

Discovery reads the Cloud Services section of Awesome ETL. Evidence checks use selected vendor-maintained documents on GitHub. Unknown means the collected sources do not establish support. Coverage counts individual capabilities and does not certify a complete pipeline.

The versioned API is documented at `/docs`. SQLite stores runs, source snapshots, and reviews in `.madtech-data/` (override with `MADTECH_DATA`). A background worker resumes interrupted runs. Use Python 3.11+ on Linux or macOS. Use locally or behind authenticated internal access before sharing.

Run the public battlecard library with `streamlit run streamlit_app.py`. **Find and add companies** searches public directories or accepts a manually sourced card. The supplied comparisons are bundled with the app. Added cards use the workspace SQLite database and can be downloaded as JSON. Use persistent storage to retain additions across host resets.

The landscape dashboard aggregates the refreshed July 2026 cards. In **Live source monitor**, choose a product and refresh now or enable five-minute checks while the view is open. Product-page excerpts and SDK versions have separate timestamps and history in SQLite. Ratings and commercial claims retain their source date.

**Ask a question** answers from battlecards and saved monitor readings, with session-only follow-ups. The evidence lookup works without an API key. To enable optional AI summaries, set `MADTECH_CHAT_API_KEY` in Streamlit secrets to an OpenAI API key. Visitors can then opt in to sending their questions and matching excerpts to OpenAI, using the host’s API quota. Override the model with `MADTECH_CHAT_MODEL` if needed.

**Landscape → Market updates** shows scheduled market activity. The collector checks the product-source catalog and scans Awesome ETL and the YC company directory every six hours through GitHub Actions. Use **Actions → Market scan → Run workflow** for an extra pass. The collector publishes public observations to the `market-data` branch. The open Market updates view checks for a new snapshot every five minutes and retains the last downloaded scan during outages.

Open **Find and add companies → Discovered products** to review directory matches. Saved cards with capability assessments appear in peer comparisons. Published pricing and rating comparisons keep their original evidence dates until reviewed.

### Importing GSCO battlecards (November 2026 template)

```sh
python tools/import_gsco_battlecards.py data/battlecards.json path/to/MADTECH_vs_*.docx
```

The importer finds sections by heading (ratings, customer insights, capabilities with iPaaS/MDI suite tags, pricing, SWOT, business intelligence opportunities, implications and next steps, architecture and citations). A card that replaces an older edition is archived in `data/battlecard_editions.json` for trend tracking. Older July 2026 cards get the newer sections derived from facts already in the card, each labelled with its source; business intelligence opportunities and reviewer company-size splits stay empty until GSCO research covers that company. Run with `--enrich-only` to refresh derived sections without importing.
