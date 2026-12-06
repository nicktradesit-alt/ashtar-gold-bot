# Seller checklist: turning ASHTAR into a product people can buy

## 1. Legal first (blocking)

Read `docs/legal/README.md` and book a lawyer who knows CFTC/NFA rules. Settle these before
taking a single payment:
- who you can sell to (non-US buyers only?);
- whether you need to register as a trading advisor;
- the affiliate link;
- the terms, refund and risk-disclosure wording.

## 2. License keys (one time, ~5 minutes)

On your own computer, in the repo folder:

```
python scripts/license_tool.py init --private ~/ashtar-license-private.key
```

1. Paste the printed public key into `src/ashtar_bot/resources/license_public_key.txt` and
   commit it. From then on, builds need a license key.
2. Back up `~/ashtar-license-private.key`. Never upload or share it; anyone with it can make
   keys.

For each sale:
```
python scripts/license_tool.py make --private ~/ashtar-license-private.key --email buyer@example.com
```

## 3. Payments

Use a store that handles card payments and sales tax/VAT for digital products (for example
Lemon Squeezy, Paddle or Gumroad). Each sale emails you; you send the buyer their key and the
download link. Many stores can also send a key automatically.

## 4. Builds

- **On demand:** GitHub → Actions → "Desktop app builds" → Run workflow. The Windows and Mac
  zips appear under the run's Artifacts.
- **Release:** push a tag such as `v0.1.0` to publish a GitHub Release with both zips.
- **Code signing removes the "unknown developer" warnings:**
  - Apple Developer Program: about $99 a year.
  - Windows: a code-signing certificate, typically a few hundred dollars a year.
  - Add the certificate secrets listed in `.github/workflows/desktop.yml`; signing turns on by
    itself.

## 5. Before the first sale

- Run the app yourself on a demo account for at least a few days, and compare the trade log
  with the backtest.
- Get the legal pages finalised and put them on the sales page.
- Marketing: no profit promises. Any backtest numbers must say they're hypothetical, with the
  disclaimer from the app.
- Set up a support email.
