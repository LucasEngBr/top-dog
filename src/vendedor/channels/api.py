"""API HTTP: webhook do WhatsApp Business Platform (Cloud API), endpoint de teste e fila de aprovação.

    uvicorn vendedor.channels.api:app --reload

Variáveis: WHATSAPP_VERIFY_TOKEN, WHATSAPP_TOKEN, WHATSAPP_PHONE_NUMBER_ID, WHATSAPP_API_VERSION,
VENDEDOR_ADMIN_TOKEN (protege /approvals). Sem WHATSAPP_TOKEN as mensagens não são enviadas
(apenas registradas) — modo seguro para desenvolvimento.
"""
from __future__ import annotations

import logging
import os

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from ..orchestrator.engine import SalesOrchestrator

log = logging.getLogger("vendedor.api")
app = FastAPI(title="Vendedor", version="0.1.0")
_bot: SalesOrchestrator | None = None


def bot() -> SalesOrchestrator:
    global _bot
    if _bot is None:
        _bot = SalesOrchestrator()
    return _bot


def admin(x_admin_token: str | None = Header(default=None)) -> None:
    expected = os.environ.get("VENDEDOR_ADMIN_TOKEN")
    if not expected or x_admin_token != expected:
        raise HTTPException(401, "token de administrador inválido ou não configurado")


# ------------------------------------------------------------------ envio WhatsApp
def send_whatsapp(to: str, text: str) -> bool:
    token, phone_id = os.environ.get("WHATSAPP_TOKEN"), os.environ.get("WHATSAPP_PHONE_NUMBER_ID")
    if not token or not phone_id:
        log.info("WhatsApp não configurado; mensagem para %s não enviada", to)
        return False
    version = os.environ.get("WHATSAPP_API_VERSION", "v21.0")
    r = httpx.post(
        f"https://graph.facebook.com/{version}/{phone_id}/messages",
        headers={"Authorization": f"Bearer {token}"},
        json={"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": text}},
        timeout=20,
    )
    if r.status_code >= 300:
        log.error("Falha no envio WhatsApp: %s %s", r.status_code, r.text[:300])
        return False
    return True


# ------------------------------------------------------------------ webhook
@app.get("/webhook/whatsapp", response_class=PlainTextResponse)
def verify(mode: str = Query(alias="hub.mode"), token: str = Query(alias="hub.verify_token"),
           challenge: str = Query(alias="hub.challenge")):
    if mode == "subscribe" and token == os.environ.get("WHATSAPP_VERIFY_TOKEN"):
        return challenge
    raise HTTPException(403, "verificação falhou")


@app.post("/webhook/whatsapp")
async def receive(request: Request):
    body = await request.json()
    for entry in body.get("entry", []):
        for change in entry.get("changes", []):
            for msg in change.get("value", {}).get("messages", []) or []:
                if msg.get("type") != "text":
                    continue  # MVP: só texto
                sender, text = msg["from"], msg["text"]["body"]
                turn = bot().handle(f"wa:{sender}", text, channel="whatsapp")
                if turn.send:
                    send_whatsapp(sender, turn.reply)
    return {"ok": True}


# ------------------------------------------------------------------ teste / integração genérica
class ChatIn(BaseModel):
    customer_id: str
    text: str
    channel: str = "api"


@app.post("/chat")
def chat(inp: ChatIn, _: None = Depends(admin)):
    t = bot().handle(inp.customer_id, inp.text, inp.channel)
    return {"reply": t.reply, "send": t.send, "needs_approval": t.needs_approval, "handoff": t.handoff,
            "reason": t.reason, "stage": t.state.stage if t.state else None,
            "situation": t.selection.situation if t.selection else None,
            "violations": [v.model_dump() for v in t.violations]}


# ------------------------------------------------------------------ aprovação humana
@app.get("/approvals")
def approvals(_: None = Depends(admin)):
    return bot().store.pending_approvals()


class ApproveIn(BaseModel):
    approve: bool = True
    text: str | None = None


@app.post("/approvals/{approval_id}")
def resolve(approval_id: int, inp: ApproveIn, _: None = Depends(admin)):
    b = bot()
    if not inp.approve:
        return b.store.resolve_approval(approval_id, False)
    res = b.approve(approval_id, inp.text)
    if not res:
        raise HTTPException(404)
    cid = res["customer_id"]
    if cid.startswith("wa:") and not res["final_text"].startswith(("[HANDOFF]", "[PEDIDO]", "[RETORNO]")):
        res["delivered"] = send_whatsapp(cid[3:], res["final_text"])
    return res
