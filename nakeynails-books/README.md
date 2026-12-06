# Private accounts page

`index.html` is a sign-in page. Everything it shows is encrypted in `base.enc.json`
(history) and `onward.enc.json` (recent months) and only opens in the browser with the
right username and password. See `build.py` for how the lock works. Nothing readable
is stored in this folder, and the password is not stored anywhere.

Monthly update: `python3 make_onward.py DATA_DIR`, then commit `onward.enc.json`.
