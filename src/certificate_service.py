"""Domain workflow for completed field-service work orders."""

from __future__ import annotations

import json
import os
import time
import uuid
from dataclasses import dataclass
from typing import Any
from urllib import request
from urllib.error import HTTPError


class InfraiError(RuntimeError):
    """A business result returned in the Infrai response envelope."""


@dataclass(frozen=True)
class WorkOrder:
    work_order_id: str
    participant_name: str
    participant_email: str
    dispatch_status: str
    photo_references: tuple[str, ...]
    technician_follow_up: str


@dataclass(frozen=True)
class CertificateRun:
    pdf_reference: str
    message_id: str
    request_id: str


class InfraiClient:
    def __init__(self, api_key: str, base_url: str = "https://api.infrai.cc") -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")

    def _post(self, path: str, payload: dict[str, Any], request_id: str) -> dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        for attempt in range(4):
            req = request.Request(
                f"{self.base_url}{path}",
                data=body,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                    "X-Request-Id": request_id,
                },
                method="POST",
            )
            try:
                with request.urlopen(req, timeout=30) as response:
                    status = response.status
                    raw = response.read().decode("utf-8")
                    headers = response.headers
            except HTTPError as exc:
                status = exc.code
                raw = exc.read().decode("utf-8")
                headers = exc.headers
            except Exception as exc:
                raise InfraiError(f"transport error: {exc}") from exc

            envelope = json.loads(raw)
            if not envelope.get("ok"):
                error = envelope.get("error") or {"message": "request rejected"}
                if status == 429 and attempt < 3:
                    retry_after = float(headers.get("Retry-After", "0"))
                    time.sleep(max(retry_after, 2**attempt))
                    continue
                raise InfraiError(str(error))
            if status >= 500:
                raise InfraiError(f"service response: {status}")
            return envelope.get("data") or {}
        raise InfraiError("request retry limit reached")

    def generate_certificate(self, work_order: WorkOrder, request_id: str) -> str:
        evidence = ", ".join(work_order.photo_references) or "No photo references"
        html = (
            "<h1>Completion Certificate</h1>"
            f"<p>Participant: {work_order.participant_name}</p>"
            f"<p>Work order: {work_order.work_order_id}</p>"
            f"<p>Dispatch: {work_order.dispatch_status}</p>"
            f"<p>Technician follow-up: {work_order.technician_follow_up}</p>"
            f"<p>Photo evidence: {evidence}</p>"
        )
        # Infrai capability: infrai.pdf.generate
        data = self._post(
            "/v1/pdf/generate",
            {"html": html, "page_size": "A4", "orientation": "portrait", "store": True, "idempotency_key": request_id},
            request_id,
        )
        return str(data.get("pdf") or data.get("url") or data.get("id"))

    def email_certificates(self, work_orders: list[WorkOrder], pdf_reference: str, request_id: str) -> str:
        recipients = [work_order.participant_email for work_order in work_orders]
        data = self._post(
            "/v1/email/batch/send",
            {
                "messages": [
                    {
                        "to": recipient,
                        "subject": "Field-service completion certificate",
                        "body": f"Your completion certificate is available at {pdf_reference}.",
                    }
                    for recipient in recipients
                ],
                "idempotency_key": request_id,
            },
            request_id,
        )
        results = data.get("results") or data.get("messages")
        if not isinstance(results, list) or len(results) != len(recipients):
            raise InfraiError("batch response is missing per-message results")
        message_ids = []
        for result in results:
            if not isinstance(result, dict):
                raise InfraiError("invalid batch message result")
            if result.get("status") in {"failed", "suppressed"} or result.get("error"):
                raise InfraiError(f"batch message was not sent: {result}")
            message_id = result.get("message_id") or result.get("id")
            if not message_id:
                raise InfraiError("batch message result is missing its message ID")
            message_ids.append(str(message_id))
        return ",".join(message_ids)


def certify_and_mail(
    work_order: WorkOrder, client: InfraiClient | None = None, *, request_id: str | None = None
) -> CertificateRun:
    if work_order.dispatch_status != "completed" or not work_order.technician_follow_up.strip():
        raise ValueError("a completed dispatch with technician follow-up is required")
    active_client = client or InfraiClient(os.environ["INFRAI_API_KEY"])
    request_id = request_id or str(uuid.uuid4())
    pdf_reference = active_client.generate_certificate(work_order, request_id)
    message_id = active_client.email_certificates([work_order], pdf_reference, request_id)
    return CertificateRun(pdf_reference, message_id, request_id)
