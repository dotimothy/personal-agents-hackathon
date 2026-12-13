# Photon Beta Messaging

Recoup can reply to one consenting test participant in a configured Photon direct conversation. The messages use a live channel. Memberships, transactions, rewards and merchant actions still use the local synthetic demo. The regular offline launch uses web chat.

## Bind A Test Conversation

1. In the Photon Beta dashboard, choose the test project and connect its messaging channel. Create a project API key with `project:read` and `project:write`. Copy the project ID shown on the API keys page. [Photon Project Setup](https://photon.codes/docs/beta/get-started/project)
2. Choose a direct conversation between the project agent and the consenting tester. Verify both participants and the space in the Photon project. An inbound message supplies the human sender and the direct space. If its receiver field is absent, get the matching agent ID from the direct conversation in Photon. For shared iMessage lines, the tester must have messaged the line after assignment. [Receive Messages](https://photon.codes/docs/beta/get-started/receive-messages), [Send Messages](https://photon.codes/docs/beta/get-started/send-messages)
3. In **Webhooks**, add a destination for `message.received`, version `2026-07-01`, with your HTTPS callback URL ending in `/webhooks/photon`. Save its signing secret privately. Configure the HTTPS ingress to forward only `POST /webhooks/photon` to `http://127.0.0.1:8002/webhooks/photon`. Preserve the raw body and Standard Webhooks headers. Keep the dashboard, API and merchant server on loopback. [Photon Webhook Delivery](https://photon.codes/docs/beta/message-delivery/webhook)

## Private Configuration

Supply the following six settings to the server process through its private environment. Each environment setting overrides the corresponding uppercase key in the Git-ignored `.recoup/sponsors/photon.json` profile. Use file mode `0600` for that profile. You can keep the project key and ID there and provide the remaining fields through the environment, or store all six fields in the private JSON object.

| Setting | Value |
| --- | --- |
| `PHOTON_API_KEY` | Project key for the selected channel |
| `PHOTON_PROJECT_ID` | Project owning the direct conversation |
| `PHOTON_PEER_ID` | Inbound `sentBy.id` for the authorized human |
| `PHOTON_AGENT_ID` | Verified agent participant ID for the direct space |
| `PHOTON_SPACE_ID` | Inbound `space.id` for this direct conversation |
| `PHOTON_WEBHOOK_SECRET` | Signing secret for this webhook destination |

Start with local tests, which use an isolated SQLite database, a synthetic signature and a captured outbound request. The live round trip also requires the configured webhook, recipient binding and project write permission.

## Launch And Test

`./run.sh --photon` opts into live messaging and starts the dedicated listener on port 8002. The launcher enables the runtime configuration with `RECOUP_PHOTON_ENABLED=1`. Stop an existing offline launcher using Ctrl+C before using the same ports. Ensure all six fields are available before launching. Only the dedicated webhook listener needs external ingress.

Run the synthetic tests from the repository root after setup:

```sh
uv run --no-sync pytest -q tests/test_photon*.py tests/test_conversation.py
```

For a live round trip, have the consenting tester ask “How much have you saved me?” in the bound direct space. Check the response at the tester’s device and the shared thread in local web chat. A successful API dispatch is an intermediate state. Receipt at the intended device confirms end-to-end delivery. [Send A Message](https://photon.codes/docs/beta/api-reference/messages/send-a-message)

The local API shows aggregate outbound states for this demo database at `http://127.0.0.1:8000/integrations/health`. An `accepted` reply has a provider message ID. A `paused` reply needs operator review. Check Photon’s API Activities and Event Deliveries for the corresponding send or webhook.

To exercise approval with an active synthetic membership, ask “Cancel my gym membership” from the linked phone and review the fee and effective date. Reply with the exact revision-bearing command shown. The dashboard should show a verified cancellation, $600 projected annual savings, and $0 recovered cash. For a repeat run, start the launcher with `RECOUP_DATA_DIR` set to a new directory.

## Transaction-First Demo

Run `./demo.sh` from the configured checkout. It verifies the linked direct conversation against the number in the private `.recoup/demo-recipient` file (or `RECOUP_DEMO_RECIPIENT`, in international format), starts or reuses the dashboard and Photon gateway, and queues every transaction in the synthetic ledger. After Photon accepts the message, the participant can reply “save me money” to start the run on the Game Board. A subsequent deliberate launch after acceptance sends a new invitation. An outstanding invitation reuses its delivery key.

Use `./demo.sh --preview` to verify the linked number and print the exact ledger on an initialized demo database. The preview sends no message.
