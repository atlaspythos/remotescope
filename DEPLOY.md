# RemoteScope — $0 Automated Deployment Guide

RemoteScope runs **24/7 for $0/month** using GitHub Actions + GitHub Pages. After one 3-minute setup, it automatically fetches 5 public remote job boards every morning at `08:00 UTC`, deduplicates listings, regenerates `index.html`, `feed.xml` (RSS), `data/jobs.json`, and `sitemap.xml`, and deploys the updated site.

## 1. Deploy Free on GitHub Pages
1. Create a public GitHub repository named `remotescope`.
2. Push this entire folder (including `.github/workflows/daily-digest.yml`) to the `main` branch.
3. Open **Settings → Pages → Build and deployment → Source** and select **GitHub Actions**.
4. Open the **Actions** tab, select **Daily Remote Jobs Digest**, and click **Run workflow** once to trigger your first live build.
5. Your site will be live at `https://YOUR-USERNAME.github.io/remotescope/` (and automatically rebuilt every day at `08:00 UTC`).

> Note: Keep your repo **public** to get unlimited free GitHub Actions minutes and free GitHub Pages hosting.

## 2. Update Your Live URL (SEO & RSS)
Replace `https://your-username.github.io/remotescope` in:
- `config.json` (`siteUrl`)
- `robots.txt` (`Sitemap:` line)

Submit `https://YOUR-USERNAME.github.io/remotescope/sitemap.xml` once inside **Google Search Console** (free).

## 3. Connect $0 Automated Monetization
Edit `config.json` (no code edits required):
- **Automated Weekly Newsletter ($0):** Point MailerLite, Beehiiv, or Substack RSS-to-email at `https://YOUR-USERNAME.github.io/remotescope/feed.xml`. Set `monetization.newsletter.enabled = true` and drop in your signup link.
- **Featured Resource / Affiliate / Cross-Sell:** Set `monetization.sponsor.enabled = true` to promote your own digital product (e.g., a Gumroad kit or your **RateBase** calculator!) or an approved affiliate partner (`affiliate: true` automatically marks `rel="sponsored"`).
- **Add Niche RSS Feeds:** Add any valid RSS 2.0 feed URL inside `customRssFeeds` in `config.json` (e.g., WordPress jobs, nonprofit boards, regional tech feeds).

## 4. Run Locally Anytime
```bash
# Live fetch from all 5 public boards + rebuild HTML/RSS/sitemap
python3 scripts/fetch_and_build.py

# Rebuild HTML/RSS/sitemap offline from cached data/jobs.json
python3 scripts/fetch_and_build.py --offline
```

## 5. Automate Maintenance Through Antigravity
A reusable **`remotescope-digest`** skill is saved in Antigravity so you can ask anytime:
- *"Run my remotescope-digest skill to refresh feeds and check feed health."*
- *"Draft this week's newsletter email from RemoteScope."*
- *"Add this RSS feed to RemoteScope and verify it."*
