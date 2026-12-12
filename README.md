# events-agent

A weekly agent that finds events in your cities, picks the best ones for you, publishes a phone-friendly page, and sends you the top picks on WhatsApp.

Everything you are likely to change is in `config/`. You don't need to touch the code.

| To change | Edit |
| --- | --- |
| Add or pause a website | `config/sources.yaml` (copy an entry, change the URL) |
| Add a city (Marrakech, Tangier, Paris...) | `config/cities.yaml`, then add sources for it |
| Add a category (sport, food...) | `config/categories.yaml` |
| Your tastes, things to never show, price limit | `config/preferences.yaml` |
| Send day and time, WhatsApp mode, language | `config/delivery.yaml` (and the cron lines in `.github/workflows/weekly.yml`) |

## How it works

1. **Collect**: for each source, download the page and let Claude (Haiku) read the events off it.
2. **Clean**: put every event in one format and merge the same event found on several sites.
3. **Pick**: Claude (Opus) scores each event against `preferences.yaml` and marks the top picks.
4. **Publish**: build `site/index.html` and deploy it to GitHub Pages.
5. **Send**: WhatsApp message with the top picks and the page link.

`data/events.db` remembers what was seen and sent, so you don't get the same top pick twice.

## Running it

GitHub Actions runs it every Wednesday. To run it by hand: **Actions > Weekly events > Run workflow**.
Leave "dry run" ticked to build the page without sending WhatsApp. Put a source name in "source" to test one site.

Locally: `pip install -r requirements.txt`, set `ANTHROPIC_API_KEY`, then `python -m agent.run --dry-run`.

## Setup (once)

1. **Secrets** (Settings > Secrets and variables > Actions > New repository secret):
   - `ANTHROPIC_API_KEY`: from console.anthropic.com > API keys
   - `WHATSAPP_TO`: your number with country code, e.g. 2126XXXXXXXX
   - For Meta: `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`. For CallMeBot: `CALLMEBOT_APIKEY`
2. **Pages**: Settings > Pages > Source: GitHub Actions.
3. **WhatsApp template** (Meta mode): in WhatsApp Manager create a template named `weekly_picks`, language English, body:

   `Your event picks for {{1}} are ready ({{2}} events). Top picks: {{3}}. Full list: {{4}}`

   Then set `mode: meta_template` in `config/delivery.yaml`.
