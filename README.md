# Resume Tailor (India & Morning-IST Remote)

Mobile-friendly resume tailoring tool for **India** and **6:00 AM – 3:00 PM IST** remote target markets (Australia, Singapore, Malaysia/HK/Philippines, Japan/South Korea, New Zealand, SE Asia).

## Use on Your Phone via GitHub Pages (No PC Needed)

1. Push this repo to GitHub (recommended: **Private** repository, or keep `profile.local.json` and `.env` ignored).
2. Enable **Settings → Pages → Deploy from branch (`main` / `(root)`)**.
3. Open your GitHub Pages URL on your phone:
   - Open **Optional: LinkedIn / Portfolio / Gemini AI Key**.
   - Paste your private profile JSON and click **Save to Browser** (stays strictly in your phone's `localStorage`).
   - Optionally paste your Gemini API key (stays in your phone's `localStorage` and calls Gemini directly from the browser).
   - Use **Print / Save PDF** to save a clean 1-page PDF on iOS/Android.

## Run Locally on PC (Optional Full PDF Server)

```powershell
python app.py
```

Open `http://localhost:786` on your PC or `http://<YOUR-LAN-IP>:786` on your phone.

> If your phone cannot reach the LAN URL, allow inbound TCP port `786` on Private networks in Windows Defender Firewall.

## Privacy Before Pushing to GitHub

- `profile.local.json`, `PDF/`, `*.pdf`, and `.env` are in `.gitignore` so personal resume data and API keys are **never** committed.
- Use `profile.example.json` as the safe template in Git.
