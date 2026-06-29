"""A trimmed but structurally faithful NSE option-chain payload for tests."""

SAMPLE_PAYLOAD = {
    "records": {
        "expiryDates": ["03-Jul-2026", "10-Jul-2026"],
        "timestamp": "28-Jun-2026 15:30:00",
        "data": [
            {
                "strikePrice": 18000,
                "expiryDate": "03-Jul-2026",
                "CE": {
                    "openInterest": 1200,
                    "changeinOpenInterest": 150,
                    "totalTradedVolume": 5000,
                    "impliedVolatility": 12.5,
                    "lastPrice": 320.5,
                    "change": 10.2,
                    "bidQty": 50,
                    "bidprice": 319.0,
                    "askQty": 75,
                    "askPrice": 321.0,
                    "underlyingValue": 18250.75,
                },
                "PE": {
                    "openInterest": 800,
                    "changeinOpenInterest": -40,
                    "totalTradedVolume": 3200,
                    "impliedVolatility": 13.1,
                    "lastPrice": 95.0,
                    "change": -5.5,
                    "bidQty": 30,
                    "bidprice": 94.0,
                    "askQty": 40,
                    "askPrice": 96.0,
                    "underlyingValue": 18250.75,
                },
            },
            {
                "strikePrice": 18500,
                "expiryDate": "03-Jul-2026",
                # Only a CE leg here to exercise the "missing PE" path.
                "CE": {
                    "openInterest": 2100,
                    "changeinOpenInterest": 300,
                    "totalTradedVolume": 8000,
                    "impliedVolatility": 11.8,
                    "lastPrice": 120.0,
                    "change": 4.0,
                    "bidQty": 10,
                    "bidprice": 119.0,
                    "askQty": 20,
                    "askPrice": 121.0,
                    "underlyingValue": 18250.75,
                },
            },
        ],
    },
    "filtered": {},
}
