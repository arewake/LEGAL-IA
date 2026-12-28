"""
Servidor receptor de Webhooks de Mercado Pago para LEGAL IA.
Permite la activación instantánea y 24/7 de membresías PRO y PREMIUM cuando un
abogado realiza un pago, incluso si cierra el navegador antes de volver a la app.

Ejecución local / en VPS:
    python webhook_server.py
    (escucha por defecto en http://0.0.0.0:8502/webhook/mercadopago)
"""

import os
import uvicorn
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route
from core.mercadopago_client import MercadoPagoClient


async def health(request):
    return JSONResponse({
        "status": "ok",
        "service": "LEGAL IA - Mercado Pago Webhook",
        "mp_configured": MercadoPagoClient().is_configured(),
    })


async def mercadopago_webhook(request):
    mp = MercadoPagoClient()

    try:
        body = await request.json()
    except Exception:
        body = {}

    q = request.query_params
    topic = q.get("type") or q.get("topic") or body.get("type") or body.get("topic") or ""
    data_obj = body.get("data") if isinstance(body.get("data"), dict) else {}
    payment_id = q.get("data.id") or q.get("id") or data_obj.get("id") or ""

    # Ignorar eventos que no son de pago (ej. merchant_order, plan, etc.)
    if topic and "payment" not in str(topic).lower():
        return JSONResponse({"status": "ignored", "topic": topic}, status_code=200)

    if not payment_id:
        return JSONResponse({"status": "ignored", "reason": "sin payment_id"}, status_code=200)

    # Validar firma HMAC si MP_WEBHOOK_SECRET está configurado
    x_sig = request.headers.get("x-signature", "")
    x_req_id = request.headers.get("x-request-id", "")
    if not mp.verify_webhook_signature(x_sig, x_req_id, str(payment_id)):
        return JSONResponse({"status": "invalid_signature"}, status_code=401)

    res = mp.process_payment_notification(str(payment_id), origen="webhook")
    return JSONResponse({"status": "processed", "result": res}, status_code=200)


app = Starlette(
    routes=[
        Route("/health", health, methods=["GET"]),
        Route("/webhook/mercadopago", mercadopago_webhook, methods=["POST", "GET"]),
    ]
)


if __name__ == "__main__":
    port = int(os.getenv("WEBHOOK_PORT", "8502"))
    uvicorn.run(app, host="0.0.0.0", port=port)
