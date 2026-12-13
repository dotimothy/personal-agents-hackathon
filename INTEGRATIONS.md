# Hackathon Sponsor Setup

After event check-in, open [BuilderBase Resources](https://builderbase.com/track-dashboard/personal-agents-hackathon/resources) with the email you applied with. The organizer posted separate resources for OpenAI, Photon, Primitive, Notte, TraceRoot Pro, and smol machines. The event lists $100 in OpenAI API credits, $100 in Photon API credits, and $500 in Primitive credits per checked-in builder. [Event listing](https://builderbase.com/event/personal-agents-hackathon)

The **Notte Credits** handout offers a free Startup plan and $1,000 in hackathon credits. Sign in to the [Notte Console](https://console.notte.cc), open **Plans → Startup**, and enter the handout's code at checkout. Review the applied offer and renewal terms before confirming. After redemption, create a key on the [Notte API keys page](https://console.notte.cc/apikeys) and run `uv run --no-sync python scripts/sponsors.py configure notte`.

For TraceRoot Pro, open the PDF in BuilderBase, then go to **Workspace Settings → Billing → Pro** in TraceRoot and apply the code at checkout. Project authentication and the Pro offer are separate steps.

## Email

Recoup uses the built-in SQLite mailbox by default in all demo modes. Open **Inbox** to review the laptop receipt, approve the local request and see the simulated merchant reply. It requires no credentials.

## Cloud Credentials

| Provider | Setup | Read-Only Check |
|---|---|---|
| Notte | Redeem the event credits and create a key in the Notte Console. Use `NOTTE_API_KEY`. [API documentation](https://docs.notte.cc/docs/reference/api) | `GET /sessions` |
| TraceRoot | Create a Recoup project in [TraceRoot Cloud](https://app.traceroot.ai) and an ingest-scoped key under **Settings → API Keys**. Use `TRACEROOT_API_KEY`. [Authentication](https://traceroot.ai/docs/api-reference/authentication) | `GET /api/v1/public/whoami` |
| OpenAI | Redeem the check-in link and create a project API key. Use `OPENAI_API_KEY` with permission to list models. [API keys](https://platform.openai.com/api-keys) | `GET /v1/models` |
| Photon | Use the [Beta dashboard](https://app.beta.photon.codes) to create a project key with `project:read`. Copy `PHOTON_API_KEY` and the matching `PHOTON_PROJECT_ID`. A two-way demo also needs `project:write` and a connected channel. [Photon Beta setup](https://photon.codes/docs/beta/get-started/project) | `GET /v1/projects/{projectId}` with `Photon-Version: 2026-07-01` |

Interactive `./setup.sh` prompts for optional sponsor keys after the local checks. OpenAI comes first. Use `--skip-keys` or `--offline` to skip all prompts. To enter keys later and verify them from the repository root:

```sh
./setup.sh --configure
./check.sh --integrations
```

To configure one provider, run `uv run --no-sync python scripts/sponsors.py configure notte` with the desired provider name. Use `./check.sh --integration notte` to verify one provider. Press Enter at a key prompt to skip that provider. Successful configuration saves the profile under the Git-ignored `.recoup/sponsors/` directory with file mode `0600`. If a candidate key fails verification, configuration leaves the existing profile in place. For temporary checks, the environment variables in the table take precedence over saved values.

The checks cover credential access and the local microVM. Recoup's runtime adapters, webhook handlers, cloud-browser navigation, and trace export require separate implementation and workflow tests. The checks send no email or text messages and perform no model inference.

## Optional Sponsor CLIs

Install the official Photon and TraceRoot CLIs with npm in a user-writable prefix. Add the prefix's `bin` directory to your PATH if needed.

```sh
npm install --global --prefix "$HOME/.local" @photon-ai/cli traceroot-cli
"$HOME/.local/bin/photon" --version
"$HOME/.local/bin/traceroot" --version
```

Use the terminal commands above under **Cloud Credentials** for Recoup's API keys. The vendor CLIs have their own interactive sign-in and account settings. [Photon CLI](https://photon.codes/docs/beta/cli/index), [TraceRoot CLI](https://traceroot.ai/docs/cli/get-started)

## smol Machines

Install from the [official local CLI guide](https://smolmachines.com/docs/local). On Apple Silicon macOS, the Homebrew install and standalone smoke test are:

```sh
brew install smol-machines/tap/smolvm
smolvm machine run --timeout 30s -I docker.io/library/alpine:3.23 -- sh -c 'test "$(uname -s)" = Linux'
```

The first run downloads the image. The guest needs no credentials. Use the event resource for cloud credits and follow the [smol CLI sign-in guide](https://www.smolmachines.com/docs/local/smol-cli-reference) if you need hosted machines.

## Local Browser

Playwright is already in the repository's locked Python dependencies. To install its headless Chromium on another machine:

```sh
uv sync --locked
uv run --no-sync playwright install chromium --only-shell
```
