# Drupal AI Initiative — Onboarding

Links verified 2026-08-25. drupal.org is mid-migration to new.drupal.org; if a deep link 404s, try the other host.

## 1. What you're joining

The [Drupal AI initiative](https://www.drupal.org/about/ai/initiatives): funded strategic push, ~32 partner orgs, [board + functional leads governance](https://www.drupal.org/about/initiatives/ai/about-the-ai-initiative). [Two workstreams](https://www.drupal.org/about/ai/initiatives/blog/drupal-ai-initiative-introducing-inside-ai-and-outside-ai):

- **Inside AI** — AI features inside Drupal (assistants, agents, page building).
- **Outside AI** — external agents driving Drupal: MCP, `dr` CLI, Tool API ([state of AX](https://www.drupal.org/about/ai/initiatives/blog/outside-ai-the-state-of-agent-experience-in-drupal)).

[2026 roadmap](https://dri.es/drupal-ai-roadmap-for-2026). Code lives in module queues — [drupal/ai](https://www.drupal.org/project/ai) (dev: 1.5.x), [ai_agents](https://www.drupal.org/project/ai_agents) (1.4.x), [mcp_server](https://www.drupal.org/project/mcp_server) (2.x). [ai_initiative](https://www.drupal.org/project/ai_initiative) is coordination only.

## 2. Get connected

[Join Drupal Slack](https://www.drupal.org/join-slack) → `#ai-initiative`, `#ai-contrib`, `#ai`, `#ai-ux`, `#ai-quality-assurance` ([connect page](https://www.drupal.org/about/starshot/initiatives/ai/connect)).

| Meeting | When (UTC) | Where |
|---|---|---|
| Async contrib meeting | Mon 16:00 | `#ai-contrib`, text-only — easiest standing commitment |
| AI UX sync | Mon 14:00 | Call; invite via `#ai-ux` |
| QA scrum | Wed 14:15 | `#ai-quality-assurance` |

## 3. Dev environment

This project matches the [official contribute guide](https://project.pages.drupalcode.org/ai/1.4.x/contribute/) setup. `ai` (1.5.x) and `ai_agents` (1.4.x) are git clones at `web/modules/contrib/{ai,ai_agents}` ready for issue-fork remotes. See CLAUDE.md.

Using Copilot CLI? Follow [Copilot setup](contributions/README.md#copilot-setup) for standalone or parent workspaces.

### Sign in to Drupal GitLab

`scripts/setup.sh` needs no login. Reading issue comments and pushing to issue forks do. Use separate credentials on each computer:

| Credential | Used for |
|---|---|
| Access token | `glab` (issue comments), and pushes to issue forks over HTTPS. SSH pushes to forks fail |
| SSH key | Signing commits, so GitLab shows them as **Verified** |

The commands are for macOS. On Linux, install the tools with your package manager and use another Git credential helper in step 5.

1. Install `git`, `glab` and `jq`: `brew install git glab jq`.
2. Create a key, and add `~/.ssh/id_drupal_ed25519.pub` on the [SSH keys page](https://git.drupalcode.org/-/user_settings/ssh_keys) with usage type **Authentication & Signing**.

   ```bash
   ssh-keygen -t ed25519 -f ~/.ssh/id_drupal_ed25519
   ```

3. Set your Git identity and signing. The email must be a verified one on your Drupal account, or commits show as **Unverified**.

   ```bash
   git config --global user.name "<name>"
   git config --global user.email "<verified email>"
   git config --global gpg.format ssh
   git config --global user.signingkey ~/.ssh/id_drupal_ed25519.pub
   git config --global commit.gpgsign true
   ```

4. Create a token with the `api` and `write_repository` scopes on the [access tokens page](https://git.drupalcode.org/-/user_settings/personal_access_tokens). GitLab shows it only once. Log in and paste it:

   ```bash
   glab auth login --hostname git.drupalcode.org --git-protocol https --api-protocol https
   ```

5. Let Git remember the token. On the first push to a fork, enter your Drupal GitLab username, and the token as the password.

   ```bash
   git config --global credential.helper osxkeychain
   ```

6. Check both. The second should print "Welcome to GitLab". The SSH host is `git.drupal.org`; `git.drupalcode.org` does not answer on SSH.

   ```bash
   glab auth status --hostname git.drupalcode.org
   ssh -i ~/.ssh/id_drupal_ed25519 -T git@git.drupal.org
   ```

Tokens expire. To replace one, repeat step 4 and delete the saved `git.drupalcode.org` entry in Keychain Access, so the next push asks again. Never commit a token or paste it into an agent chat.

## 4. Ship your first MR

1. Pick an issue from the [ai queue](https://www.drupal.org/project/issues/ai) — tags *AI Initiative Sprint* or *Novice Issues*.
2. Assign to yourself; comment an estimated delivery, e.g. `ETD 1d`.
3. "Create issue fork" in the sidebar; add as remote, check out the issue branch ([docs](https://www.drupal.org/docs/develop/git/using-gitlab-to-contribute-to-drupal/creating-issue-forks)).
4. [Coding standards](https://project.pages.drupalcode.org/coding_standards/); `vendor/bin/phpcs --standard=Drupal,DrupalPractice`. Commit as `Issue #[number]: [description]`.
5. MR with problem statement + test steps + screenshots for UI ([MR docs](https://www.drupal.org/docs/develop/git/using-gitlab-to-contribute-to-drupal/creating-merge-requests), [issue guidelines](https://project.pages.drupalcode.org/ai/1.4.x/contribute/issue_guidelines/)).
6. Credit is self-service: drupalbot's "Attribute your contribution" link on each issue; attribute yourself + org ([CONTRIBUTING.md](https://git.drupalcode.org/project/ai_initiative/-/blob/main/CONTRIBUTING.md), [credit docs](https://www.drupal.org/docs/develop/issues/fields-and-other-parts-of-an-issue/getting-credit-for-work-on-issues)).

Reviewing MRs counts too: [review guidelines](https://project.pages.drupalcode.org/ai/1.4.x/contribute/issue_review_guidelines/).

## 5. Policies

- **Existing merge requests.** Obtain contributor consent before adding AI-generated code. Wait for an explicit reply. Access and advance notice alone are insufficient. Use your own words for public discussion.
- **AI-use disclosure is mandatory**: [policy on AI when contributing](https://classic.drupal.org/docs/develop/issues/issue-procedures-and-etiquette/policy-on-the-use-of-ai-when-contributing-to-drupal) (updated 2026-12-15) — disclose significant AI assistance (entire functions, classes, scaffolding, extensive doc blocks) regardless of how thoroughly you reviewed it; you own correctness, security, and licensing; "the AI wrote it" in review can close the contribution. The ai module's MR template has an AI Compliance section (AI Assisted Code / AI Generated Code / Vibe Coded); elsewhere end with a statement in your own words, in the policy's example form `AI-Generated: Yes (…)`. How the skills apply it: `contributions/reference/tooling.md`.
- [Drupal Code of Conduct](https://www.drupal.org/dcoc) applies in queues, Slack, events.
- Use the [coding standards pages site](https://project.pages.drupalcode.org/coding_standards/); old drupal.org standards pages are obsolete.

## 6. Bookmarks

| Resource | Purpose |
|---|---|
| [ai docs 1.4.x](https://project.pages.drupalcode.org/ai/1.4.x/) | Canonical docs (root URL redirects to stale 1.3.x — use versioned link) |
| [AI calls](https://project.pages.drupalcode.org/ai/1.4.x/developers/base_calls/) | Chat/streaming/embeddings operation types |
| [Function calls](https://project.pages.drupalcode.org/ai/1.4.x/developers/function_call/) | Tool plugins (`#[FunctionCall]`) |
| [Providers](https://project.pages.drupalcode.org/ai/1.4.x/developers/writing_an_ai_provider/) | Writing an AI provider plugin |
| [ai_agents docs](https://project.pages.drupalcode.org/ai_agents/) | Agent plugins, custom-code usage, streaming |
| [Contribute guide](https://project.pages.drupalcode.org/ai/1.4.x/contribute/) | Dev setup, issues, MR workflow |
| [AI Academy](https://new.drupal.org/ai/academy) | Free training: builders, coders (RAG/embeddings/agents), decision makers |
| [Webinars](https://www.drupal.org/about/starshot/initiatives/ai/webinars) · [Blog](https://www.drupal.org/about/starshot/initiatives/ai/blog) · [Events](https://www.drupal.org/about/ai/events) | Recordings, announcements, events |
| [Contributor guide](https://www.drupal.org/community/contributor-guide) | General drupal.org first-timer onboarding |
