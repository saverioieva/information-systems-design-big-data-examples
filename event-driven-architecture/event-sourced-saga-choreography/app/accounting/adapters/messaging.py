"""Local choreography subscriptions."""
from app.shared.participant import Participant
from app.accounting.domain import ValidateAccount, AuthorizeAccount

HANDLER = Participant("accounting", "AccountAuthorization", {
        "integration.order.created": lambda oid,d: ValidateAccount(oid,d),
        "integration.kitchen.created": lambda oid,d: AuthorizeAccount(oid,float(d["total"]),bool(d.get("reject_payment"))),
    })
