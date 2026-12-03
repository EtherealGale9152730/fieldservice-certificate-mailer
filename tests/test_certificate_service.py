from src.certificate_service import WorkOrder, certify_and_mail


class RecordingClient:
    def __init__(self) -> None:
        self.generated = None
        self.emailed = None

    def generate_certificate(self, work_order, request_id):
        self.generated = (work_order, request_id)
        return "pdf-ref-1042"

    def email_certificates(self, work_orders, pdf_reference, request_id):
        self.emailed = (work_orders, pdf_reference, request_id)
        return "message-1042"


def test_completed_work_order_generates_then_mails_one_certificate():
    work_order = WorkOrder(
        "WO-1042", "Lin Wei", "lin.wei@example.com", "completed", ("after.jpg",), "Verified restart."
    )
    client = RecordingClient()

    result = certify_and_mail(work_order, client)

    assert result.pdf_reference == "pdf-ref-1042"
    assert result.message_id == "message-1042"
    assert client.emailed[0] == [work_order]
    assert client.emailed[1] == "pdf-ref-1042"
    assert client.generated[1] == client.emailed[2]


def test_dispatched_work_without_follow_up_is_not_certified():
    work_order = WorkOrder("WO-1043", "Lin Wei", "lin.wei@example.com", "completed", (), " ")

    try:
        certify_and_mail(work_order, RecordingClient())
    except ValueError as exc:
        assert "follow-up" in str(exc)
    else:
        raise AssertionError("incomplete follow-up must not produce a certificate")


def test_explicit_run_id_is_reused():
    order = WorkOrder('WO-1', 'Name', 'recipient@example.com', 'completed', (), 'Done')
    client = RecordingClient()
    assert certify_and_mail(order, client, request_id='stable-run').request_id == 'stable-run'
    assert client.generated[1] == client.emailed[2] == 'stable-run'


def test_pdf_request_includes_idempotency_key():
    from src.certificate_service import InfraiClient
    client = InfraiClient('test')
    calls = []
    client._post = lambda *args: calls.append(args) or {'url': 'pdf-url'}
    order = WorkOrder('WO-1', 'Name', 'recipient@example.com', 'completed', (), 'Done')
    assert client.generate_certificate(order, 'stable-run') == 'pdf-url'
    assert calls[0][1]['idempotency_key'] == 'stable-run'


def test_batch_parses_message_ids_and_rejects_unsent_messages():
    import pytest
    from src.certificate_service import InfraiClient, InfraiError
    client = InfraiClient('test')
    order = WorkOrder('WO-1', 'Name', 'recipient@example.com', 'completed', (), 'Done')
    for field in ('results', 'messages'):
        client._post = lambda *args: {field: [{'id': 'actual-id', 'status': 'sent'}]}
        assert client.email_certificates([order], 'pdf-url', 'run') == 'actual-id'
    for result in ({'id': 'id', 'status': 'failed'}, {'id': 'id', 'status': 'suppressed'}, {'status': 'sent'}):
        client._post = lambda *args: {'results': [result]}
        with pytest.raises(InfraiError):
            client.email_certificates([order], 'pdf-url', 'run')
