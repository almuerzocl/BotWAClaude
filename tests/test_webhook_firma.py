"""Pruebas de la firma del webhook. Sin red: se importan módulos con variables de entorno falsas."""
import hashlib, hmac, json, os, sys
os.environ.update({
    "ANTHROPIC_API_KEY": "x", "WHATSAPP_TOKEN": "x", "WHATSAPP_PHONE_NUMBER_ID": "1",
    "WHATSAPP_VERIFY_TOKEN": "v", "GOOGLE_SHEETS_ID": "s", "GOOGLE_SERVICE_ACCOUNT_JSON": "{}",
    "WHATSAPP_APP_SECRET": "secreto-de-prueba",
})
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402

client = TestClient(main.app)  # sin 'with': no ejecuta el lifespan (no toca Google ni Redis)
BODY = json.dumps({"entry": [{"changes": [{"value": {"messages": []}}]}]}).encode()

def firma(raw, secreto="secreto-de-prueba"):
    return "sha256=" + hmac.new(secreto.encode(), raw, hashlib.sha256).hexdigest()

def post(raw, headers=None):
    return client.post("/webhook", content=raw, headers={"content-type": "application/json", **(headers or {})})

def test_sin_firma_rechaza():
    assert post(BODY).status_code == 403

def test_firma_falsa_rechaza():
    assert post(BODY, {"X-Hub-Signature-256": firma(BODY, "otro")}).status_code == 403

def test_firma_sobre_otro_cuerpo_rechaza():
    assert post(BODY, {"X-Hub-Signature-256": firma(b"{}")}).status_code == 403

def test_formato_invalido_rechaza():
    assert post(BODY, {"X-Hub-Signature-256": "md5=abc"}).status_code == 403

def test_firma_valida_acepta():
    r = post(BODY, {"X-Hub-Signature-256": firma(BODY)})
    assert r.status_code == 200 and r.json() == {"status": "no_messages"}

def test_firma_valida_json_roto_da_400():
    raw = b"{no es json"
    assert post(raw, {"X-Hub-Signature-256": firma(raw)}).status_code == 400

def test_cuerpo_enorme_da_413():
    raw = b"a" * (main.MAX_WEBHOOK_BYTES + 1)
    assert post(raw, {"X-Hub-Signature-256": firma(raw)}).status_code == 413

def test_error_interno_no_filtra_detalle():
    raw = json.dumps({"entry": []}).encode()  # provoca IndexError
    r = post(raw, {"X-Hub-Signature-256": firma(raw)})
    assert r.status_code == 200 and r.json() == {"status": "error"}

def test_verificacion_get_sigue_funcionando():
    assert client.get("/webhook", params={"hub.verify_token": "v", "hub.challenge": "42"}).text == "42"
    assert client.get("/webhook", params={"hub.verify_token": "mal"}).status_code == 403
