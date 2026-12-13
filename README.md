# Gold Astro Intelligence

Gold MCX daily astro/Panchang analysis with date-wise historical reports.

## Run locally
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Deploy as a mobile-friendly web app
1. Sign in to [Streamlit Community Cloud](https://share.streamlit.io/) using GitHub.
2. Choose **New app**.
3. Select repository **rajatspatanjali-code/gold-astro-intelligence**, branch **main**, and main file **app.py**.
4. Press **Deploy**. Streamlit will build the app using `requirements.txt`.
5. Once deployment completes, open the generated `*.streamlit.app` URL on your phone and use the browser menu **Add to Home screen**.

## Important data notes
- Panchang and planetary calculations use the app's Swiss Ephemeris implementation; it is not a direct Drik Panchang connection.
- Live MCX prices and Angel One SmartAPI are not connected. No broker orders are placed.
- Astro scores and time windows are experimental and are not validated trading predictions. Verify market prices independently.

See [DATA_SOURCES.md](DATA_SOURCES.md) for calculation and source details.
