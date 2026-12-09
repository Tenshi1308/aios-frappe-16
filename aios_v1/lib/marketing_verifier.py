"""Multimodal Vision Verifier for marketing posters against reference product photo and design plan."""

from __future__ import annotations

import base64
import json

from aios_v1.lib.error_utils import log_exception
from aios_v1.lib.llm_client import chat_completion
from aios_v1.lib.marketing_vision import record_marketing_llm_usage
from aios_v1.services.usage import record_token_usage

VERIFIER_AGENT_KEY = "marketing-verifier"

VERIFIER_JSON_SCHEMA = {
	"type": "json_schema",
	"json_schema": {
		"name": "marketing_poster_verification",
		"strict": True,
		"schema": {
			"type": "object",
			"additionalProperties": False,
			"required": ["spatial_observation", "passed", "product_match", "label_readable", "no_garbled_text", "issues"],
			"properties": {
				"spatial_observation": {"type": "string"},
				"passed": {"type": "boolean"},
				"product_match": {"type": "boolean"},
				"label_readable": {"type": "boolean"},
				"no_garbled_text": {"type": "boolean"},
				"issues": {
					"type": "array",
					"items": {"type": "string"},
				},
			},
		},
	},
}

_VERIFIER_SYSTEM_PROMPT = (
	"Anda adalah Quality Assurance visual independen untuk poster pemasaran produk. "
	"Bandingkan Foto 1 (foto produk asli) dengan Foto 2 (poster hasil generate) terhadap Design Plan yang diberikan. "
	"Periksa secara ketat:\n"
	"0. spatial_observation (WAJIB ISI PERTAMA): tulis observasi faktual 1 kalimat mengenai Foto 2 — "
	"sebutkan letak produk pada kanvas (berada di sisi kiri/tengah/kanan), arah hadap aktual bagian depan/layar "
	"produk (menghadap kiri/depan/kanan), sudut kamera aktual, dan perbandingannya dengan arahan Design Plan. "
	"Bedakan secara tegas antara 'berada di sisi kanan kanvas' vs 'bagian depan atau layar menghadap ke kanan'.\n"
	"1. product_match: apakah bentuk, warna, kemasan, dan identitas produk di poster konsisten dengan Foto 1.\n"
	"2. label_readable: apakah merek/label utama pada kemasan produk asli tetap terbaca wajar tanpa rusak parah.\n"
	"3. no_garbled_text: apakah poster bebas dari huruf kacau/AI slop. "
	"Periksa ejaan headline utama dan teks promosi yang diminta secara ketat: bila terdapat typo mencolok, "
	"huruf kacau/hilang, atau teks terpotong pada headline utama maupun teks promo wajib, wajib set "
	"no_garbled_text=false dan passed=false serta catat kesalahannya di issues. "
	"Jika Design Plan memilih mode foto produk estetik TANPA teks poster/headline, JANGAN menganggap ketiadaan "
	"teks promosi tambahan sebagai kekurangan; cukup pastikan label asli kemasan tetap rapi dan tidak muncul teks "
	"promosi acak yang tidak diminta.\n"
	"4. kesesuaian arahan spesifik Design Plan: periksa apakah instruksi objektif yang diminta (seperti arah "
	"pencahayaan/bayangan yang jelas diminta, letak kiri/kanan, arah hadap/orientasi produk bila disebut seperti "
	"menghadap kiri atau kanan, maupun kehadiran teks headline atau badge promo bila tercantum) benar-benar tampak "
	"konsisten dengan spatial_observation pada Foto 2. Fokus pada ketidaksesuaian yang jelas dan objektif; toleransi "
	"variasi artistik minor selama maksud Design Plan terpenuhi.\n"
	"5. passed: true HANYA jika seluruh syarat di atas terpenuhi; jika headline utama salah eja/kacau "
	"(no_garbled_text=false) atau arahan spesifik Design Plan jelas terlewat (mis. arah cahaya bertentangan, letak atau "
	"arah hadap/orientasi produk berlawanan dari permintaan, atau elemen promo yang diminta hilang), set passed=false "
	"dan catat di issues.\n"
	"6. issues: daftar singkat kekurangan konkret jika ada (array kosong jika passed=true)."
)


def _is_no_text_design_plan(design_plan: str) -> bool:
	lowered = " ".join(str(design_plan or "").lower().split())
	return any(
		cue in lowered
		for cue in ("tanpa teks", "tanpa headline", "no text", "no-text", "text-free")
	)


def _failsafe_result(issue: str) -> dict:
	return {
		"spatial_observation": "",
		"passed": False,
		"product_match": False,
		"label_readable": False,
		"no_garbled_text": False,
		"issues": [issue],
	}


def _record_verifier_usage(user: str, branch: str, usage: dict) -> None:
	record_marketing_llm_usage(user, branch, VERIFIER_AGENT_KEY, usage, record_fn=record_token_usage)


def _parse_verifier_response(raw_text: str) -> dict | None:
	cleaned = str(raw_text or "").strip()
	if not cleaned:
		return None
	try:
		parsed = json.loads(cleaned)
	except (TypeError, ValueError) as exc:
		log_exception("AIOS Marketing Verifier Parse", exc=exc)
		return None
	if not isinstance(parsed, dict):
		log_exception("AIOS Marketing Verifier Parse", context="respons verifier bukan JSON object")
		return None

	bool_keys = ("passed", "product_match", "label_readable", "no_garbled_text")
	for key in bool_keys:
		if not isinstance(parsed.get(key), bool):
			log_exception("AIOS Marketing Verifier Parse", context=f"field {key} bukan boolean")
			return None

	raw_issues = parsed.get("issues")
	if not isinstance(raw_issues, list):
		log_exception("AIOS Marketing Verifier Parse", context="field issues bukan list")
		return None
	issues = [str(item).strip() for item in raw_issues if str(item or "").strip()][:10]

	product_match = parsed["product_match"]
	label_readable = parsed["label_readable"]
	no_garbled_text = parsed["no_garbled_text"]
	passed = bool(parsed["passed"] and product_match and label_readable and no_garbled_text)
	if not passed and not issues:
		issues = ["Poster belum memenuhi standar konsistensi visual atau keterbacaan teks."]

	return {
		"spatial_observation": str(parsed.get("spatial_observation") or "").strip(),
		"passed": passed,
		"product_match": product_match,
		"label_readable": label_readable,
		"no_garbled_text": no_garbled_text,
		"issues": issues,
	}


def verify_poster(
	reference_bytes: bytes,
	reference_mime: str,
	generated_bytes: bytes,
	generated_mime: str,
	design_plan: str,
	user: str,
	branch: str = "marketing",
) -> dict:
	"""Verify generated poster against reference product photo and Design Plan via multimodal LLM."""
	if not reference_bytes or not generated_bytes:
		log_exception("AIOS Marketing Verifier Input", context="bytes gambar kosong")
		return _failsafe_result("Gambar referensi atau hasil poster kosong untuk diverifikasi.")

	ref_b64 = base64.b64encode(bytes(reference_bytes)).decode("ascii")
	gen_b64 = base64.b64encode(bytes(generated_bytes)).decode("ascii")
	safe_plan = str(design_plan or "").strip()[:3000]

	no_text_note = (
		"\nCatatan mode: Design Plan memilih mode TANPA TEKS POSTER. Jangan gagalkan poster hanya karena tidak ada teks promosi atau headline tambahan."
		if _is_no_text_design_plan(safe_plan)
		else ""
	)

	messages = [
		{"role": "system", "content": _VERIFIER_SYSTEM_PROMPT},
		{
			"role": "user",
			"content": [
				{
					"type": "text",
					"text": (
						f"Design Plan:\n{safe_plan}\n\n"
						"Foto 1 adalah foto produk asli. Foto 2 adalah poster hasil generate. "
						"Evaluasi Foto 2 terhadap Foto 1 dan Design Plan."
						f"{no_text_note}"
					),
				},
				{
					"type": "image_url",
					"image_url": {"url": f"data:{reference_mime};base64,{ref_b64}"},
				},
				{
					"type": "image_url",
					"image_url": {"url": f"data:{generated_mime};base64,{gen_b64}"},
				},
			],
		},
	]

	usage: dict = {}
	try:
		raw_reply = chat_completion(
			messages=messages,
			max_tokens=512,
			temperature=0.0,
			response_format=VERIFIER_JSON_SCHEMA,
			usage=usage,
		)
	except Exception as exc:
		log_exception("AIOS Marketing Verifier Call", exc=exc)
		_record_verifier_usage(user, branch, usage)
		return _failsafe_result("Verifikasi visual gagal dijalankan.")

	_record_verifier_usage(user, branch, usage)
	if usage.get("failed"):
		log_exception("AIOS Marketing Verifier Failed", context="chat_completion menandai usage.failed=True")
		return _failsafe_result("Layanan verifikasi visual tidak merespons.")

	parsed = _parse_verifier_response(raw_reply)
	if parsed is None:
		return _failsafe_result("Hasil verifikasi visual tidak dapat diparse.")
	return parsed
