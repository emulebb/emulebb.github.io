# eMuleBB Pages Site Handbook

This handbook is the maintainer contract for the public eMule broadband edition
site at `https://emulebb.org/`.

The site introduces eMuleBB Rust, the universal eMule daemon, and directs
readers to Stable releases, Nightly testing, product guides, and the source. See the
[shared public-presence contract](https://github.com/emulebb/emulebb-tooling/blob/main/docs/reference/PUBLIC-PRESENCE-CONTRACT.md)
for the product message and repository roles.

## Authority And Content Model

- Use Tooling's Product Direction for lifecycle decisions and its
  public-presence manifest for current links, roles, and approved assets.
- The homepage summarizes eD2K/Kad, browser control, API automation, and
  long-running sharing. Link to the product guides for setup, release facts,
  and platform qualification.
- Link to the MFC 0.7.3 release archive as a secondary reference. The existing
  installer endpoint belongs to this site.
- Keep translated homepages and FAQs evergreen. See the localization rules
  below.

## Voice And Brand

- Tone: technical, credible, direct, and readable for power users.
- Dry humor and eMule lore are allowed in supporting documentation, but public
  homepage copy must remain focused and precise.
- Avoid marketing fog. Prefer concrete behavior: upload slots, Kad, REST,
  shared libraries, validation, release gates.
- Use the `eMuleBB` text wordmark and only the explicitly approved proposal-5
  Rust identity derivatives supplied by the operator. The shared public-presence
  contract records their exact paths, dimensions and SHA-256 identities.
- Preserve the original artwork and supplied derivatives. Do not regenerate
  them or publish screenshots, copied application resources or unrelated art.
- Approved images need explicit dimensions and appropriate alt text. A header
  identity image beside the wordmark is decorative and uses empty alt text;
  a standalone README image has descriptive alt text.
- The approved `1280x640` social card may appear in Open Graph/Twitter metadata.
  Do not invent social accounts or add unrelated image metadata.
- Keep the browser favicon at `assets/brand/emulebb-favicon.ico`. Proposal 5
  supplies exact 16/32/48-pixel solid-block frames; the large donkey, logo,
  touch and social artwork remains byte-identical to proposal 1.

## Homepage Section Contract

The English homepage is canonical. Keep this focused order:

1. Hero that defines eMuleBB Rust and leads to Downloads and Getting Started. Keep MFC under the history archive.
2. Concise eMuleBB Rust capability summary
3. Essential downloads and documentation
4. Focused repositories

Rules:

- Required navigation anchors must resolve to existing section IDs.
- The hero must introduce eMuleBB Rust as the universal eMule daemon and describe its role as an eD2K and Kad client and name its
  operating surfaces before discussing release posture.
- The second block must summarize the supported search/download,
  share/upload/seed, and WebUI/API operating capabilities.
- Do not add separate feature catalogs, highlights, team/lore, implementation,
  automation, or release sections. Link to the product docs instead.
- Homepage proof may highlight only landed, documented, passed,
  release-proven, or otherwise source-confirmed behavior.
- Present MFC as the Windows archive. Tie Rust capability claims to the relevant
  Stable release, Nightly test, or documented operating scope.
- Open, deferred, exploratory, or future backlog items must not be presented as
  shipped homepage features.
- Future-facing items must stay out of homepage feature copy.
- The Docs section may link to source documents that contain roadmap or backlog
  material, but the homepage must not rephrase those items as product features.
- The Docs section should link to durable source documents rather than copying
  long explanations into the homepage.
- Public navigation and Docs-section links should target rendered pages under
  `https://emulebb.org/emulebb-tooling/`; link to GitHub blob Markdown only
  when a rendered page does not exist.
- Publish the English download hub at `/downloads/`. Link Stable directly to
  the release tag derived from the public-presence contract and link to the
  dated Nightly release history. Keep the package links and platform guides
  visible without dropdowns. The platform guide owns detailed compatibility
  and installation.
- After publishing a numbered Stable release, use the candidate manifest
  SHA-256 from the publication run. Run
  `python tools/refresh_stable_assets.py VERSION --manifest-sha256 HASH`.
  The command verifies the immutable release, tag, source and manifest, then
  compares every published file's size and digest before replacing the snapshot.
  Add `--check` to compare the existing snapshot without writing.
  Commit `content/stable-assets.json` with the updated Tooling pin and
  regenerated pages. The renderer only uses
  package names from a snapshot matching the contract's published version.
  When a matching snapshot is unavailable, the hub links to the exact release
  asset list.
- Keep explanatory history, implementation method, automation detail, and lore
  in the rendered documentation site rather than duplicating them on the
  homepage.

## Homepage Proof Policy

Proof entries stay short, verifiable, and limited to the active Rust product:

- live eD2K/Kad network testing
- CI-gated native packages
- checksums and provenance
- the next beta milestone only when the public-presence contract authorizes it

Confirm every claim against `emulebb-tooling` docs, the public-presence
contract, or the owning source repository. Put protocol detail, feature catalogs,
controller workflows, historical releases, and future backlog in the rendered
documentation rather than expanding the homepage.

## Localization Policy

- English (`/`) is canonical.
- Static locale pages are generated from the English structure for the stock
  eMule language set:
  `/ar-ae/`, `/eu/`, `/bg/`, `/ca/`, `/cs/`, `/da/`, `/el/`, `/es/`,
  `/ast/`, `/et/`, `/fa/`, `/fi/`, `/br/`, `/pt-br/`, `/pt-pt/`, `/gl/`,
  `/he/`, `/hu/`, `/it/`, `/ja/`, `/ko/`, `/lt/`, `/lv/`, `/mt/`, `/nb/`,
  `/ru/`, `/de/`, `/fr/`, `/pl/`, `/nl/`, `/nn/`, `/ro/`, `/sl/`, `/sq/`,
  `/sv/`, `/tr/`, `/uk/`, `/ug-cn/`, `/ca-valencia/`,
  `/ca-valencia-racv/`, `/vi/`, `/zh-cn/`, and `/zh-tw/`.
- Generated HTML is committed for GitHub Pages, but localized homepage content
  must be changed through structured JSON under `content/` or the shared
  renderer rules in `tools/render_pages.py`, then rendered through the Jinja2
  templates under `templates/`.
- Localized homepage and FAQ copy is evergreen. Each translated homepage explains the daemon, browsing and API
  control, available platform families, and how to start. It may link to GitHub Releases and the Rust product docs, but must not contain
  versions, beta targets, ETAs, nightly status, or other release-cycle claims.
  Future Rust status changes are made only in canonical English surfaces.
- Use visible paragraphs in the existing overview, features, and guide sections to explain what the daemon does,
  how downloads and sharing continue when the browser closes and the daemon stays running, and how to choose a
  package and complete the first launch.
- Completed locale pages use `index,follow`.
- `/languages/` is the indexable language selector and is included in
  `sitemap.xml`. It uses a self-canonical URL and has no locale alternates.
- `/faq/` is the canonical English FAQ. Completed FAQ translations are
  published under selected locale directories: `/it/faq/`, `/es/faq/`,
  `/pt-br/faq/`, `/pt-pt/faq/`, `/fr/faq/`, `/de/faq/`, `/pl/faq/`,
  `/nl/faq/`, `/ru/faq/`, `/tr/faq/`, `/uk/faq/`, `/ko/faq/`, `/ar-ae/faq/`,
  `/zh-cn/faq/`, and `/ja/faq/`.
- `/rust/` is a no-index compatibility redirect to `/`. Do not add product
  content, localized variants, `hreflang` alternates, or a sitemap entry there.
- Do not add generic compatibility chooser URLs such as `/pt/`; Portuguese is
  represented by the real regional pages `/pt-br/` and `/pt-pt/`.
- Complete localized pages must:
  - match the English section contract
  - use the localized daemon titles, descriptions, headings, and body copy
  - remain evergreen instead of mirroring current release facts
  - include reciprocal `hreflang` alternates
  - be added to `sitemap.xml`
  - switch from `noindex,follow` to `index,follow`
- Do not let localized pages independently diverge in feature claims or release
  status.
- Preserve established technical terms in localized copy, including `eD2K`,
  `Kad`, `REST`, `JSON`, `API`, `WebServer`, `VPN/interface binding`,
  `UPnP/NAT`, `x64`, `ARM64`, `Debug`, `Release`, repo names, paths, URLs,
  commands, and code identifiers.

## Platform Guides

- Use the shared site header and platform template for the English download
  pages. Keep the Android page at its current URL and give Android TV, SHIELD,
  and Fire TV their own device-specific setup guidance.
- Put the evergreen GitHub Releases URL first, followed by asset selection and
  setup. Keep compatibility claims tied to current platform guidance.
- Only the organization site has localized pages. Product guides and GitHub
  READMEs use English.

## SEO And Metadata Policy

Every indexable page must have:

- one clear `<title>`
- one useful meta description
- `robots` policy
- canonical URL
- reciprocal `hreflang` alternates for localized homepage and FAQ families;
  the `/rust/` compatibility redirect intentionally has none
- Open Graph title, description, type, and URL where appropriate
- structured data only when it can be kept accurate

Search/publishing rules:

- The root `robots.txt` lists the website and Tooling documentation sitemaps.
- `sitemap.xml` must include only complete, indexable pages.
- Omit sitemap modification dates when per-page dates are unavailable.
- Locale stubs and non-indexable compatibility chooser pages stay out of
  `sitemap.xml`.
- Image metadata may reference only the exact approved public social card,
  with its dimensions, MIME type and descriptive alt text. Preserve canonical
  URLs, reciprocal locale alternates and the text-only no-index Rust redirect.

## Layout And CSS Policy

- Keep UI dense, readable, and text-first.
- Do not put cards inside cards.
- Keep cards at `8px` border radius or less.
- Maintain stable section IDs for anchor navigation.
- Sticky-header anchor behavior must be tested on desktop and mobile.
- Mobile nav should remain usable without horizontal scrolling; the current
  pattern is a wrapped grid on small screens and a horizontal nav on desktop.
- Use CSS variables in `:root` for shared colors.
- Use a neutral readable palette with restrained cyan identity accents. Keep
  contrast and visible keyboard focus; avoid decorative animation.

## Update Workflow

Use granular commits. Split unrelated work:

- policy/documentation
- homepage content
- layout/CSS
- SEO/metadata/sitemap
- locale structure/content

Commit messages should name the slice, for example:

- `Document site maintenance policy`
- `Update feature copy`
- `Fix mobile anchor layout`
- `Refresh SEO metadata`
- `Generate Spanish page`

Push after each coherent commit when the user has requested publishing.

## Source Markdown To Public HTML

The long-form documentation site is generated from Markdown in
`emulebb-tooling`, not from this repository. Use this sequence when public
homepage copy depends on product-guide, release, REST, or evidence claims:

1. Update the owning Markdown source under `..\emulebb-tooling\docs`.
2. Validate the Markdown-to-HTML publish gate:

   ```powershell
   cd ..\emulebb-tooling
   python scripts\docs-publish-check.py
   ```

3. Commit the tooling-docs or public-presence contract slice in its owning
   repository.
4. Return to `emulebb-pages`, update any site-owned structured copy, then
   regenerate committed HTML with `tools\render_pages.py`.
5. Commit the Pages slice independently. Each repository publishes itself;
   cross-repository automation validates drift but does not push content.

Homepage copy should say less than the product guide and link to the rendered
HTML docs for the details. Testing, SBOM, package, release, REST, and
performance claims must be true in `emulebb-tooling` before they are repeated on
the static pages.

## Required Validation

Run these checks before committing and pushing:

```powershell
python -m pip install -r requirements.txt
python ..\emulebb-tooling\helpers\public-presence.py validate
python tools\render_pages.py --check
git diff --check
```

Run the normal fast push gate from the selected Build checkout through
`python -B -m emule_workspace local-check --repo <selected-pages-checkout>
--stage push`. It runs applicable fast source checks, including privacy and
hygiene, against clean selected sources. A pushed checkpoint still requires
full public-presence staging proof before merge and publication.

The parent schedules `python -B -m emule_workspace local-check
--repo <selected-pages-checkout> --stage full` under the shared heavy-validation
lock. This checks renderer capabilities, verifies clean source identity and
generated-output drift without source writes, and stages into a unique inherited
`EMULEBB_WORKSPACE_OUTPUT_ROOT/artifacts/public-presence/<run>/site` child.
It validates the staged site, documentation links and stable installer checksum.
Do not precreate that `site` child or use source-local `.local` output. Explicit
developer regeneration of tracked HTML remains supported by the renderer's
default output mode; it is separate from validation and deployment staging.

`.github/workflows/pages.yml` performs the same contract, generated-output,
link, static-site, and installer checks. It uploads only the clean staged site
artifact. Pushes to `main` and manual dispatches may deploy; scheduled runs are
validation-only drift detection.

Anchor check:

```powershell
$html = Get-Content -Raw index.html
$ids = [regex]::Matches($html, 'id="([^"]+)"') | ForEach-Object { $_.Groups[1].Value }
$anchors = [regex]::Matches($html, 'href="#([^"]+)"') | ForEach-Object { $_.Groups[1].Value } | Sort-Object -Unique
foreach ($anchor in $anchors) {
  if ($ids -notcontains $anchor) {
    throw "Missing anchor target: #$anchor"
  }
}
```

Curated rendered-doc link check:

```powershell
$files = Get-ChildItem -Recurse -Filter index.html |
  Where-Object { $_.FullName -notmatch '\\.git\\' } |
  ForEach-Object { $_.FullName }
foreach ($file in $files) {
  $html = Get-Content -Raw $file
  $urls = [regex]::Matches($html, 'https://emulebb.org/emulebb-tooling/([^\"#?]+)') |
    ForEach-Object { $_.Groups[1].Value } |
    Sort-Object -Unique
  foreach ($urlPath in $urls) {
    if ($urlPath -eq '' -or $urlPath -eq 'INDEX/') {
      continue
    }
    $path = 'docs/' + ($urlPath.TrimEnd('/') -replace '/', '\') + '.md'
    $local = Join-Path '..\emulebb-tooling' $path
    if (-not (Test-Path -LiteralPath $local)) {
      throw "Missing rendered-doc source: ${file}: $urlPath -> $path"
    }
  }
}
```

Locale metadata check:

```powershell
$files = Get-ChildItem -Recurse -Filter index.html |
  Where-Object { $_.FullName -notmatch '\\.git\\' } |
  ForEach-Object { $_.FullName }
foreach ($file in $files) {
  $html = Get-Content -Raw $file
  if ($html -notmatch '<title>') { throw "Missing title: $file" }
  if ($html -notmatch '<link[^>]+rel="canonical"') { throw "Missing canonical: $file" }
  if ($file -notmatch '\\rust\\index\.html$' -and $html -notmatch 'hreflang="x-default"') {
    throw "Missing x-default: $file"
  }
  if ($file -match '\\rust\\index\.html$' -and $html -match 'hreflang=') {
    throw "Rust redirect must not publish hreflang alternates: $file"
  }
  if ($file -match '\\rust\\index\.html$') {
    if ($html -notmatch 'content="noindex,follow"') { throw "Rust redirect is indexable: $file" }
  } elseif ($html -notmatch 'content="index,follow"') {
    throw "Locale not indexable: $file"
  }
}
if (Test-Path -LiteralPath 'pt/index.html') { throw 'Unexpected generic Portuguese chooser' }
```

Robots and sitemap check:

```powershell
$xml = [xml](Get-Content -Raw sitemap.xml)
if (-not $xml.urlset.url.loc) { throw 'Sitemap has no URLs' }
if ((Get-Content -Raw robots.txt) -notmatch 'Sitemap: https://emulebb.org/sitemap.xml') {
  throw 'Missing sitemap directive'
}
```

For layout, anchor, or navigation changes, also manually review desktop and
mobile rendering before pushing.

## Current Public Structure

Current public files:

- `index.html`: canonical English page
- `android/index.html`: English Android download, supported ABIs and device evidence
- `rust/index.html`: no-index compatibility redirect to the homepage
- locale `index.html` files under the stock eMule language directories listed
  in the Localization Policy
- `languages/index.html`: indexable language selector
- `faq/index.html`: canonical English FAQ
- selected locale FAQ pages under `/it/faq/`, `/es/faq/`, `/pt-br/faq/`,
  `/pt-pt/faq/`, `/fr/faq/`, `/de/faq/`, `/pl/faq/`, `/nl/faq/`, `/ru/faq/`,
  `/tr/faq/`, `/uk/faq/`, `/ko/faq/`, `/ar-ae/faq/`, `/zh-cn/faq/`, and
  `/ja/faq/`
- `styles.css`: shared styles
- `assets/brand/emulebb-favicon.ico`: browser favicon
- `robots.txt`: crawler policy
- `sitemap.xml`: indexable URL list
- `AGENTS.md`: short agent policy
- `docs/SITE-HANDBOOK.md`: this handbook
