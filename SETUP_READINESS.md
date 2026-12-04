# Release candidate — 4 December 2026

Branch `demo-live-automation` in frontend, backend and customer-worker repositories.
Not deployed to production: Oracle host-key identity changed and has not been
verified through its console. The user supplied a local SSH-key path and confirmed
the public IP, but did not yet provide trusted confirmation of the host fingerprint.
Do not disable StrictHostKeyChecking or send worker credentials to that host yet.

Implemented in this candidate:
- Two signup options: 7-day Demo and Live. No payment gateway or paid-access gate.
- The Demo clock starts at verified account creation and is enforced by PostgreSQL
  timestamps on every authenticated request, including already-issued tokens.
- API connection mode is server-selected from the account type and RSA-encrypted
  to the worker. Demo uses https://demo-fapi.binance.com; Live uses fapi.binance.com.
  A Demo engine is forced to testnet even if an explicit live-switch is requested.
- Both saved API connections automatically make an account eligible for a private
  workspace. Capital is required only to Start, not to prepare that workspace.
- Idempotent desired-state reconciliation, persisted worker ownership and credential
  versions keep normal provisioning automatic. Duplicate workers cannot claim the
  same account; ownership recovery is intentionally not an unsafe automatic takeover.
- Engine capacity is bounded by MAX_ENGINES (default 1 for the small pilot VM).
  Prepared workspaces can queue Start until a slot is available. This is not a
  guarantee that the current free VM supports 100 concurrently trading customers.
- Demo access ends at seven days. The API sweeps expired Demo users every minute
  while running and on startup; FK cascades remove app credentials, profiles, OTPs,
  snapshots and temporary connection jobs. Anonymous, worker-scoped cleanup jobs
  persist only until the owning worker acknowledges deleting its local state.
- Demo engine watchdog exits at its deadline; it never places real-money trades.
- Provider backups, email delivery records and Binance-side account/history data
  are outside application cascade deletion and follow their separate retention.
  If a service is down, deletion catches up on recovery; no exact-time physical
  purge of every copy is claimed.
- Real local PostgreSQL/HTTP integration test covers signup, OTP, both account types,
  no-payment access, RSA job handoff, automatic workspace eligibility before capital,
  duplicate-worker exclusion, expiry, cascade deletion and Live-account preservation.
  Email and exchange providers are simulated. No live orders were placed.
- Python: 99 tests, 98 passed / 1 intentional old-dashboard skip. Frontend: 1,000
  simulated page lifecycles, inline-script checks, Demo countdown and expiry logout;
  Demo and Live signup layouts were also checked in Chrome.
- Backend dependencies updated, including Zod 4 migration; npm audit: 0 known issues.
- CI runs real PostgreSQL integration tests on Node 22/24 plus worker/interface tests.

Still required before production deployment:
1. Verify the Oracle host fingerprint via a trusted console and establish access.
2. Deploy the new backend and matching worker together; verify RSA/token configuration,
   worker ID, state permissions, maintenance loop and actual service heartbeats.
3. Perform real email delivery and Binance Demo/Testnet acceptance tests, including
   expiry/cleanup and safe order recovery, before enabling any execution.
4. Complete shared market-data/request-budget work and capacity/load testing before
   increasing concurrent trading capacity. Keep the original tradebot untouched.

## Historical October status (superseded by this candidate)

The new API-only interface and customer backend are deployed. Not ready for live trading.

Implemented and tested locally:
- Separate API-only setup and trading pages; capital is configured only on the trading page.
- Explicit Continue button after both verified, encrypted connections exist, independent of capital.
- Saved credentials are masked placeholders; later replacement is available in Settings.
- Clean form-level errors and account-ID validation prevent confusing login IDs with API keys.
- Encrypted replacement credentials; no saved secrets returned to the browser.
- Replacement denied while running, positions open, heartbeat stale, or credential acknowledgement mismatched.
- Failed verification preserves the working connection; transactional guard rechecks after verification.
- Worker rotates a flat account automatically; preserves old exit monitoring when positions remain open.
- Snapshot credential versions prevent stale key generations reporting ready.
- Per-customer failure handling retains last-known positions and redacts exception messages.

Tests: 94 Python tests run, 93 passed and one old-dashboard test skipped.
Worker stress: 100 mocked customer accounts / 1,000 snapshots, plus failure isolation and rotation.
Backend: 500 mocked customers / 1,000 HTTP operations, 25 concurrent requests per batch,
with real RSA encryption/decryption but mocked database and exchange verification.
Additional worker API tests cover token auth, paid access, tenant scoping, stale versions,
heartbeat freshness, malformed input and pause/stop safety.
Frontend: 1,000 mock-DOM portal lifecycles plus Settings and replacement interaction tests.
Browser rendering and interactions were also checked on desktop and phone-sized views
using a clearly labelled local fake API: independent saves, validation, masking,
Continue navigation, Settings and cancellation. Published assets were checked, and
the protected live page correctly redirects an unauthenticated browser to login.
These are NOT production load, real PostgreSQL concurrency, payment,
testnet order or live-money acceptance tests. They do not establish 100-customer VM capacity.

Read-only live checks:
- Backend /health returns ok=true, paypalConfigured=false, phoneOtpConfigured=false.
- Vercel production now serves the new API-only portal and separate trading page.
- Render production revision 62fafa1 runs encrypted Oracle account loading with the previous
  Binance ban deadline preserved; its production /health response confirms that revision.
- Backend dependency audit reports zero known vulnerabilities after updating proxy-addr.
- Authenticated /worker/accounts check from the new Oracle VM returns HTTP 200.
- Oracle zukunft-customers-01: worker inactive, disabled, EXECUTION_ENABLED=false.
- The separate read-only zukunft-verifier service is active/enabled on Oracle release
  8e6ce41, with no restart failures after correcting its encryption directory access.
- Backend CI passed; queue tests cover worker authentication, RSA encryption, one-time
  claiming, preserved cooldown, completion cleanup and timeout cleanup.
- Real-key verification remains untested until the current ban expires and the user
  adds the customer server IP to the Binance key's trusted-IP list.
- Connection UX now uses Connect Binance: a successful signed account-info request
  connects the account, saves encrypted keys and displays a timestamped wallet/available
  balance summary. Readable accounts with canTrade=false may connect; bot start is denied.
  No separate Verify button. Cooldown retry-date parsing was fixed and regression-tested.
- Existing tradebot VM/repository unchanged.

Before user end-to-end testing:
1. Complete a real paid test user's API verification after the recorded cooldown
   expires (2026-10-10 20:50:43 UTC). Verification now uses an authenticated encrypted
   job queue consumed by the separate read-only Oracle verifier, not Render egress.
   Add customer VM outbound IP 137.23.35.138 to the Binance key's trusted IP list.
   The verifier checks only time/account endpoints, serializes requests, persists
   418/429 cooldown across restarts, and never loads the trading engine.
   Temporary unverified ciphertext is deleted after completion, timeout or expiry.
   This does NOT yet provide shared request budgeting for trading engine processes
   or shared market WebSockets; live trading remains disabled pending that work.
2. Enable only read-only customer-worker monitoring after inspecting its release/configuration.
3. Configure PayPal for a sandbox payment test (normal customer onboarding needs this).
4. Confirm real encrypted API handoff, worker version acknowledgement and exchange snapshots.
5. Verify database transactions and recovery on the deployed setup with the paid test account.
6. Complete Binance request budgeting/websocket work, worker ownership/leases, full trade
   metadata projection and supervised testnet order/recovery tests before enabling execution.

Never enable live execution merely because these mock stress tests passed.
