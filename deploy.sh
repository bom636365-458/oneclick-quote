#!/usr/bin/env bash
# 원클릭 견적서·거래명세서 → bom636365-458/oneclick-quote (공개 저장소) GitHub Pages 배포
#
#   배포 URL: https://bom636365-458.github.io/oneclick-quote/
#   소스    : apps/oneclick-quote/index.html (단일 파일)
#
# 원리 (기존 nbbang-receipt · ilsan-youth-map 과 동일):
#   · 연결된 GitHub 연동 토큰은 저장소 생성/Pages API(POST·PUT /pages)를 403 으로 거부한다.
#   · 그래서 빈 저장소는 사용자가 만들고, `gh-pages` 브랜치를 푸시하면 Pages 가 자동 활성화된다
#     (source: gh-pages, path: /, build_type: legacy).
#
# 사용: bash deploy.sh [--skip-verify]
set -euo pipefail

REPO_SLUG="bom636365-458/oneclick-quote"
SRC="/workspace/apps/oneclick-quote/index.html"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PAGES_URL="https://bom636365-458.github.io/oneclick-quote/"
AUTHOR_NAME="bom636365-458"
AUTHOR_EMAIL="bom636365-458@users.noreply.github.com"

log(){ printf '\n=== %s ===\n' "$*"; }

[ -f "$SRC" ] || { echo "소스 파일이 없습니다: $SRC" >&2; exit 1; }
cd "$HERE"

log "0. 저장소 준비"
if [ ! -d .git ]; then
  git init -q
  git remote add origin "https://github.com/$REPO_SLUG.git"
fi
git fetch --all --prune --quiet || true
git config user.name "$AUTHOR_NAME"
git config user.email "$AUTHOR_EMAIL"
# 이 저장소의 커밋에는 개인 메일이 남지 않도록 noreply 주소를 강제
git config --local --replace-all user.name "$AUTHOR_NAME"
git config --local --replace-all user.email "$AUTHOR_EMAIL"

log "1. 파일 복사 ($(sha256sum "$SRC" | cut -d' ' -f1))"
cp "$SRC" index.html
: > .nojekyll

log "2. 커밋 (작성자: $AUTHOR_NAME <$AUTHOR_EMAIL>)"
git add -A
if git rev-parse --verify HEAD >/dev/null 2>&1 && git diff --cached --quiet; then
  echo "변경 없음 — 이미 배포된 내용과 같습니다."
  COMMIT_SHA="$(git rev-parse HEAD)"
else
  git checkout -B main >/dev/null 2>&1 || true
  GIT_AUTHOR_NAME="$AUTHOR_NAME" GIT_AUTHOR_EMAIL="$AUTHOR_EMAIL" \
  GIT_COMMITTER_NAME="$AUTHOR_NAME" GIT_COMMITTER_EMAIL="$AUTHOR_EMAIL" \
  git commit -q -m "deploy: 원클릭 견적서·거래명세서 GitHub Pages 배포" \
      -m "index.html (sha256 $(sha256sum "$SRC" | cut -d' ' -f1))"
  COMMIT_SHA="$(git rev-parse HEAD)"
fi
echo "커밋: $COMMIT_SHA"

log "3. main · gh-pages 푸시 (gh-pages 푸시가 Pages 를 켠다)"
git push origin main
git push origin "HEAD:refs/heads/gh-pages"

if [ "${1:-}" = "--skip-verify" ]; then exit 0; fi

log "4. Pages HTTP 응답 + sha256 대기 (최대 5분)"
LOCAL_SUM="$(sha256sum "$SRC" | cut -d' ' -f1)"
echo "로컬 sha256: $LOCAL_SUM"
CODE="000"; SUM=""
for i in $(seq 1 30); do
  sleep 10
  CODE="$(curl -sS -o /tmp/oneclick_pages.html -w '%{http_code}' -H 'Cache-Control: no-cache' "$PAGES_URL" || echo 000)"
  SUM="$(sha256sum /tmp/oneclick_pages.html | cut -d' ' -f1)"
  echo "[$((i*10))s] HTTP $CODE  sha256 $SUM"
  if [ "$CODE" = "200" ] && [ "$SUM" = "$LOCAL_SUM" ]; then
    echo "✅ 배포 확인: HTTP 200, sha256 일치 — $PAGES_URL"
    exit 0
  fi
done
echo "❌ 5분 안에 확인되지 않았습니다 (마지막 HTTP $CODE)." >&2
exit 2
