# Agriculture Advisory System

## Overview and abstract

A Flask application that helps decide **which crops suit a field** and **what to do about the coming weather**. You describe the field (location, soil, season, rainfall, irrigation and optionally temperature). A rule-based engine scores 21 crops and shows the reason for every point awarded or withheld. A pluggable weather provider supplies a forecast of up to five days, which a second rule set turns into field suggestions. The project runs without any API key, using clearly labelled sample weather. It offers both a web dashboard and a JSON API, and includes an optional script that asks Claude to explain a result in plain language.

> **Important:** this is decision support built on illustrative data. The crop ranges and sample climate figures are approximations that have **not** been validated by an agronomist or calibrated for any district. Check advice with a local extension service before acting on it.

## Quick start

Requires **Python 3.10 or newer** and an internet connection for the first package install.

```bash
cd agri-advisor
python manage.py run          # use python3 on macOS/Linux if "python" is missing
```

Open <http://127.0.0.1:5000>. The first run creates `.venv` and installs dependencies.

To preview the output without running anything, open [`samples/sample_result.html`](samples/sample_result.html) in a browser.

| Task | Command |
|---|---|
| Run the web app (development server) | `python manage.py run` |
| Run with the Waitress production server | `python manage.py run --production` |
| Run the tests | `python manage.py test` |
| Regenerate the sample output | `python manage.py sample` |
| Ask Claude to explain a recommendation | `python manage.py explain` (needs an Anthropic key) |
| Only create the environment | `python manage.py setup` |

## Manual setup (alternative)

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python run.py
python -m pytest
```

## Features

- **Crop recommendations:** 0–100 score, rating, per-factor breakdown, and a reason for every crop ruled out.
- **Weather suggestions:** drainage, spraying, irrigation, heat, cold and frost, disease and wind rules, each showing the data that triggered it.
- **Dashboard:** input form with validation, live weather preview, recent results, printable result page, light and dark themes, phone layout.
- **Weather page:** advice for any location without running a recommendation.
- **History:** saved in SQLite, with pagination, delete and clear.
- **How it works page:** weights, thresholds and the crop table, read from the running code and data.
- **REST API** with consistent JSON errors.
- **Operations:** input validation, CSRF protection on forms, security headers, rotating logs with request IDs, forecast caching, graceful handling of weather outages.
- **Claude integration:** `scripts/claude_explain.py`.

## Architecture

```
Browser / API client
        │
   routes/  (web.py: HTML pages, api.py: JSON)
        │        validation.py checks all input
   services/advisory.py  ── orchestrates one report
        ├── recommendation.py   crop scoring        ← data/crops.json
        ├── weather/            provider + cache    ← data/locations.json (sample)
        ├── suggestions.py      forecast → advice
        └── history.py          SQLite
```

Routes handle HTTP only. Business logic lives in services, which do not depend on Flask. The application factory (`create_app`) builds each service once.

```
agri-advisor/
├── manage.py               one-command task runner
├── run.py                  starts the server
├── requirements.txt        pinned direct dependencies
├── pytest.ini
├── .env.example            every setting, documented
├── app/
│   ├── __init__.py         application factory
│   ├── config.py           environment-based settings
│   ├── errors.py           exceptions and error handlers
│   ├── logging_config.py
│   ├── security.py         CSRF and response headers
│   ├── validation.py
│   ├── routes/             web.py, api.py
│   ├── services/
│   │   ├── advisory.py, recommendation.py, suggestions.py
│   │   ├── history.py, models.py, reference_data.py
│   │   └── weather/        base.py, mock.py, openweathermap.py, service.py
│   ├── data/               crops.json, locations.json, options.json
│   ├── templates/          HTML (Jinja)
│   └── static/             css/style.css, js/app.js
├── scripts/                claude_explain.py, build_sample_output.py
├── samples/                sample_result.html, sample_api_response.json
└── tests/
```

`instance/` (history database and logs) is created on first run.

## Configuration

All settings are optional environment variables. To set them in a file, copy `.env.example` to `.env`. Variables already set in your shell take priority.

| Variable | Default | Purpose |
|---|---|---|
| `WEATHER_PROVIDER` | `auto` | `auto`, `mock` or `openweathermap` |
| `OPENWEATHER_API_KEY` | empty | Enables live weather |
| `WEATHER_TIMEOUT_SECONDS` | `8` | Timeout per weather request |
| `WEATHER_CACHE_SECONDS` | `600` | How long a forecast is reused |
| `HOST` / `PORT` | `127.0.0.1` / `5000` | Listen address |
| `SECRET_KEY` | random per start | Signs session cookies; set it in production |
| `FLASK_DEBUG` | `0` | `1` enables the debugger (never on a shared network) |
| `LOG_LEVEL` | `INFO` | Python log level |
| `HISTORY_DB_PATH` | `instance/history.db` | SQLite file |
| `ANTHROPIC_API_KEY` | empty | Used only by the Claude script |
| `ANTHROPIC_MODEL` | `claude-sonnet-5-5` | Model used by the Claude script |

No secrets are stored in the source code, and `.env` is git-ignored. If port 5000 is busy (on macOS, AirPlay Receiver often uses it), set `PORT=5001`.

### Adding a weather API key

1. Create an account at <https://openweathermap.org> and copy an API key. A new key may take a while to activate. Check the current plan terms and limits there.
2. Put `OPENWEATHER_API_KEY=your-key` in `.env`.
3. Restart the app. With `WEATHER_PROVIDER=auto`, the footer now reads "OpenWeatherMap".

The app uses the [Geocoding API](https://openweathermap.org/api/geocoding-api) and the [5 day / 3 hour forecast](https://openweathermap.org/forecast5). Locations may be written as `Pune` or `Pune, IN`; the first geocoding match is used, so check the place name shown with the forecast.

**Fallback behaviour:** sample data is used when no key is configured. If a key *is* configured and the service fails, the app does **not** substitute sample data. Crop scoring still works and the weather section says it is unavailable, so invented weather is never mistaken for a live forecast.

### Adding another weather provider

1. Subclass `WeatherProvider` in `app/services/weather/base.py` and implement `get_forecast(location, days)`, returning a `Forecast`.
2. Raise `LocationNotFoundError` or `WeatherProviderError` on failure.
3. Register it in `build_weather_service` in `service.py`.

## API reference

Base path `/api/v1`. There is no authentication.

| Method and path | Description |
|---|---|
| `GET /health` | Status and active weather provider |
| `GET /options` | Soil types, seasons, irrigation levels, sample locations |
| `GET /crops` | Crop knowledge base |
| `POST /recommendations` | Create a report (`201` if saved, `200` if `save` is false) |
| `GET /weather?location=Pune&days=3` | Forecast and suggestions (`days` 1–5, default 5) |
| `GET /history?page=1&per_page=10` | Saved reports (`per_page` up to 50) |
| `GET /history/<id>` | One saved report |
| `DELETE /history/<id>` | Delete it (`204`) |

### `POST /recommendations`

| Field | Required | Rules |
|---|---|---|
| `location` | yes | 2–80 characters |
| `soil_type` | yes | `alluvial`, `black`, `red`, `laterite`, `loamy`, `sandy`, `clay`, `silty` |
| `season` | yes | `kharif`, `rabi`, `zaid` |
| `rainfall_mm` | yes | 0–5000, expected total over the growing season |
| `temperature_c` | no | -10 to 55, mean for the season |
| `irrigation` | no | `none` (default), `limited`, `full` |
| `top_n` | no | 1–10, default 5 |
| `save` | no | boolean, default `true` |

Unknown fields are rejected, so typos do not pass silently.

```bash
curl -X POST http://127.0.0.1:5000/api/v1/recommendations \
  -H "Content-Type: application/json" \
  -d '{"location":"Pune","soil_type":"black","season":"kharif","rainfall_mm":700,"irrigation":"limited","top_n":1}'
```

On Windows PowerShell:

```powershell
$body = @{location="Pune"; soil_type="black"; season="kharif"; rainfall_mm=700; irrigation="limited"} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5000/api/v1/recommendations -ContentType "application/json" -Body $body
```

Response (shortened; the weather values depend on the date and provider; a full example is in [`samples/sample_api_response.json`](samples/sample_api_response.json)):

```json
{
  "id": 1,
  "input": {"location": "Pune", "soil_type": "black", "season": "kharif",
            "rainfall_mm": 700.0, "temperature_c": null, "irrigation": "limited"},
  "temperature_used_c": 25.7,
  "temperature_source": "typical kharif temperature for Pune (sample climate table)",
  "recommendations": [
    {
      "crop_id": "cotton", "name": "Cotton", "category": "Fibre",
      "score": 100.0, "rating": "Highly suitable", "score_capped": false,
      "breakdown": [
        {"factor": "soil", "points": 30.0, "max_points": 30,
         "reason": "Black (regur) soil is preferred for this crop."}
      ],
      "duration_days": "160-200",
      "tip": "Scout weekly for bollworms and sucking pests.",
      "excluded_reason": null
    }
  ],
  "suitable_count": 15,
  "excluded": [{"crop_id": "wheat", "name": "Wheat", "reason": "Not normally grown in Kharif."}],
  "weather": {
    "location": "Pune", "provider": "mock", "is_sample": true,
    "days": [{"date": "2026-07-15", "temp_min_c": 21.0, "temp_max_c": 28.5, "humidity_pct": 81,
              "rainfall_mm": 16.8, "rain_probability": 0.8, "wind_kmh": 8.3, "condition": "Rain"}],
    "suggestions": [
      {"severity": "watch", "category": "spraying", "title": "Delay spraying and top-dressing",
       "message": "Rain in the next two days could wash off sprays and leach fertiliser.",
       "trigger": "next 2 days: 17 mm, up to 80% chance of rain"}
    ]
  },
  "weather_error": null
}
```

### `GET /weather`

```bash
curl "http://127.0.0.1:5000/api/v1/weather?location=Pune&days=1"
```

```json
{
  "location": "Pune", "provider": "mock", "is_sample": true,
  "days": [{"date": "2026-12-06", "temp_min_c": 11.3, "temp_max_c": 31.3, "humidity_pct": 53,
            "rainfall_mm": 0.0, "rain_probability": 0.03, "wind_kmh": 14.4, "condition": "Sunny"}],
  "suggestions": [
    {"severity": "watch", "category": "irrigation", "title": "Dry spell: plan irrigation",
     "message": "Check soil moisture and irrigate crops at sensitive stages. Mulch to reduce evaporation.",
     "trigger": "0.0 mm over the 1-day outlook with highs to 31 °C"}
  ]
}
```

### `GET /history`

```json
{"items": [{"id": 1, "created_at": "2026-12-06T01:18:46+00:00", "location": "Pune",
            "soil_type": "black", "season": "kharif", "rainfall_mm": 700.0,
            "top_crop": "Cotton", "top_score": 100.0}],
 "page": 1, "per_page": 10, "total": 1}
```

### Errors

```json
{"error": {"code": "validation_error", "message": "Please correct the highlighted fields.",
           "details": {"soil_type": "Soil type must be one of: alluvial, black, red, laterite, loamy, sandy, clay, silty."}}}
```

| Status | Meaning |
|---|---|
| 400 | Body is not a JSON object |
| 404 | Unknown route, record or location |
| 413 | Body larger than 64 KB |
| 415 | Content type is not JSON |
| 422 | Validation failed (see `details`) |
| 502 | Weather provider failed |
| 500 | Unexpected error (details are logged, not returned) |

## Recommendation logic

Implemented in `app/services/recommendation.py`.

| Factor | Points | How it is scored |
|---|---|---|
| Soil | 30 | preferred 100%, tolerated 60%, unlisted 0% |
| Season | 25 | main season 100%, possible season 60%, otherwise excluded |
| Water | 25 | trapezoid over `[min, opt_low, opt_high, max]` mm |
| Temperature | 20 | trapezoid over `[min, opt_low, opt_high, max]` °C |

**Trapezoid:** full fit inside the optimal band; falling linearly to 40% at `min` or `max`; then to zero a further margin beyond (30% of the limit for water, 4 °C for temperature).

**Irrigation:** only fills a shortfall below `opt_low`. `limited` adds up to 250 mm; `full` adds whatever is needed. It never increases excess rainfall.

**Hard rules:** a crop is excluded if it is out of season, has zero water or temperature fit, or totals below 50. An unlisted soil caps the score at 55.

**Ratings:** 80+ Highly suitable, 65–79 Suitable, 50–64 Marginal. Ties are listed alphabetically.

**Temperature used**, in order of preference:
1. the value you enter;
2. the seasonal mean from the sample climate table, for the cities in `locations.json`;
3. the live forecast average, only if the chosen season is under way (never sample forecasts);
4. a generic default: kharif 28 °C, rabi 19 °C, zaid 31 °C.

The result always states which source was used.

**Worked example:** wheat on loamy soil in rabi, 80 mm rain, limited irrigation, 18 °C. Soil 30, season 25, temperature 20. Water is 80 + 250 = 330 mm, between wheat's minimum (300) and optimal low (400): fit = 0.4 + 0.6 × 30/100 = 0.58, giving 14.5 of 25. **Total 89.5.**

### Weather suggestion rules

| Rule | Fires when (thresholds in `suggestions.py`) |
|---|---|
| Heavy rain (warning) | any day ≥ 50 mm, or outlook total ≥ 100 mm |
| Delay spraying (watch) | next 2 days ≥ 10 mm, or ≥ 70% chance of rain |
| Dry spell (watch) | total < 5 mm and a high ≥ 30 °C |
| Heat stress (warning) | a high ≥ 38 °C |
| Frost (warning) / cool nights (watch) | a low ≤ 4 °C / ≤ 10 °C |
| Fungal disease (watch) | mean humidity ≥ 80% and mean temperature 18–32 °C |
| Strong wind (watch) | wind ≥ 30 km/h |
| Favourable (info) | nothing else fired |

### Extending it

- **Add or tune a crop:** edit `app/data/crops.json`. It is validated at start-up.
- **Add a city:** add monthly values to `app/data/locations.json`.
- **Add a soil type:** add it to `options.json`, then reference it from crops.
- **Add a factor** (for example soil pH): add a method and weight in `recommendation.py` (weights must total 100), then update `FieldInput`, validation and the form.
- **Add a weather rule:** add a condition in `suggestions.py` and a test.

Restart the app after editing data files.

## Using the system with Claude

The scoring engine decides; Claude only explains. This keeps rankings repeatable and auditable.

### 1. Integration script (Anthropic API)

Create an API key in the [Claude Console](https://platform.claude.com/). API use is billed per token, separately from a Claude chat subscription.

```bash
export ANTHROPIC_API_KEY="your-key"       # PowerShell: $env:ANTHROPIC_API_KEY="your-key"
python manage.py explain
```

You can also put the key in `.env`.

```bash
# See exactly what would be sent, without a key or a charge
python manage.py explain --dry-run

# Your own field
python manage.py explain --location Ludhiana --soil alluvial --season rabi --rainfall 100 --irrigation full

# Ask a follow-up style question
python manage.py explain --question "Explain this in Hindi, in five short sentences."

# Take the report from a running server instead of computing it in-process
python manage.py explain --url http://127.0.0.1:5000
```

The core of the integration:

```python
client = anthropic.Anthropic()                    # reads ANTHROPIC_API_KEY
response = client.messages.create(
    model="claude-sonnet-5-5",
    max_tokens=8000,
    output_config={"effort": "low"},
    system=SYSTEM_PROMPT,                         # "use only the facts in the report..."
    messages=[{"role": "user", "content": build_prompt(report)}],
)
text = "\n".join(b.text for b in response.content if b.type == "text")
```

The system prompt tells Claude to use only facts in the report, not to re-rank crops, to flag sample weather and to avoid inventing chemicals or doses. These instructions reduce errors but cannot guarantee them, so review explanations before passing them to farmers.

To use a different model, set `ANTHROPIC_MODEL` (see the [models list](https://platform.claude.com/docs/en/models/overview)). Older models may not accept the `effort` setting. The report, including the location typed, is sent to Anthropic.

### 2. Claude chat app (no code)

Open `samples/sample_api_response.json` (or save your own API response), attach it to a chat and ask, for example:

> Explain these crop recommendations to a farmer in simple language. Use only what is in the file, and say if the weather is sample data.

### 3. Extending the project with Claude

With Claude Code or the chat app, share `recommendation.py`, `crops.json` and the tests, then ask for a specific change, such as "add a soil pH factor, keep weights at 100, and add tests". Run `python manage.py test` afterwards and have an agronomist check any new crop values.

## Testing

```bash
python manage.py test
```

The tests cover the scoring curve and hard rules, irrigation, both weather providers, API-key leak protection, every suggestion rule, API validation and errors, web form flows, CSRF, escaping, and the Claude script's response handling. They need no network or keys: OpenWeatherMap and Claude are replaced with fakes. Compatibility with the real services therefore still needs a one-off check with your own keys.

## Assumptions

Where the requirements were silent, these defaults were chosen:

- South Asian cropping calendar: kharif (Jun–Oct), rabi (Nov–Mar), zaid (Apr–May), with Indian sample cities.
- Metric units and an English interface.
- Rainfall is the expected season total entered by the user; a short forecast cannot supply it.
- OpenWeatherMap as the live provider.
- Single-user or trusted local use, with SQLite and no accounts.

## Limitations

- Crop and climate values are illustrative and not validated.
- Only four factors are scored. Soil pH and nutrients, pests, market prices, rotation, crop duration against season length, and rainfall timing are ignored.
- Many crops can tie at 100 under good conditions; the score is suitability, not expected yield or profit.
- Forecasts cover at most five days. With OpenWeatherMap the first and last day can be partial, so their totals may read low.
- No authentication or rate limiting. History is shared by everyone who can reach the server, and anyone with access can delete it. Add both, plus HTTPS, before exposing it to a network.
- The forecast cache is in memory and per process.

## Possible extensions

Locally calibrated datasets, soil-test inputs, crop rotation advice, seasonal climate outlooks, user accounts, SMS or WhatsApp alerts, translated interface, CSV export, and a container image for deployment.
