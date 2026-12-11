#!/usr/bin/env bash

# Prepare the CernVM-FS cache for being saved in the GitHub Actions cache.
# This runs as a post-job step before the actions/cache post-job step.
#
# Usage: prepare-cache-save.sh <cache-base> <max-size-in-MB> <repositories>
#
# Never fails, since a failure here should not fail the job. In the worst case
# the cache cannot be saved, which is only reported as a warning.

CACHE_BASE="$1"
MAX_SIZE="$2"
REPOSITORIES="$3"

if [ -z "${CACHE_BASE}" ] || [ ! -d "${CACHE_BASE}" ]; then
  echo "::warning::github-action-cvmfs: cache base '${CACHE_BASE}' does not exist, nothing to prepare for saving"
  exit 0
fi

# Report the cache contents (before trimming) from a copy of the quota database,
# since the cvmfs cache manager keeps an exclusive lock on it
CACHEDB="${CACHE_BASE}/shared/cachedb"
[ -f "${CACHEDB}" ] || CACHEDB="${CACHE_BASE}/cachedb"
if [ -f "${CACHEDB}" ]; then
  REPORT_DB=$(mktemp)
  if sudo cp "${CACHEDB}" "${REPORT_DB}" && sudo chmod a+r "${REPORT_DB}"; then
    python3 -I "$(dirname "$0")/cache-report.py" "${REPORT_DB}" "${MAX_SIZE}" \
      || echo "::warning::github-action-cvmfs: could not create a report of the cache contents"
  fi
  sudo rm -f "${REPORT_DB}"
fi

# Trim the cache to the configured maximum size. Accessing the repository first
# (re-)mounts it in case autofs has unmounted it in the meantime.
if [ "${MAX_SIZE}" != "0" ] && [ -n "${REPOSITORIES}" ]; then
  IFS=',' read -ra REPOS <<< "${REPOSITORIES}"
  for repo in "${REPOS[@]}"; do
    repo=$(echo "${repo}" | xargs)  # trim whitespace
    ls "/cvmfs/${repo}" > /dev/null 2>&1 || true
    echo "Trimming cache of ${repo} to ${MAX_SIZE} MB"
    sudo cvmfs_talk -i "${repo}" cleanup "${MAX_SIZE}" || true
  done
fi

echo "Size of the cache to save:"
sudo du -sh "${CACHE_BASE}" || true

# The cvmfs client creates the cache directories with mode 0700, so that the
# actions/cache save step (running as the runner user) cannot read them
if ! sudo chmod -R a+rX "${CACHE_BASE}"; then
  echo "::warning::github-action-cvmfs: could not make ${CACHE_BASE} readable, saving it in the actions cache will fail"
fi

exit 0
