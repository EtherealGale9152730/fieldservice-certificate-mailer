import os

from src.certificate_service import WorkOrder, certify_and_mail


def main() -> None:
    if not os.environ.get("INFRAI_API_KEY"):
        raise SystemExit("Set INFRAI_API_KEY before running this example")
    participant_email = os.environ.get("CERTIFICATE_RECIPIENT")
    if not participant_email:
        raise SystemExit("Set CERTIFICATE_RECIPIENT before running this example")
    work_order = WorkOrder(
        work_order_id="WO-1042",
        participant_name="Lin Wei",
        participant_email=participant_email,
        dispatch_status="completed",
        photo_references=("panel-before.jpg", "panel-after.jpg"),
        technician_follow_up="Replaced the damaged panel and verified the restart.",
    )
    result = certify_and_mail(work_order, request_id=os.environ.get("CERTIFICATE_REQUEST_ID"))
    print(f"certificate={result.pdf_reference} message_id={result.message_id} request_id={result.request_id}")


if __name__ == "__main__":
    main()
