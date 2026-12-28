import hmac
import hashlib
import requests
from typing import Dict, Any, Optional, Tuple
from config import (
    MP_ACCESS_TOKEN,
    MP_WEBHOOK_SECRET,
    APP_PUBLIC_URL,
    MP_WEBHOOK_URL,
    PLANS_CATALOG,
)
from core.auth import record_and_activate_payment

MP_API_BASE = "https://api.mercadopago.com"


class MercadoPagoClient:
    """
    Cliente oficial REST para Mercado Pago Checkout Pro y verificación de pagos.
    Soporta tanto links dinámicos con external_reference (recomendado) como
    verificación automática vía Webhook y retorno por URL.
    """

    def __init__(
        self,
        access_token: Optional[str] = None,
        webhook_secret: Optional[str] = None,
        timeout: int = 15,
    ):
        self.access_token = (access_token if access_token is not None else MP_ACCESS_TOKEN).strip()
        self.webhook_secret = (webhook_secret if webhook_secret is not None else MP_WEBHOOK_SECRET).strip()
        self.timeout = timeout

    def is_configured(self) -> bool:
        return bool(self.access_token)

    def is_sandbox(self) -> bool:
        return self.access_token.startswith("TEST-")

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    @staticmethod
    def parse_external_reference(ext_ref: str) -> Tuple[Optional[int], Optional[str]]:
        """Extrae (usuario_id, plan_id) de 'legalia:{user_id}:{plan_id}'."""
        if not ext_ref or not str(ext_ref).startswith("legalia:"):
            return None, None
        parts = str(ext_ref).split(":")
        if len(parts) < 3:
            return None, None
        try:
            uid = int(parts[1])
        except ValueError:
            uid = None
        plan_id = parts[2].strip() if parts[2].strip() in PLANS_CATALOG else None
        return uid, plan_id

    @staticmethod
    def infer_plan_from_amount(amount: float) -> str:
        """Si un pago vino de un link estático sin metadata, deduce el plan por monto."""
        try:
            amt = round(float(amount))
        except Exception:
            return "pro_mensual"
        for plan_id, info in PLANS_CATALOG.items():
            if abs(amt - info["precio_ars"]) <= 50:
                return plan_id
        return "premium_mensual" if amt >= 65000 else "pro_mensual"

    def create_checkout_preference(
        self,
        user: Dict[str, Any],
        plan_id: str,
        custom_price: Optional[float] = None,
        app_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Genera un link de pago Checkout Pro vinculado al usuario y plan elegidos.
        """
        if plan_id not in PLANS_CATALOG:
            return {"success": False, "error": f"Plan desconocido: {plan_id}"}

        plan_info = PLANS_CATALOG[plan_id]

        # Si no hay Access Token, usar link estático de respaldo si fue configurado
        if not self.is_configured():
            static_url = (plan_info.get("static_link") or "").strip()
            if static_url:
                return {"success": True, "url": static_url, "mode": "static_link"}
            return {
                "success": False,
                "error": "Mercado Pago no configurado (falta MP_ACCESS_TOKEN o link de pago en .env).",
            }

        base_url = (app_url or APP_PUBLIC_URL or "http://localhost:8501").rstrip("/")
        unit_price = float(custom_price if custom_price is not None else plan_info["precio_ars"])
        ext_ref = f"legalia:{user['id']}:{plan_id}"

        payload: Dict[str, Any] = {
            "items": [
                {
                    "id": plan_id,
                    "title": f"LEGAL IA — {plan_info['nombre']}",
                    "description": plan_info["descripcion"],
                    "quantity": 1,
                    "currency_id": "ARS",
                    "unit_price": unit_price,
                }
            ],
            "payer": {
                "name": user.get("nombre_completo", ""),
                "email": user.get("email", ""),
            },
            "external_reference": ext_ref,
            "metadata": {
                "usuario_id": int(user["id"]),
                "plan_id": plan_id,
                "email": user.get("email", ""),
            },
            "back_urls": {
                "success": f"{base_url}/?mp_return=success",
                "pending": f"{base_url}/?mp_return=pending",
                "failure": f"{base_url}/?mp_return=failure",
            },
            "statement_descriptor": "LEGAL IA",
        }

        if base_url.startswith("https://"):
            payload["auto_return"] = "approved"

        if MP_WEBHOOK_URL and MP_WEBHOOK_URL.startswith("https://"):
            payload["notification_url"] = MP_WEBHOOK_URL

        try:
            res = requests.post(
                f"{MP_API_BASE}/checkout/preferences",
                headers=self._headers(),
                json=payload,
                timeout=self.timeout,
            )
            if res.status_code in (200, 201):
                data = res.json()
                pay_url = data.get("sandbox_init_point") if self.is_sandbox() else data.get("init_point")
                return {
                    "success": True,
                    "url": pay_url or data.get("init_point"),
                    "preference_id": data.get("id"),
                    "mode": "sandbox" if self.is_sandbox() else "production",
                }
            return {
                "success": False,
                "error": f"Mercado Pago HTTP {res.status_code}: {res.text[:250]}",
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    def verify_payment(self, payment_id: str) -> Dict[str, Any]:
        """Consulta el estado real y verificado de un pago en la API de Mercado Pago."""
        if not self.is_configured():
            return {"success": False, "error": "MP_ACCESS_TOKEN no configurado."}
        try:
            res = requests.get(
                f"{MP_API_BASE}/v1/payments/{str(payment_id).strip()}",
                headers=self._headers(),
                timeout=self.timeout,
            )
            if res.status_code == 200:
                return {"success": True, "payment": res.json()}
            return {
                "success": False,
                "error": f"Error consultando pago {payment_id}: HTTP {res.status_code}",
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    def verify_webhook_signature(
        self,
        x_signature: str,
        x_request_id: str,
        data_id: str,
    ) -> bool:
        """
        Verifica la firma HMAC-SHA256 oficial de Mercado Pago (cabecera x-signature).
        Si MP_WEBHOOK_SECRET no está configurado, permite continuar porque el pago
        igualmente se verifica contra la API oficial de Mercado Pago.
        """
        if not self.webhook_secret:
            return True
        if not x_signature or not data_id:
            return False

        ts = ""
        v1 = ""
        for part in x_signature.split(","):
            kv = part.strip().split("=", 1)
            if len(kv) == 2:
                k, v = kv[0].strip(), kv[1].strip()
                if k == "ts":
                    ts = v
                elif k == "v1":
                    v1 = v
        if not ts or not v1:
            return False

        manifest = f"id:{data_id};request-id:{x_request_id or ''};ts:{ts};"
        expected = hmac.new(
            self.webhook_secret.encode("utf-8"),
            manifest.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, v1)

    def process_payment_notification(self, payment_id: str, origen: str = "webhook") -> Dict[str, Any]:
        """
        Verifica el pago contra Mercado Pago y, si está aprobado, activa o renueva
        automáticamente la suscripción del abogado en la base de datos.
        """
        ver = self.verify_payment(payment_id)
        if not ver.get("success"):
            return {"activated": False, "error": ver.get("error")}

        p = ver["payment"]
        estado = str(p.get("status") or "").lower()
        monto = float(p.get("transaction_amount") or 0)
        moneda = str(p.get("currency_id") or "ARS")
        ext_ref = str(p.get("external_reference") or "")
        metadata = p.get("metadata") or {}
        payer = p.get("payer") or {}
        email_pagador = str(metadata.get("email") or payer.get("email") or "").strip().lower()

        uid, plan_id = self.parse_external_reference(ext_ref)
        if not uid and metadata.get("usuario_id"):
            try:
                uid = int(metadata["usuario_id"])
            except Exception:
                uid = None
        if not plan_id and metadata.get("plan_id") in PLANS_CATALOG:
            plan_id = metadata["plan_id"]
        if not plan_id:
            plan_id = self.infer_plan_from_amount(monto)

        dias = PLANS_CATALOG.get(plan_id, {}).get("dias", 30)

        res = record_and_activate_payment(
            mp_payment_id=str(p.get("id") or payment_id),
            plan_asignado=plan_id,
            dias=dias,
            usuario_id=uid,
            email_pagador=email_pagador,
            monto=monto,
            moneda=moneda,
            estado=estado,
            origen=origen,
            raw_ref=ext_ref,
        )
        res["payment_status"] = estado
        res["monto"] = monto
        return res
