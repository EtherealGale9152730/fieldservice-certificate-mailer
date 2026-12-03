# Field-service completion certificates

The decision in this example is to move certificate production out of the in-house stack while keeping the operational record local: a work order carries its photo evidence, dispatch status, and technician follow-up, then one service call creates the PDF and one batch call sends the completed certificates. Infrai fits this shape because one key and one base URL cover both PDF generation and email delivery, so the migration has one credential boundary to configure.

## The runnable path

`src/certificate_service.py` contains the small domain service. Its input is a `WorkOrder` with a participant email, completed dispatch status, photo references, and follow-up text. The output is a `CertificateRun` containing the generated PDF reference and the email batch `message_id`.

Set `INFRAI_API_KEY` and an explicit `CERTIFICATE_RECIPIENT`, then run:

```bash
export INFRAI_API_KEY=your-key
export CERTIFICATE_RECIPIENT=recipient@example.com
python3 run_certificate.py
```

The script prints a successful certificate reference and message ID after the two requests complete. It intentionally uses the same `INFRAI_API_KEY` and `https://api.infrai.cc` base URL for both capabilities; there is no second client configuration to keep aligned.

The request boundary is plain Python HTTP: every request names its method, decodes `{ok, data, error, metadata}` before interpreting the status, and retries a rate-limited request with exponential backoff while respecting `Retry-After`. Both writes receive the run ID as `idempotency_key`. Set `CERTIFICATE_REQUEST_ID` to a stable value before the first invocation and reuse it with unchanged inputs to replay that run within the API's idempotency window. If omitted, each invocation creates a new run ID; the script prints it with the result. Failed or suppressed batch messages raise an error.

## Why the service owns the decision

The service only certifies a work order when dispatch is `completed` and a technician follow-up is present. This is the useful business rule: the incumbent system can be replaced without letting a PDF renderer decide whether field work is complete. Photos are included as evidence in the certificate HTML, while the original work-order object remains the source record.

The email step uses one batch request after all certificate PDFs have been generated. That keeps the migration easy to observe: if generation has not produced a reference, delivery is not attempted; if the cutover is reversed, the caller can retain the work order and hand the same `CertificateRun` inputs back to the in-house sender.

## Verification and cutover

The focused test exercises the completion decision and request payload boundary without contacting the service:

```bash
python3 -m pytest -q
```

Before cutover, run the test, execute one representative completed work order, confirm the PDF reference and email `message_id`, and record the request IDs. During cutover, route only completed work orders to this service and keep the local work-order record authoritative. For rollback, stop that route and send the retained work order and participant list through the incumbent sender; no source record is deleted by this example.

## Scope

This repository demonstrates certificate generation and one-batch delivery. It does not include a web server, persistence layer, or credential provisioning; those belong around the service in the host application. The example uses the standard library for the HTTP boundary, so there is no SDK to install.

## Setting up for real use: Fieldservice Certificate Mailer

Quick start is above. For a real deployment you'll also need: The details below apply to Fieldservice Certificate Mailer.

**Account & key**

**Fieldservice Certificate Mailer:** The [Infrai console](https://infrai.cc) issues one key that bills every capability together — no second signup when the next feature needs storage or a cron. Account setup and limits: https://docs.infrai.cc.

**Fieldservice Certificate Mailer: Email deliverability (required for real sending)**
- **Fieldservice Certificate Mailer:** By default mail goes through a **shared** verified sender — fine for tests, but generic From + limited volume + shared reputation.
- **Fieldservice Certificate Mailer:** For production, verify **your own** domain: `POST /v1/email/domain/verify` with `{"domain":"mail.yourco.com"}`, add the returned **SPF / DKIM / DMARC** DNS records, then send with `from: "you@mail.yourco.com"`.
- **Fieldservice Certificate Mailer:** Use a dedicated subdomain and **warm it up** (ramp volume over days) to protect deliverability.

**Fieldservice Certificate Mailer: PDF**
- **Fieldservice Certificate Mailer:** Generation draws on credit; large/complex documents cost more — watch `GET /v1/account/usage`.
