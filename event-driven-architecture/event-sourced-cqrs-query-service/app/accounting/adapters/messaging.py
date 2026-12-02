"""Local Saga message-to-command adapter."""
from app.accounting.domain import ValidateAccount, AuthorizeAccount
from app.shared.replies import _execute

class AccountingSagaHandler:
    def handle(self, store, incoming):
        oid, kind, data = incoming["order_id"], incoming["type"], incoming["data"]
        if kind == "command.account.validate":
            command = ValidateAccount(oid, data)
            # Later retries of validation report its original decision, not a payment failure.
            reply = lambda s: "reply.account.invalid" if s["status"] == "INVALID" else "reply.account.validated"
        elif kind == "command.account.authorize":
            command = AuthorizeAccount(oid, float(data["amount"]), bool(data.get("reject")))
            reply = lambda s: "reply.account.declined" if s["status"] == "DECLINED" else "reply.account.authorized"
        else:
            raise ValueError(f"Unknown Accounting Saga command: {kind}")
        return _execute(store, "accounting", "AccountAuthorization", incoming, command, reply)
