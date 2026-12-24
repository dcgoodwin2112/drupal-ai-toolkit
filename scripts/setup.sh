#!/usr/bin/env bash
# Bootstrap drupal-ai-toolkit on a fresh clone. Requires: ddev, docker.
set -euo pipefail
cd "$(dirname "$0")/.."

ddev start
ddev composer install

# The locked AI source checkout omits compiled editor assets.
ddev exec node scripts/editors/manage.mjs build
ddev drush site:install --existing-config --account-name=admin --account-pass=admin -y
ddev composer drupal-ai skills-sync

echo
echo "Site: https://drupal-ai-toolkit.ddev.site (admin/admin)"
echo "Anthropic key: put ANTHROPIC_API_KEY=sk-... in .ddev/.env, then 'ddev restart'."
echo "LM Studio: preview the host profile with scripts/local-ai/start-local-ai.sh --dry-run drupal-ai (port 1234); provider config is preloaded. See contributions/reference/local-models.md."
