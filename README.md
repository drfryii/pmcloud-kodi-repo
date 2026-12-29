# PMCloud Kodi 21 (Omega) Repository

A lightweight Kodi 21 (Omega) video add-on (`plugin.video.pmcloud`) and companion Kodi repository (`repository.pmcloud`) built for **Firestick 4K** to browse and stream your own **Premiumize.me** cloud storage via the official Premiumize REST API (`https://www.premiumize.me/api`).

Pre-configured for GitHub user **`drfryii`** and repository name **`pmcloud-kodi-repo`**.

> **Want a different repo name?** Replace `pmcloud-kodi-repo` in `repository.pmcloud/addon.xml` and `plugin.video.pmcloud/addon.xml`, then run `python3 scripts/build_repo.py` before pushing.

> **Scope & Compliance:** This add-on connects exclusively to your personal Premiumize.me account using your own API key (`/account/info`, `/folder/list`, `/item/details`, `/folder/search`). It contains no torrent/piracy scrapers or unauthorized third-party sources.

## Features

- **Kodi 21 (Omega) native:** Targets `xbmc.python` `3.0.1` and uses `InfoTagVideo` for clean metadata integration with modern dark skins and home-screen widgets.
- **Fast on Firestick 4K:** Local SQLite cache (`pmcloud_cache.db`) with configurable TTL keeps folder navigation snappy while zero external script dependencies keep startup instant.
- **Optional TMDB metadata:** Enter your own TMDB v3 API key to attach posters, fanart, plot summaries, years, and ratings to movies and TV shows.
- **Top-level menu nodes:** All Cloud Files, Movies, TV Shows (Show -> Season -> Episode), Search / Filter, Account Status, Settings, and Clear Local Cache.
- **Automated packaging:** `scripts/build_repo.py` and `.github/workflows/build-repo.yml` generate versioned zips, `zips/addons.xml`, and `zips/addons.xml.md5`.

## 1. Push to GitHub from macOS Terminal

Unzip `pmcloud-kodi-repo.zip` (for example into `~/Downloads/pmcloud-kodi-repo`), then open **Terminal**:

```bash
cd ~/Downloads/pmcloud-kodi-repo
git init -b main
git add .
git commit -m "Initial PMCloud Kodi 21 repository scaffold"
```

### Option A: Using GitHub CLI (`gh`) (Fastest)

If you have GitHub CLI installed (`brew install gh`) and logged in (`gh auth login`):

```bash
gh repo create drfryii/pmcloud-kodi-repo --public --source=. --remote=origin --push
```

### Option B: Standard Git Push

First create an empty public repository named **`pmcloud-kodi-repo`** at `https://github.com/new` under **`drfryii`**, then run:

```bash
git remote add origin https://github.com/drfryii/pmcloud-kodi-repo.git
git push -u origin main
```

## 2. Enable GitHub Pages

1. Open `https://github.com/drfryii/pmcloud-kodi-repo/settings/pages`.
2. Under **Build and deployment**, set **Source** to **Deploy from a branch**.
3. Choose branch **`main`** and folder **`/ (root)`**, then click **Save**.
4. Wait 1–2 minutes and verify these URLs load in a browser:
   - `https://drfryii.github.io/pmcloud-kodi-repo/zips/addons.xml`
   - `https://drfryii.github.io/pmcloud-kodi-repo/zips/addons.xml.md5`

## 3. Install on Firestick 4K (Kodi 21 Omega)

1. In Kodi, open **Settings -> System -> Add-ons** and enable **Unknown sources**.
2. Go to **Settings -> File manager -> Add source**, click `<None>`, and enter:
   ```text
   https://drfryii.github.io/pmcloud-kodi-repo/zips/repository.pmcloud/
   ```
   Name it `PMCloud` and click **OK**.
3. Go to **Add-ons -> Install from zip file**, choose **PMCloud**, and select `repository.pmcloud-1.0.0.zip`.
4. Go to **Add-ons -> Install from repository -> PMCloud Kodi Repository -> Video add-ons -> PMCloud -> Install**.
5. Open **PMCloud -> Settings** and enter:
   - **Premiumize API Key** (from `https://www.premiumize.me/account`)
   - *(Optional)* **TMDB API Key (v3)** for posters, fanart, plots, and ratings
   - Adjust **Folder cache TTL** (default: `15` minutes) if desired.

*(Tip: Use the Kodi remote app or Fire TV app on your phone to paste API keys cleanly.)*

## 4. Sleek Dark-Mode Setup (Nimbus or Arctic Zephyr: Reloaded)

To turn Firestick 4K Kodi into a fast, minimal dark-mode interface pointing directly at your PMCloud media:

1. **Install a lightweight dark skin:**
   - **Nimbus** (minimalist, ultra-snappy on Firestick 4K), or
   - **Arctic Zephyr: Reloaded** (classic dark clean layout, available from the official Kodi repository).
2. **Set home-screen widgets directly to PMCloud nodes:**
   - Open **Skin Settings -> Home / Menu / Widgets**.
   - Create or edit a **Movies** widget and set its path to:
     `Add-ons -> Video add-ons -> PMCloud -> Movies`
   - Create or edit a **TV Shows** widget and set its path to:
     `Add-ons -> Video add-ons -> PMCloud -> TV Shows`
   - *(Optional)* Add a **Cloud Files** shortcut pointing to `PMCloud -> All Cloud Files`.
3. **Match view style:** Under **PMCloud -> Settings -> Cache & Display**, keep Movies set to `Movies` and TV Shows set to `TV Shows` so the skin automatically renders poster/landscape cards with ratings and plots.

## Optional Umbrella integration

PMCloud now includes an **Open Umbrella** menu item. It launches the separately
installed Umbrella add-on; it does not bundle or modify Umbrella or its provider
modules.

1. In Kodi File Manager, add `https://umbrellaplug.github.io` as a source.
2. Install the Umbrella repository ZIP from that source, then install **Umbrella**
   from **Install from repository -> Umbrella Repo -> Video add-ons**.
3. Open Umbrella -> Tools -> Settings -> Accounts and authorize your Premiumize
   account.
4. Return to PMCloud and choose **Open Umbrella**.

Umbrella's official project documentation lists Premiumize as a supported provider
and explains that it can search content in the cloud associated with configured
providers. For files already present in your own Premiumize cloud, the Premiumize
account integration is the relevant path; an external scraper module is not
required just to browse that cloud. External provider modules such as CocoScrapers
are separate components used for additional source discovery and may not support
private tracker authentication or indexing.

Official project: https://github.com/TheStreamForge/umbrellaplug

## Updating the Add-on

Bump the `version` attribute in `plugin.video.pmcloud/addon.xml`, push to `main`, and the included GitHub Action (`.github/workflows/build-repo.yml`) will automatically rebuild `zips/` and `addons.xml`. Kodi on your Firestick will pick up the update automatically on its next repository refresh.


## Title-based public source searching (v1.0.3)

PMCloud can now hand a selected title directly to Umbrella's search routes. From the
PMCloud home screen, choose **Search Public Movie Titles** or **Search Public TV
Titles** and enter a title. In the Movies and TV Shows cloud lists, use the Kodi
context menu on an item and choose **Search public sources for this movie/show**.
Episode context menus search for the parent TV show.

The handoff uses Umbrella's `movieSearchterm` and `tvSearchterm` plugin actions.
PMCloud URL-encodes the title and uses Kodi's `Container.Update` to open Umbrella's
search results. If enabled, a known release year is appended to the title.

Settings are under **PMCloud > Settings > Public Sources**:
- Enable/disable public searching.
- Set the installed external scraper module ID and its repository URL.
- Include or omit a known year in the search term.
- Override the Umbrella movie and TV search action names if a future Umbrella
  version changes its routing.

This remains a handoff: Umbrella and its configured external provider perform source
discovery and playback. PMCloud does not bundle CocoScrapers or scrape provider
sites itself.
