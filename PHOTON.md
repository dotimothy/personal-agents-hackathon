# Photon Beta Messaging

Recoup can reply to one consenting test participant in a configured Photon direct conversation. The messages use a live channel. Memberships, transactions, rewards and merchant actions still use the local synthetic demo. The regular offline launch uses web chat.

## Bind A Test Conversation

1. In the Photon Beta dashboard, choose the test project and connect its messaging channel. Create a project API key with `project:read` and `project:write`. Copy the project ID shown on the API keys page. [Photon Project Setup](https://photon.codes/docs/beta/get-started/project)
2. Choose a direct conversation between the project agent and the consenting tester. Inspect an inbound message in that project and identify its sender, receiving agent and space. For shared iMessage lines, the tester must have messaged the line after assignment. [Receive Messages](https://photon.codes/docs/beta/get-started/receive-messages), [Send Messages](https://photon.codes/docs/beta/get-started/send-messages)
3. In **Webhooks**, add a destination for `message.received`, version `2026-07-01`, with your HTTPS callback URL ending in `/webhooks/photon`. Save its signing secret privately. Configure the HTTPS ingress to forward only `POST /webhooks/photon` to `http://127.0.0.1:8002/webhooks/photon`. Preserve the raw body and Standard Webhooks headers. Keep the dashboard, API and merchant server on loopback. [Photon Webhook Delivery](https://photon.codes/docs/beta/message-delivery/webhook)

## Private Configuration

Supply the following six settings to the server process through its private environment. Each environment setting overrides the corresponding uppercase key in the Git-ignored `.recoup/sponsors/photon.json` profile. The existing sponsor wizard stores the API key and project ID there with mode `0600`. Use the remaining four environment settings alongside that file, or maintain all six keys in that same private JSON object.

| Setting | Value |
| --- | --- |
| `PHOTON_API_KEY` | Project key for the selected channel |
| `PHOTON_PROJECT_ID` | Project owning the direct conversation |
| `PHOTON_PEER_ID` | Inbound `sentBy.id` for the authorized human |
| `PHOTON_AGENT_ID` | Inbound `receivedBy.id` for the assigned agent |
| `PHOTON_SPACE_ID` | Inbound `space.id` for this direct conversation |
| `PHOTON_WEBHOOK_SECRET` | Signing secret for this webhook destination |

To save the key and project ID with masked key entry, run `uv run --no-sync python scripts/sponsors.py configure photon`. To check project read access, run `./check.sh --integration photon`. This check exercises the read endpoint. Delivery requires the configured webhook, recipient binding and write permission.

## Launch And Test

`./run.sh --photon` opts into live messaging and starts the dedicated listener on port 8002. The launcher enables the runtime configuration with `RECOUP_PHOTON_ENABLED=1`. Ensure all six fields are available before launching. Only the dedicated webhook listener needs external ingress.

Run the synthetic tests from the repository root after setup:

```sh
uv run --no-sync pytest -q tests/test_photon*.py tests/test_conversation.py
```

For a live round trip, have the consenting tester ask “How much have you saved me?” in the bound direct space. Check the response at the tester’s device and the shared thread in local web chat. A successful API dispatch is an intermediate state. Receipt at the intended device confirms end-to-end delivery. [Send A Message](https://photon.codes/docs/beta/api-reference/messages/send-a-message)
