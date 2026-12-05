#!/bin/sh
# One-time GitHub Pages setup for this repo: publish from GitHub Actions, custom domain.
#   Usage: ./tools/setup_pages.sh            (before the DNS change at IONOS)
#          ./tools/setup_pages.sh --https    (once GitHub has issued the certificate)
set -eu
DOMAIN="${DOMAIN:-2026.freetoolsassociation.com}"
REPO="$(gh repo view --json nameWithOwner -q .nameWithOwner)"
if [ "${1:-}" = "--https" ]; then
  STATE="$(gh api "repos/$REPO/pages" -q '.https_certificate.state // "none"')"
  if [ "$STATE" != "approved" ]; then
    echo "HTTPS certificate for $DOMAIN: $STATE (needs: approved)." >&2
    echo "It is issued once the site is deployed and the DNS check passes in Settings > Pages; try again later." >&2
    exit 1
  fi
  gh api -X PUT "repos/$REPO/pages" -F https_enforced=true
  gh api "repos/$REPO/pages" -q '"https_enforced: \(.https_enforced)  url: \(.html_url)"'
  exit 0
fi
if gh api "repos/$REPO/pages" >/dev/null 2>&1; then
  gh api -X PUT "repos/$REPO/pages" -f build_type=workflow
else
  gh api -X POST "repos/$REPO/pages" -f build_type=workflow
fi
gh api -X PUT "repos/$REPO/pages" -f cname="$DOMAIN"
gh api "repos/$REPO/pages" -q '"source: \(.build_type)  cname: \(.cname)  status: \(.status)"'
