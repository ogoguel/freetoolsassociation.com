# Free Tools Association

Source of [www.freetoolsassociation.com](https://www.freetoolsassociation.com): the Apple II / IIGS
productions of the Free Tools Association (1987–1992), with screenshots, downloads and an in-browser
emulator.

Static site, no build step:

```sh
python3 -I tools/serve.py     # preview at http://127.0.0.1:8000
```

After editing `data/apps.json` or `assets/`, run `python3 -I tools/build_pages.py`.
Pushing to the `www` branch publishes the site.
