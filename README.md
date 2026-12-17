# Smart Mandi

Fair, AI-assisted queueing for agricultural mandis. A farmer photographs a crop, the model names it, and the
farmer gets a token with a live position, bay and arrival estimate. Operators run the gate from a control room, and a
public board shows who goes next, in English and Hindi.

**Stack:** React + Vite, FastAPI, PostgreSQL, ONNX Runtime. Deploys to Vercel with Neon Postgres, or runs locally
with Docker Compose.

## What makes it different

| Feature | What it does |
| --- | --- |
| **Fairness engine** | Every vehicle earns 1 point per minute waited. Perishable crops, damp grain and small loads get a capped head start. Because the head start is capped, a vehicle that arrived more than 60 minutes after you can never overtake you. The bound is proved by a test. |
| **Explainable position** | Every token shows the exact sum behind its place: minutes waited plus each bonus. |
| **AI that protects the queue** | Claiming "tomato" earns priority, so the crop photo is checked against the declared crop. On a mismatch the bonus is held until an inspector confirms. |
| **Public audit trail** | Each token has an append-only history. Operator priority requires a written reason, which appears on the public record. |
| **Self-correcting ETAs** | The system compares predicted and actual unloading times, then scales its estimates and shows a realistic range. |
| **Book a quiet hour** | Farmers can reserve an arrival hour, guided by a forecast of waits. |
| **Gate board** | A TV display with LED tokens, a rates ticker and Hindi and English voice announcements. |
| **QR token slip** | Printable, scannable at the gate, and trackable by family members with no login. Public views mask names and vehicle numbers. |
| **Scheduler Lab** | Replays the same synthetic day under FIFO and the fairness engine using your own bays. |
| **Closed training loop** | The operator console exports real finished unloads in the exact format the training script reads. |

Also included: automatic no-show handling, bay rules by crop group and load, daily rates with a value estimate,
analytics with CSV export, installable PWA, and a full English and Hindi farmer interface.

## How the queue works

```
booked ──check in──► waiting ──called──► unloading ──► completed
                        ▲          │
                        └─ missed ─┘   (a second miss closes the token)
```

1. **A token is created** when the farmer submits. "Book an hour" holds no queue place until check-in.
2. **The engine ranks waiting vehicles** by priority score, then gives each the compatible bay that frees up first
   (list scheduling). Compatibility means the crop group and the load fit.
3. **When a bay frees up**, the next vehicle is called automatically. Operators can switch this off and call manually.
4. **If a called vehicle does not arrive** within the grace period, it returns to the queue with a penalty.

The ranking and planning code in [queue_engine.py](backend/app/services/queue_engine.py) is pure, with no database
access, so the live queue and the Scheduler Lab run exactly the same logic.

**Live updates without WebSockets:** Vercel functions cannot hold a socket open, and they have no background
workers. Clients poll a small version counter every 4 seconds and reload only when it moves. Those polls also run
the timeout checks, so no-shows are handled without a worker process.

### Does the fairness engine actually help?

Simulated over 50 random days on the 5 default bays. These are simulations using assumed arrival
patterns and unloading rates, not measurements from a real mandi.

| Load (8 hours) | Perishable wait | Average wait | Longest single wait | Crops past spoilage limit |
| --- | ---: | ---: | ---: | ---: |
| 60 vehicles | **-35%** | +7% | +54% | 0 in both |
| 90 vehicles | **-29%** | +2% | +32% | 0.1 → 0 per day |
| 120 vehicles | **-20%** | +1% | +16% | **11.2 → 6.9 per day (-38%)** |

The trade-off is deliberate. Perishables are protected, the average barely moves, and the worst-case wait for durable
crops grows. It stays bounded by the fairness guarantee, and operators can tune the weights in Settings.

## AI models

Metrics and limits are in [ml/MODEL_CARD.md](ml/MODEL_CARD.md).

- **Crop identification (88.3% on a leak-free test set of 28 crops) and wheat-seed grading:** one MobileNetV3 with two heads, exported to ONNX. The grader cannot detect Poor seeds, so it is only a Good versus Medium hint.
- **Unloading time:** a Random Forest exported to ONNX. It is trained on labelled synthetic data until real unloads are
  available, and the app labels it that way.

To retrain, see [Train the models](#train-the-models).

## Run it locally

With Docker:

```bash
cp .env.example .env
docker compose up --build
```

Open <http://localhost:5173>. The first start applies migrations and seeds bays and sample rates. If you set
`OPERATOR_EMAIL` and `OPERATOR_PASSWORD` in `.env`, the operator account is created too.

Demo tools default to off. Set `DEMO_TOOLS=true` in `.env` to seed simulated farmers, history and live arrivals for a
local demonstration. Existing demo records are retained when demo tools are turned off and remain labelled as demo.
Production startup refuses `DEMO_TOOLS=true`.

### WhatsApp queue notifications

WhatsApp is off by default. For a one-recipient test with Meta's developer test sender, you do not need a production
business account, an approved template, or a public app URL. Add your number as a recipient in Meta's API Setup, use
the test sender's phone-number ID and temporary access token, then set:

```env
APP_ENV=development
WHATSAPP_ENABLED=true
WHATSAPP_TEST_MODE=true
WHATSAPP_TEST_RECIPIENT=+91XXXXXXXXXX
WHATSAPP_PHONE_NUMBER_ID=your_test_phone_number_id
WHATSAPP_ACCESS_TOKEN=your_temporary_access_token
```

Use your Meta test phone-number ID and token for the first two credentials, and use the exact same recipient number
here and on the farmer account in Smart Mandi. Keep the token in your local `.env`; do not commit or share it. Before
testing, send Meta's sample message to that recipient from **API Setup**, then reply to the message from the recipient
phone. This opens Meta's 24-hour customer-service window, during which the app can send ordinary text updates. The app
restricts test sends to `WHATSAPP_TEST_RECIPIENT`, and startup refuses test mode when `APP_ENV=production`.

Start the app and worker with `docker compose up --build`. In the farmer account, opt in under **Alerts**, then submit
a crop while a bay is available to trigger a real queue-call update. Only opted-in, non-demo queue events are eligible.
Meta must accept the request for it to be marked accepted; a delivery receipt webhook is not configured, so the app
cannot confirm final delivery. If the 24-hour window has expired, send the sample message and reply again before
testing.

For a real deployment, set `WHATSAPP_TEST_MODE=false`, configure the production phone-number ID, access token, approved
template name and language, and an HTTPS `PUBLIC_APP_URL`, then enable `WHATSAPP_ENABLED`. The approved template must
have three body parameters in this order: token number (`{{1}}`), update text (`{{2}}`), and public tracking URL
(`{{3}}`). Farmers explicitly opt in or out in **Alerts**. Booking confirmations and reminders (within one hour of the
booked time), approaching-turn, bay-call, completion, and missed-token events use the approved template. The Docker
Compose `notification-worker` runs the queue clock and retries transient API failures. Configure and run a persistent
worker separately before enabling WhatsApp on a non-Compose deployment.

Without Docker (Python 3.12, Node 22, and a running PostgreSQL):

```bash
cd backend && pip install -r requirements.txt
export DATABASE_URL=postgresql://user:pass@localhost:5432/smart_mandi DEMO_TOOLS=true
alembic upgrade head && python -m app.seed --demo
uvicorn app.main:app --port 8000
```

```bash
cd frontend && npm install && npm run dev
```

Run the tests:

```bash
cd backend && pytest
```

With Docker, run `docker compose exec backend pytest` from the repository root.

GitHub Actions runs backend tests, regression training checks, a frontend production build, and browser end-to-end tests
on every push and pull request.

### Browser end-to-end tests

These tests use a separate Compose project, database volume and ports; they do not use the development database.
They require Docker, Node 22 and Playwright's Chromium browser:

```bash
POSTGRES_PORT=15432 BACKEND_PORT=18000 docker compose --env-file .env.example -f docker-compose.yml -f docker-compose.e2e.yml -p smart-mandi-e2e up -d --build --wait db backend
cd frontend
npm ci
npx playwright install chromium
npm run test:e2e
cd ..
POSTGRES_PORT=15432 BACKEND_PORT=18000 docker compose --env-file .env.example -f docker-compose.yml -f docker-compose.e2e.yml -p smart-mandi-e2e down --volumes --remove-orphans
```

In PowerShell, set the ports before running the same Compose commands without the `POSTGRES_PORT=... BACKEND_PORT=...` prefix:

```powershell
$env:POSTGRES_PORT = "15432"
$env:BACKEND_PORT = "18000"
docker compose --env-file .env.example -f docker-compose.yml -f docker-compose.e2e.yml -p smart-mandi-e2e up -d --build --wait db backend
Set-Location frontend
npm ci
npx playwright install chromium
npm run test:e2e
Set-Location ..
docker compose --env-file .env.example -f docker-compose.yml -f docker-compose.e2e.yml -p smart-mandi-e2e down --volumes --remove-orphans
Remove-Item Env:POSTGRES_PORT
Remove-Item Env:BACKEND_PORT
```

## Deploy to Vercel

The project is ready to deploy from the repository root. `vercel.json` builds the frontend and serves the API from
[api/index.py](api/index.py).

1. Add a Postgres database (the Neon integration sets `DATABASE_URL`).
2. Set `APP_ENV=production` and a random `JWT_SECRET_KEY` of at least 32 characters. Set `DEMO_TOOLS=true` only for demos.
3. Deploy, then apply the migrations and seed once from your machine:

```bash
cd backend && DATABASE_URL=<your url> alembic upgrade head
```

```bash
cd backend && DATABASE_URL=<your url> OPERATOR_EMAIL=<email> OPERATOR_PASSWORD=<password> python -m app.seed --demo
```

Leave out `--demo` for a real mandi. It adds simulated farmers and history, which are flagged in the database and in
the analytics screen.

## Train the models

```bash
pip install -r ml/requirements-cv.txt
cd ml/computer_vision
python prepare_data.py --crop-sources <folders> --negatives <folder> --cache <folder> --output manifest.json
python train_vision.py --manifest manifest.json
```

```bash
pip install -r ml/requirements.txt
cd ml/regression
python train.py --csv training-data.csv
```

`training-data.csv` comes from **Analytics → Training data** in the operator console. Without `--csv`, the script
trains on synthetic data and records that in the model file.
The export uses each ETA's original prediction-time inputs; finished unloads recorded before this feature was added
are omitted because their historical inputs cannot be reconstructed reliably.
Real historical training requires at least 30 labeled unloads. The regression trainer only replaces the ONNX model
and its card when the Random Forest's held-out MAE is strictly lower than the mean baseline; otherwise it exits
without changing the existing model files. Synthetic/demo training is exempt from the row minimum.

## Project layout

```
api/                 Vercel entry point
backend/app/
  api/               Routes: public, farmer, admin, auth
  services/          queue_engine (pure logic), queue_service (lifecycle), vision, simulator, analytics
  core/crops.py      Crop catalog: names, perishability, unload rates
  ml_models/         ONNX models and their cards
backend/tests/       API and engine tests
frontend/src/        React app: public, farmer and operator pages, English and Hindi
ml/                  Data preparation and training
```

API documentation is served at `/api/docs`.

## Demo mode

`DEMO_TOOLS=true` adds a one-tap demo farmer and a simulation that keeps the queue moving with nobody at the controls.
Simulated vehicles get called, unload in about two minutes, and new ones arrive. The clock is sped up, but recorded
durations stay realistic so the ETA learning is not skewed. The simulation runs only while someone has a page open,
because serverless functions have no background worker. It never touches real tokens, and it can be stopped from the
control room. Public pages show a "Demo data" label. Keep this off for real use.

## Known limits

- **Real-world accuracy is unproven.** The models were tested on public image datasets, not on photos taken at a mandi.
  See the model card.
- **Moisture cannot be read from a photo.** It remains a manual or sensor reading.
- **WhatsApp sends use the configured Meta template.** No SMS sender or WhatsApp delivery-receipt webhook is included.
- **Login throttling is process-local.** Use a shared rate-limit store before deploying multiple workers or instances.
- **The first request after idle is slow.** A cold start can take 8 to 11 seconds. Normal requests take under a second.
- **Open boards use free-tier compute.** Each open page polls the database every 4 seconds while visible, so a board
  left on all day can use up the Neon free tier.
- **Photos are stored in Postgres** to avoid another service, at about 100 KB each. Move them to object storage at scale.
