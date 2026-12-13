# Data-source and integration status

## Astronomical calculations
- The app computes geocentric sidereal positions with the installed Swiss Ephemeris Moshier ephemeris and Lahiri ayanamsa.
- The fixed Gold MCX reference chart is transcribed from the user's AstroSage PDF, page 3. It is intentionally kept separate from daily transit calculations.
- Daily tithi, yoga, karana and Moon nakshatra are evaluated at the calculated local sunrise for the reference location (Mumbai, matching the birth-chart location). The transit table is evaluated at 12:00 IST.
- The app now also requests a date-specific independent comparison from the public Kundli Studio API (`/gochara` and `/panchang`) using Lahiri settings, the fixed chart's birth details (10-Nov-2003, 09:00:02 IST, Mumbai) and Mumbai coordinates. The `/gochara` endpoint compares each selected date's transit against a chart calculated from those same birth details. The external response is shown separately and does not overwrite the Swiss Ephemeris result or the fixed natal chart. Responses are cached for six hours; failures are shown and the local calculation remains available. This is not a Drik Panchang connection. Do not label it as Drik-sourced or scrape Drik Panchang. Sources: https://www.kundli.studio/api-mcp

## Market data
- No MCX price is fabricated or inferred from the astrology score.
- Angel One SmartAPI supports MCX market-data quotes and WebSocket streaming, but requires the user's own API key and authenticated Angel One session. The app currently does not log in to a broker or fetch live prices.
- To add a read-only SmartAPI feed, configure the API key/client credentials securely in Streamlit secrets and resolve the exact active MCX Gold contract from the current Angel One instrument master. Never commit API keys, PINs, TOTP seeds, JWTs or feed tokens to Git.
- No orders are placed by this app.

## Trading and validation
- The score and time windows are experimental astrology hypotheses, not statistically validated market predictions.
- No guaranteed entry, stop-loss, target, position size or execution instruction is produced.
- Before considering any strategy, use several years of correctly mapped MCX contract OHLCV data, account for rollovers, expiry, holidays, transaction costs and slippage, then perform walk-forward and out-of-sample testing.
