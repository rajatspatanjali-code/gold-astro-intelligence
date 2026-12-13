GOLD ASTRO INTELLIGENCE — MCX (MOBILE-FRIENDLY WEB APP)

मोबाइल पर चलाने का आसान तरीका:
- इस प्रोजेक्ट को Streamlit hosting (जैसे Streamlit Community Cloud) पर deploy करें.
- Deploy होने के बाद Android फोन में Chrome से उसका HTTPS web address खोलें.
- Chrome के ⋮ मेन्यू में 'Add to Home screen' चुनें.
- होम स्क्रीन पर बने आइकन से ऐप सीधे खुल जाएगा.

यह APK नहीं है और अभी native Android app / पूर्ण offline PWA नहीं है.
इसे चलाने के लिए इंटरनेट और deployed Streamlit server चाहिए.

लोकल कंप्यूटर पर चलाने के लिए:
1) Python 3.10+ install करें.
2) इस folder में terminal खोलें.
3) चलाएँ:
   pip install -r requirements.txt
   streamlit run app.py

मुख्य आधार:
- AstroSage Gold Mcx PDF के पेज 2-3 से fixed natal data.
- Swiss Ephemeris Moshier calculations, Lahiri sidereal mode.
- India Standard Time; MCX session close चुनने का विकल्प (11:30 PM या 11:55 PM).
- मोबाइल स्क्रीन के लिए compact responsive layout.

महत्वपूर्ण सीमाएँ:
- यह research prototype है, प्रमाणित price-prediction engine नहीं.
- Astro scores केवल परीक्षण योग्य ज्योतिषीय परिकल्पनाएँ हैं; buy/sell windows को guaranteed signal न मानें.
- Live MCX price feed, volume, news, contract expiry, exchange holidays या broker execution शामिल नहीं हैं.
- Price targets, stop-loss या position sizing नहीं देता.
- इसे अकेले देखकर ट्रेड न करें. कई वर्षों के MCX OHLCV data पर backtest और out-of-sample validation जरूरी है.
- Weekend rows हटते हैं, लेकिन exchange holidays स्वतः detect नहीं होते.

लाइसेंस नोट:
Swiss Ephemeris dual-licensed है (AGPL या Professional License). सार्वजनिक hosting/redistribution से पहले आधिकारिक license terms पढ़ें और उनका पालन करें.
