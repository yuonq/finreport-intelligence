# Deploy a public demo (Streamlit Community Cloud)

Free hosting for public Streamlit apps. The repository is already deploy-ready: `requirements.txt` sits at the root,
`.streamlit/config.toml` holds the theme and static font serving, and the sample dataset ships in `datapack/`.

1. Sign in at <https://share.streamlit.io> with your GitHub account and allow access to the repository.
2. Click **Create app → Deploy a public app from GitHub** and fill in:
   - Repository: `yuonq/finreport-intelligence`
   - Branch: `main`
   - Main file path: `app/streamlit_app.py`
   - App URL: pick a short subdomain, for example `finreport-intelligence`
3. Open **Advanced settings** and choose **Python 3.13** (3.11 or 3.12 also work). Leave secrets empty: the app runs
   fully offline, and the optional Gemini assistant stays off without a key.
4. Click **Deploy**. The first build installs the dependencies and takes 3–5 minutes.
5. Copy the app URL and add it to the README under the title, for example:
   `**Live demo:** https://finreport-intelligence.streamlit.app`

## Notes

- **Sleeping apps.** Free apps sleep after a period without visitors; the next visitor wakes them in about 30 seconds.
  Open the demo yourself before sending the link to a recruiter.
- **Decision log.** Accept/reject decisions are written to `outputs/decision_log.csv` on the server and are lost when the
  app restarts, which is fine for a demo.
- **Deep links.** `?page=alerts`, `?page=company` and the other page slugs work on the hosted app too, so you can link
  straight to a screen.
- **Updates.** Every push to `main` redeploys the app automatically.
