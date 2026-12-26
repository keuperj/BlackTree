# Build and publish the handbook

The landing page (`docs/home.html`) introduces the workspace. The build turns every level-two heading of `USER.md` and every level-two and level-three heading of `SERVER.md` into a navigable topic. Edit the canonical manuals rather than the generated pages. Their introductions stay on `user.html` and `server.html`; each links to its chapters. The agent guides and MCP reference are included locally. Navigation, images, styles and the downloadable systemd unit work offline; external references are optional links, not runtime dependencies. The layout, stylesheet and screenshots live in `docs/`. Screenshots show the fictional demo project, not a production workspace. For replacements, capture the same action in an isolated demo workspace; never include private paper content, cookies, or credential dialogs.

## Preview locally

Install Python 3 and Pandoc (on Ubuntu: `sudo apt install pandoc`). From the repository root:

```sh
python3 docs/build.py
python3 -m http.server 8000 --bind 127.0.0.1 --directory docs/_site
```

Open `http://localhost:8000`. The build recreates `docs/_site/`, converts the guides to HTML, copies the screenshots, service unit and logo, and checks local link and asset paths. No application server, OAuth credentials or Docker daemon are needed.

## Publish on GitHub Pages

1. In the repository’s **Settings → Pages → Build and deployment**, select **GitHub Actions** as the source, not a branch folder.
2. Push the documentation and `.github/workflows/pages.yml` to `main`, or run **Publish handbook** manually on `main` from the Actions tab.
3. Check the build and deploy jobs, then open the deployment URL shown for the `github-pages` environment. Only `docs/_site/` is uploaded; the workflow never uploads the checkout or a BlackTree data directory.

The site uses relative links and assets so it also works under the repository’s Pages path. Hosting the handbook does not start a BlackTree workspace. See [GitHub’s custom workflow guide](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages) for repository permissions and deployment settings.