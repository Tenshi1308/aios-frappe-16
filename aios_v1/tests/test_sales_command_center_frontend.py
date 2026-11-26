"""Static contract tests for Sales Command Center frontend (Task 4+).

Runs without Frappe or node_modules by inspecting TypeScript/Vue source files directly.
"""

import json
import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_DIR = REPO_ROOT / "frontend"
FRONTEND_SRC = FRONTEND_DIR / "src"
PACKAGE_JSON = FRONTEND_DIR / "package.json"
TOKENS_CSS = FRONTEND_SRC / "styles" / "tokens.css"
BASE_CSS = FRONTEND_SRC / "styles" / "base.css"
TYPES_TS = FRONTEND_SRC / "types" / "index.ts"
API_MODULES_TS = FRONTEND_SRC / "api" / "modules.ts"
MOCK_MODULES_TS = FRONTEND_SRC / "api" / "mock" / "modules.ts"
WINDOW_MANAGER_TS = FRONTEND_SRC / "composables" / "useWindowManager.ts"
MODULES_STORE_TS = FRONTEND_SRC / "stores" / "modules.ts"
MODULE_WINDOW_VUE = FRONTEND_SRC / "components" / "module" / "ModuleWindow.vue"
DOMAIN_WINDOW_VUE = FRONTEND_SRC / "components" / "domain" / "DomainWindow.vue"
DOMAIN_COMMAND_SECTION_VUE = FRONTEND_SRC / "components" / "domain" / "DomainCommandSection.vue"
SALES_MONTHLY_CHART_VUE = FRONTEND_SRC / "components" / "domain" / "SalesMonthlyChart.vue"
DOCUMENT_DETAIL_WINDOW_VUE = FRONTEND_SRC / "components" / "windows" / "DocumentDetailWindow.vue"
PAGINATION_BAR_VUE = FRONTEND_SRC / "components" / "base" / "PaginationBar.vue"
CHANNEL_FLAGS_WINDOW_VUE = FRONTEND_SRC / "components" / "windows" / "ChannelFlagsWindow.vue"
PENDING_DRAFTS_WINDOW_VUE = FRONTEND_SRC / "components" / "windows" / "PendingDraftsWindow.vue"
START_MENU_VUE = FRONTEND_SRC / "components" / "shell" / "StartMenu.vue"
SETTINGS_WINDOW_VUE = FRONTEND_SRC / "components" / "windows" / "SettingsWindow.vue"
INSIGHTS_WINDOW_VUE = FRONTEND_SRC / "components" / "windows" / "InsightsWindow.vue"
INSIGHTS_FILTER_TS = FRONTEND_SRC / "composables" / "insightsFilter.ts"
DESKTOP_VIEW_VUE = FRONTEND_SRC / "views" / "DesktopView.vue"
CHAT_STORE_TS = FRONTEND_SRC / "stores" / "chat.ts"
WINDOW_HOST_VUE = FRONTEND_SRC / "components" / "shell" / "WindowHost.vue"

COLOR_LITERAL_RE = re.compile(
	r"(?<![\w-])#[0-9a-fA-F]{3,8}\b|\brgba?\s*\(",
	re.IGNORECASE,
)


def _extract_brace_block(text: str, anchor_pattern: str) -> str | None:
	match = re.search(anchor_pattern, text, re.DOTALL)
	if not match:
		return None
	start = match.end() - 1
	depth = 0
	for idx in range(start, len(text)):
		if text[idx] == "{":
			depth += 1
		elif text[idx] == "}":
			depth -= 1
			if depth == 0:
				return text[match.start() : idx + 1]
	return text[match.start() :]


class TestSalesCommandCenterFrontendTask4(unittest.TestCase):
	def test_types_and_api_define_command_center_and_document_contracts(self) -> None:
		types_src = TYPES_TS.read_text(encoding="utf-8")
		api_src = API_MODULES_TS.read_text(encoding="utf-8")
		mock_src = MOCK_MODULES_TS.read_text(encoding="utf-8")

		for symbol in (
			"QuotationConversionBreakdown",
			"DomainCardAction",
			"DocumentActionContext",
			"ModulePresetLabel",
			"SalesCommandCenterData",
			"MonthlySalesPoint",
			"CommandActionItem",
			"CommandActionTarget",
			"DocumentDetailField",
			"DocumentDetailData",
		):
			self.assertIn(symbol, types_src, f"Missing type {symbol} in types/index.ts")

		card_action_block = _extract_brace_block(types_src, r"export interface DomainCardAction\s*\{")
		self.assertIsNotNone(card_action_block)
		assert card_action_block is not None
		self.assertIn("filters?:", card_action_block)

		domain_card_block = _extract_brace_block(types_src, r"export interface DomainCard\s*\{")
		self.assertIsNotNone(domain_card_block)
		assert domain_card_block is not None
		for field in ("delta_percent", "previous_value", "breakdown", "action"):
			self.assertIn(field, domain_card_block, f"DomainCard missing {field}")
		self.assertIn("percent", types_src)

		filters_block = _extract_brace_block(types_src, r"export interface ModuleFilters\s*\{")
		self.assertIsNotNone(filters_block)
		assert filters_block is not None
		self.assertIn("name?:", filters_block)
		self.assertIn("preset?:", filters_block)

		module_meta_block = _extract_brace_block(types_src, r"export interface ModuleMeta\s*\{")
		self.assertIsNotNone(module_meta_block)
		assert module_meta_block is not None
		self.assertIn("has_detail?:", module_meta_block)

		modules_api_block = _extract_brace_block(types_src, r"export interface ModulesApi\s*\{")
		self.assertIsNotNone(modules_api_block)
		assert modules_api_block is not None
		self.assertIn("fetchSalesCommandCenter", modules_api_block)
		self.assertIn("fetchDocumentDetail", modules_api_block)

		allowed_keys_match = re.search(
			r"const ALLOWED_FILTER_KEYS[^=]*=\s*new Set\(\[(.*?)\]\)",
			api_src,
			re.DOTALL,
		)
		self.assertIsNotNone(allowed_keys_match, "ALLOWED_FILTER_KEYS not found in api/modules.ts")
		assert allowed_keys_match is not None
		allowed_body = allowed_keys_match.group(1)
		self.assertIn("'name'", allowed_body)
		self.assertIn("'preset'", allowed_body)

		map_module_meta_block = _extract_brace_block(api_src, r"function mapModuleMeta\([^)]*\)[^{]*\{")
		self.assertIsNotNone(map_module_meta_block)
		assert map_module_meta_block is not None
		self.assertIn("has_detail", map_module_meta_block)

		self.assertIn("export async function fetchSalesCommandCenter", api_src)
		self.assertIn("sales_command_center", api_src)
		self.assertIn("export async function fetchDocumentDetail", api_src)
		self.assertIn(".document?", api_src)
		self.assertIn("mapDomainCard", api_src)
		map_card_block = _extract_brace_block(api_src, r"function mapDomainCard\([^)]*\)[^{]*\{")
		self.assertIsNotNone(map_card_block)
		assert map_card_block is not None
		for field in ("percent", "delta_percent", "previous_value", "breakdown", "action"):
			self.assertIn(field, map_card_block, f"mapDomainCard missing {field}")

		self.assertIn("export async function fetchSalesCommandCenter", mock_src)
		self.assertIn("export async function fetchDocumentDetail", mock_src)
		mock_detail_block = _extract_brace_block(
			mock_src, r"export async function fetchDocumentDetail\([^)]*\)[^{]*\{"
		)
		self.assertIsNotNone(mock_detail_block)
		assert mock_detail_block is not None
		self.assertNotIn("MOCK_MODULES[0]", mock_detail_block)
		self.assertIn("!mod.has_detail", mock_detail_block)
		self.assertIn("throw new Error", mock_detail_block)
		self.assertEqual(mock_src.count("has_detail: true"), 7)
		self.assertIn("satisfies ModulesApi", mock_src)

	def test_window_manager_accepts_size_hint_and_clamps_to_bounds(self) -> None:
		wm_src = WINDOW_MANAGER_TS.read_text(encoding="utf-8")
		open_block = _extract_brace_block(wm_src, r"function open\([^)]*\)\s*\{")
		self.assertIsNotNone(open_block, "open() not found in useWindowManager.ts")
		assert open_block is not None
		self.assertRegex(open_block, r"opts\?:\s*\{\s*w\?:\s*number;\s*h\?:\s*number\s*\}")
		self.assertIn("bounds()", open_block)
		self.assertIn("Math.min(", open_block)
		self.assertIn("opts?.w", open_block)
		self.assertIn("opts?.h", open_block)

	def test_modules_store_clears_stale_domain_data_and_supports_preset_and_document(self) -> None:
		store_src = MODULES_STORE_TS.read_text(encoding="utf-8")

		self.assertIn("_bootstrapPromise", store_src)
		load_bootstrap_block = _extract_brace_block(store_src, r"async loadBootstrap\([^)]*\)\s*\{")
		self.assertIsNotNone(load_bootstrap_block, "loadBootstrap not found in stores/modules.ts")
		assert load_bootstrap_block is not None
		self.assertNotIn("|| this.loading", load_bootstrap_block)
		self.assertIn("this._bootstrapPromise", load_bootstrap_block)
		self.assertIn("await this._bootstrapPromise", load_bootstrap_block)
		self.assertIn("finally", load_bootstrap_block)

		refresh_domain_block = _extract_brace_block(store_src, r"async refreshDomain\([^)]*\)\s*\{")
		self.assertIsNotNone(refresh_domain_block, "refreshDomain not found in stores/modules.ts")
		assert refresh_domain_block is not None
		catch_block = _extract_brace_block(refresh_domain_block, r"catch\s*\([^)]*\)\s*\{")
		self.assertIsNotNone(catch_block, "catch block missing in refreshDomain")
		assert catch_block is not None
		self.assertIn("delete this.domainData[key]", catch_block)

		open_domain_block = _extract_brace_block(store_src, r"async openDomain\([^)]*\)\s*\{")
		self.assertIsNotNone(open_domain_block)
		assert open_domain_block is not None
		self.assertIn("980", open_domain_block)
		self.assertIn("640", open_domain_block)

		open_module_block = _extract_brace_block(store_src, r"async openModule\([^)]*\)\s*\{")
		self.assertIsNotNone(open_module_block)
		assert open_module_block is not None
		self.assertIn("opts?: { filters?: ModuleFilters }", open_module_block)
		self.assertIn("opts?.filters", open_module_block)
		self.assertIn("refreshModule(key, { page: 1, filters: opts.filters })", open_module_block)

		self.assertIn("salesCommandCenter", store_src)
		self.assertIn("async refreshSalesCommandCenter(", store_src)
		self.assertIn("async refreshDocument(", store_src)
		open_doc_block = _extract_brace_block(store_src, r"async openDocument\([^)]*\)\s*\{")
		self.assertIsNotNone(open_doc_block, "openDocument not found in stores/modules.ts")
		assert open_doc_block is not None
		self.assertIn("`doc:${moduleKey}:${docName}`", open_doc_block)
		self.assertIn("documentContextByKey", store_src)
		self.assertIn("documentContextFor", store_src)
		self.assertIn("documentFor", store_src)
		self.assertIn("isDocumentLoading", store_src)
		self.assertIn("documentErrorFor", store_src)

	def test_module_window_uses_regular_filters_without_preset_chip_and_shared_pagination(self) -> None:
		vue_src = MODULE_WINDOW_VUE.read_text(encoding="utf-8")

		self.assertNotIn("mod-preset-chip", vue_src)
		self.assertNotIn("Hapus preset", vue_src)
		self.assertNotIn("onClearPreset", vue_src)
		self.assertIn("<PaginationBar", vue_src)

		payload_block = _extract_brace_block(vue_src, r"function currentFiltersPayload\([^)]*\)[^{]*\{")
		self.assertIsNotNone(payload_block)
		assert payload_block is not None
		self.assertIn("filterDefs.value", payload_block)
		self.assertNotIn("payload.preset", payload_block)

		self.assertIn("mod-row-clickable", vue_src)
		self.assertIn("has_detail", vue_src)
		self.assertIn("onOpenRow", vue_src)
		self.assertIn("modules.openDocument(props.moduleKey", vue_src)
		open_row_block = _extract_brace_block(vue_src, r"function onOpenRow\([^)]*\)[^{]*\{")
		self.assertIsNotNone(open_row_block)
		assert open_row_block is not None
		self.assertRegex(open_row_block, r"canOpenRow|has_detail")
		tr_match = re.search(r"<tr\s+v-for=\"\(row,\s*ri\) in rows\"[^>]*>", vue_src, re.DOTALL)
		self.assertIsNotNone(tr_match)
		assert tr_match is not None
		tr_tag = tr_match.group(0)
		self.assertIn(":class=", tr_tag)
		self.assertIn("mod-row-clickable", tr_tag)
		self.assertIn(":tabindex=", tr_tag)
		self.assertIn("@click=", tr_tag)
		self.assertIn("@keydown.enter", tr_tag)
		self.assertNotIn('class="mod-row-clickable"', tr_tag)


class TestSalesCommandCenterFrontendTask5(unittest.TestCase):
	def test_chart_js_installed_and_tree_shaken_without_hardcoded_colors(self) -> None:
		pkg = json.loads(PACKAGE_JSON.read_text(encoding="utf-8"))
		deps = pkg.get("dependencies", {})
		self.assertIn("chart.js", deps, "chart.js must be installed in frontend/package.json dependencies")

		self.assertTrue(SALES_MONTHLY_CHART_VUE.exists(), "SalesMonthlyChart.vue does not exist")
		vue_src = SALES_MONTHLY_CHART_VUE.read_text(encoding="utf-8")

		# Tree-shaken import from 'chart.js' (not 'chart.js/auto')
		self.assertIn("from 'chart.js'", vue_src)
		self.assertNotIn("chart.js/auto", vue_src)
		self.assertIn("Chart.register(", vue_src)
		for part in (
			"Chart",
			"BarController",
			"BarElement",
			"CategoryScale",
			"LinearScale",
			"Tooltip",
		):
			self.assertIn(part, vue_src, f"SalesMonthlyChart.vue missing Chart.js tree-shaken part {part}")

		# Dynamic CSS token reading via getComputedStyle
		self.assertIn("getComputedStyle", vue_src)
		self.assertIn("getPropertyValue", vue_src)
		for token in ("--accent", "--accent-soft", "--line", "--muted", "--fg", "--surface"):
			self.assertIn(token, vue_src, f"SalesMonthlyChart.vue missing CSS token {token}")

		# Theme / brand reactivity via MutationObserver on data-theme / data-brand
		self.assertIn("MutationObserver", vue_src)
		self.assertIn("data-theme", vue_src)
		self.assertIn("data-brand", vue_src)

		# Cleanup in onUnmounted
		self.assertIn("onUnmounted", vue_src)
		self.assertRegex(vue_src, r"\.destroy\(\)")
		self.assertRegex(vue_src, r"\.disconnect\(\)")

		# Formatting & types
		self.assertIn("MonthlySalesPoint", vue_src)
		self.assertIn("formatCurrency", vue_src)

		# Zero hardcoded colors (#hex / rgb / rgba)
		color_matches = COLOR_LITERAL_RE.findall(vue_src)
		self.assertEqual(
			color_matches,
			[],
			f"Hardcoded color literals found in SalesMonthlyChart.vue: {color_matches}",
		)

		# Chart height token in tokens.css and used in base.css
		tokens_src = TOKENS_CSS.read_text(encoding="utf-8")
		self.assertIn("--chart-h:", tokens_src)
		base_src = BASE_CSS.read_text(encoding="utf-8")
		self.assertIn("var(--chart-h)", base_src)


class TestSalesCommandCenterFrontendTask6(unittest.TestCase):
	def test_document_detail_window_mounted_in_window_host_and_has_ask_agent_only(self) -> None:
		self.assertTrue(
			DOCUMENT_DETAIL_WINDOW_VUE.exists(),
			"DocumentDetailWindow.vue does not exist",
		)
		doc_src = DOCUMENT_DETAIL_WINDOW_VUE.read_text(encoding="utf-8")
		host_src = WINDOW_HOST_VUE.read_text(encoding="utf-8")
		base_src = BASE_CSS.read_text(encoding="utf-8")

		# WindowHost mounts DocumentDetailWindow for w.id.startsWith('doc:') with safe indexOf(':', 4) parsing
		self.assertIn("DocumentDetailWindow", host_src)
		self.assertIn("<DocumentDetailWindow", host_src)
		self.assertIn("w.id.startsWith('doc:')", host_src)
		self.assertIn("indexOf(':', 4)", host_src)

		# DocumentDetailWindow props & store consumption
		self.assertIn("moduleKey", doc_src)
		self.assertIn("docName", doc_src)
		for symbol in (
			"useModulesStore",
			"documentFor",
			"documentContextFor",
			"isDocumentLoading",
			"documentErrorFor",
			"refreshDocument",
			"openModule",
			"useBranchesStore",
			"useChatStore",
			"useUiStore",
			"ErrorState",
		):
			self.assertIn(symbol, doc_src, f"DocumentDetailWindow.vue missing {symbol}")
		self.assertIn("actionContext?.summary", doc_src)
		self.assertIn("doc-action-context", doc_src)

		# Read-only fields & items table, mutually exclusive error/loading/detail, "Buka di daftar modul", and "Tanya agent"
		self.assertIn('v-if="error"', doc_src)
		self.assertIn('v-else-if="loading && !detail"', doc_src)
		self.assertNotIn('v-if="loading && !detail"', doc_src)
		self.assertLess(doc_src.index('v-if="error"'), doc_src.index('v-else-if="loading && !detail"'))
		self.assertIn("fields", doc_src)
		self.assertIn("items_columns", doc_src)
		self.assertIn("items", doc_src)
		self.assertIn("Buka di daftar modul", doc_src)
		self.assertIn("filters: { name:", doc_src)
		self.assertIn("Tanya agent", doc_src)
		self.assertIn("ui.openAgent()", doc_src)
		self.assertIn("chat.send(", doc_src)
		self.assertIn("Tolong jelaskan status dan tindak lanjut untuk dokumen", doc_src)

		# Dynamic branch resolution without hardcoding 'sales' or draft creation
		self.assertNotIn("'sales'", doc_src)
		self.assertNotIn('"sales"', doc_src)
		for forbidden in (
			"approveDraft",
			"rejectDraft",
			"closeDraft",
			"confirmDraftCashPayment",
			"create_draft",
			"createDraft",
		):
			self.assertNotIn(forbidden, doc_src, f"DocumentDetailWindow.vue must stay read-only ({forbidden})")

		# Zero hardcoded colors in DocumentDetailWindow.vue & base.css
		self.assertEqual(COLOR_LITERAL_RE.findall(doc_src), [])
		self.assertIn(".doc-win", base_src)
		self.assertIn('class="doc-body"', doc_src)
		self.assertIn(".doc-body", base_src)
		self.assertIn(".doc-table-wrap", base_src)
		self.assertIn("min-height: 180px;", base_src)
		self.assertEqual(COLOR_LITERAL_RE.findall(base_src), [])


class TestSalesCommandCenterFrontendTask7(unittest.TestCase):
	def test_domain_window_and_command_section_wire_clicks_briefing_chart_and_keep_template_domain_agnostic(
		self,
	) -> None:
		self.assertTrue(
			DOMAIN_COMMAND_SECTION_VUE.exists(),
			"DomainCommandSection.vue does not exist",
		)
		win_src = DOMAIN_WINDOW_VUE.read_text(encoding="utf-8")
		cmd_src = DOMAIN_COMMAND_SECTION_VUE.read_text(encoding="utf-8")
		base_src = BASE_CSS.read_text(encoding="utf-8")

		# DomainWindow wires DomainCommandSection, clickable KPI buttons, percent/delta/breakdown, and unread clear
		self.assertIn("DomainCommandSection", win_src)
		self.assertIn("<DomainCommandSection", win_src)
		self.assertIn('<button', win_src)
		self.assertIn("domain-card is-clickable", win_src)
		self.assertIn("onCardClick(card)", win_src)
		self.assertIn("modules.openModule(", win_src)
		self.assertIn("card.action.filters", win_src)
		self.assertNotIn("{ preset:", win_src)
		self.assertIn("'percent'", win_src)
		self.assertIn("delta_percent", win_src)
		self.assertIn("card.breakdown", win_src)
		self.assertIn("breakdownTooltip(card)", win_src)
		for label in ("Penuh", "Sebagian", "Tidak konversi", "Menunggu"):
			self.assertIn(label, win_src)
		# Layout ordering: KPI cards -> overview (chart+briefing) -> Shortcuts -> Tanya agent -> actions
		self.assertIn('section="overview"', win_src)
		self.assertIn('section="actions"', win_src)
		idx_cards = win_src.index("domain-cards")
		idx_overview = win_src.index('section="overview"')
		idx_shortcuts = win_src.index(">Shortcuts</h3>")
		idx_ask = win_src.index("domain-ask")
		idx_actions = win_src.index('section="actions"')
		self.assertLess(idx_cards, idx_overview)
		self.assertLess(idx_overview, idx_shortcuts)
		self.assertLess(idx_shortcuts, idx_ask)
		self.assertLess(idx_ask, idx_actions)
		self.assertIn("refreshSalesCommandCenter(true)", win_src)
		self.assertIn("clearProactiveUnread()", win_src)
		self.assertIn("<ErrorState", win_src)
		self.assertIn('v-if="error"', win_src)
		self.assertIn('v-else-if="loading && !entry"', win_src)
		self.assertIn('v-else-if="entry"', win_src)
		err_idx = win_src.index("<ErrorState")
		load_idx = win_src.index('v-else-if="loading && !entry"')
		entry_idx = win_src.index('v-else-if="entry"')
		self.assertLess(err_idx, load_idx)
		self.assertLess(load_idx, entry_idx)

		# Template of DomainWindow.vue must remain strictly domain-agnostic
		tpl_match = re.search(r"<template>(.*)</template>", win_src, re.DOTALL)
		self.assertIsNotNone(tpl_match)
		assert tpl_match is not None
		tpl_src = tpl_match.group(1)
		self.assertNotRegex(tpl_src, re.compile(r"\b(?:sales|finance|accounting|purchasing)\b", re.IGNORECASE))

		# DomainCommandSection wires SalesMonthlyChart, deterministic briefing, and daily/analytic actions
		self.assertIn("<SalesMonthlyChart", cmd_src)
		for symbol in (
			"headline",
			"highlights",
			"detector_counts",
			"note",
			"priority_group",
			"is_demo",
			"[DEMO]",
			"formatCurrency",
			"timing",
		):
			self.assertIn(symbol, cmd_src, f"DomainCommandSection.vue missing {symbol}")

		self.assertIn("target.kind === 'document'", cmd_src)
		self.assertIn("modules.openDocument(", cmd_src)
		self.assertIn("target.kind === 'module_filter'", cmd_src)
		self.assertIn("modules.openModule(", cmd_src)
		fmt_amount_block = _extract_brace_block(cmd_src, r"function formatActionAmount\([^)]*\)[^{]*\{")
		self.assertIsNotNone(fmt_amount_block)
		assert fmt_amount_block is not None
		self.assertIn("amount !== 0", fmt_amount_block)
		self.assertNotIn("amount > 0", fmt_amount_block)

		for forbidden in (
			"approveDraft",
			"rejectDraft",
			"closeDraft",
			"confirmDraftCashPayment",
			"create_draft",
			"createDraft",
		):
			self.assertNotIn(forbidden, cmd_src, f"DomainCommandSection.vue must stay read-only ({forbidden})")
			self.assertNotIn(forbidden, win_src, f"DomainWindow.vue must stay read-only ({forbidden})")

		# Responsive 2-column / 1-column styling and zero hardcoded colors
		self.assertIn(".domain-command-grid", base_src)
		self.assertIn("@container", base_src)
		self.assertIn(".domain-card.is-clickable", base_src)
		self.assertIn(".domain-badge-demo", base_src)
		self.assertEqual(COLOR_LITERAL_RE.findall(win_src), [])
		self.assertEqual(COLOR_LITERAL_RE.findall(cmd_src), [])
		self.assertEqual(COLOR_LITERAL_RE.findall(base_src), [])


class TestSalesCommandCenterFrontendTask8(unittest.TestCase):
	def test_insight_proaktif_absorbed_into_sales_domain(self) -> None:
		self.assertFalse(
			INSIGHTS_WINDOW_VUE.exists(),
			"InsightsWindow.vue must be deleted after Command Center absorption",
		)
		self.assertFalse(
			INSIGHTS_FILTER_TS.exists(),
			"insightsFilter.ts must be deleted after Command Center absorption",
		)

		host_src = WINDOW_HOST_VUE.read_text(encoding="utf-8")
		self.assertNotIn("InsightsWindow", host_src)
		self.assertNotIn("insightsFilter", host_src)
		self.assertNotIn("w.id === 'insights'", host_src)

		desk_src = DESKTOP_VIEW_VUE.read_text(encoding="utf-8")
		self.assertNotIn("insightsFilter", desk_src)
		self.assertNotIn("setInsightsFilter", desk_src)
		self.assertNotIn("id: 'insights'", desk_src)
		self.assertNotIn("wm.open('insights'", desk_src)
		query_fn = _extract_brace_block(desk_src, r"async function openInsightsFromQuery\([^)]*\)\s*\{")
		self.assertIsNotNone(query_fn, "openInsightsFromQuery must be async and await bootstrap/settings")
		assert query_fn is not None
		self.assertIn("await", query_fn)
		self.assertTrue(
			"loadBootstrap" in query_fn or "bootstrapReady" in query_fn or "loadSettings" in query_fn,
			"openInsightsFromQuery must await bootstrap/settings before checking Sales activation",
		)
		self.assertIn("domainByKey('sales')", query_fn)
		self.assertIn("openDomain('sales')", query_fn)
		self.assertIn("clearProactiveUnread()", query_fn)
		self.assertIn("proactiveReady", query_fn)

		chat_src = CHAT_STORE_TS.read_text(encoding="utf-8")
		self.assertNotIn("insightsFilter", chat_src)
		self.assertNotIn("setInsightsFilter", chat_src)
		open_win_match = re.search(
			r"onOpenWindow\s*:\s*async\s*\([^)]*\)\s*=>\s*\{.*?\n\s*\},",
			chat_src,
			re.DOTALL,
		)
		self.assertIsNotNone(open_win_match, "async onOpenWindow handler not found in stores/chat.ts")
		assert open_win_match is not None
		open_win_body = open_win_match.group(0)
		self.assertIn("'insights'", open_win_body)
		self.assertIn("if (!modules.bootstrapped)", open_win_body)
		self.assertIn("await modules.loadBootstrap()", open_win_body)
		self.assertIn("if (!modules.domainByKey('sales')) return;", open_win_body)
		self.assertNotIn("modules.bootstrapped && !modules.domainByKey('sales')", open_win_body)
		self.assertLess(open_win_body.index("domainByKey('sales')"), open_win_body.index("openDomain('sales')"))
		self.assertIn("openDomain('sales')", open_win_body)
		self.assertIn("clearProactiveUnread()", open_win_body)
		self.assertNotIn("useWindowManager().open(", open_win_body)

		poll_fn = _extract_brace_block(chat_src, r"async pollProactiveInsights\([^)]*\)\s*\{")
		self.assertIsNotNone(poll_fn, "pollProactiveInsights not found in stores/chat.ts")
		assert poll_fn is not None
		self.assertIn("useWindowManager().windows.some", poll_fn)
		self.assertIn("'domain:sales'", poll_fn)
		self.assertIn("!w.min", poll_fn)
		self.assertIn("clearProactiveUnread()", poll_fn)

		domain_win_src = DOMAIN_WINDOW_VUE.read_text(encoding="utf-8")
		self.assertIn("useWindowManager", domain_win_src)
		self.assertIn("isWindowVisibleAndActive", domain_win_src)
		self.assertIn("isWindowOpenAndVisible", domain_win_src)
		self.assertIn("wm.activeId.value", domain_win_src)
		self.assertIn("chat.proactiveUnreadCount", domain_win_src)
		self.assertIn("clearProactiveUnread()", domain_win_src)

		# K9 Settings tab must remain intact
		settings_src = SETTINGS_WINDOW_VUE.read_text(encoding="utf-8")
		self.assertIn("id: 'proactive'", settings_src)
		self.assertIn("label: 'Insight Proaktif'", settings_src)


class TestSalesCommandCenterPaginationContract(unittest.TestCase):
	def test_types_api_mock_store_and_ui_wire_paginated_actions_without_hardcoded_colors(self) -> None:
		types_src = TYPES_TS.read_text(encoding="utf-8")
		api_src = API_MODULES_TS.read_text(encoding="utf-8")
		mock_src = MOCK_MODULES_TS.read_text(encoding="utf-8")
		store_src = MODULES_STORE_TS.read_text(encoding="utf-8")
		cmd_src = DOMAIN_COMMAND_SECTION_VUE.read_text(encoding="utf-8")
		base_src = BASE_CSS.read_text(encoding="utf-8")

		# 1. Types
		for sym in (
			"CommandActionGroup",
			"CommandActionCounts",
			"SalesCommandCenterQuery",
			"actions_group",
			"actions_total",
			"actions_page",
			"actions_page_size",
			"actions_total_pages",
			"actions_counts",
		):
			self.assertIn(sym, types_src, f"types/index.ts missing {sym}")

		# 2. API & Mock query params and pagination metadata
		for src_name, src in (("api/modules.ts", api_src), ("api/mock/modules.ts", mock_src)):
			fn_block = _extract_brace_block(src, r"export async function fetchSalesCommandCenter\([^)]*\)[^{]*\{")
			self.assertIsNotNone(fn_block, f"fetchSalesCommandCenter missing in {src_name}")
			assert fn_block is not None
			for key in ("group", "page", "actions_total", "actions_page", "actions_total_pages", "actions_counts"):
				self.assertIn(key, fn_block, f"{src_name}::fetchSalesCommandCenter missing {key}")

		# 3. Store: summary requests top 5 daily; full list requests 20 per page
		self.assertIn("salesActionsOpen", store_src)
		self.assertIn("salesActionsPageSize: 20", store_src)
		refresh_cc = _extract_brace_block(store_src, r"async refreshSalesCommandCenter\([^)]*\)\s*\{")
		self.assertIsNotNone(refresh_cc)
		assert refresh_cc is not None
		self.assertIn("group: 'daily'", refresh_cc)
		self.assertIn("page: 1", refresh_cc)
		self.assertIn("pageSize: 5", refresh_cc)
		for action_name in ("openSalesActionsList", "closeSalesActionsList", "loadSalesActionsPage"):
			self.assertIn(action_name, store_src, f"stores/modules.ts missing {action_name}")

		# 4. UI: max 5 daily summary items, top-right Lihat semua / Kembali toggle + top-left total badge,
		#    short 2-line action rows without inline summary, cardless actions section, compact briefing chips, group filter tabs, shared PaginationBar
		format_src = (FRONTEND_SRC / "utils" / "format.ts").read_text(encoding="utf-8")
		self.assertIn("export function formatCompactCurrency", format_src)
		self.assertIn("formatCompactCurrency", cmd_src)
		self.assertIn("domain-detector-label", cmd_src)
		self.assertIn("SUMMARY_DAILY_LIMIT = 5", cmd_src)
		self.assertIn("domain-cmd-actions-section", cmd_src)
		self.assertNotIn("domain-cmd-actions-panel", cmd_src)
		self.assertIn("domain-cmd-head-left", cmd_src)
		self.assertIn("domain-cmd-head-right", cmd_src)
		self.assertLess(cmd_src.index("domain-cmd-head-left"), cmd_src.index("domain-cmd-head-right"))
		self.assertIn("domain-cmd-total-badge", cmd_src)
		self.assertIn("domain-actions-toggle-btn", cmd_src)
		self.assertIn("Lihat semua tindakan", cmd_src)
		self.assertIn("Kembali ke ringkasan", cmd_src)
		self.assertGreater(
			cmd_src.index("Lihat semua tindakan"),
			cmd_src.index("domain-cmd-head-right"),
		)
		self.assertNotIn("domain-action-summary", cmd_src)
		self.assertNotIn("domain-actions-more", cmd_src)
		self.assertIn("summary: item.summary", cmd_src)
		for label in ("Semua", "Harian", "Analitik"):
			self.assertIn(label, cmd_src, f"DomainCommandSection.vue missing {label}")
		for legacy in ("Sebelumnya", "Berikutnya", "pageSlots", "domain-page-btn"):
			self.assertNotIn(legacy, cmd_src, f"Legacy pagination token found in DomainCommandSection.vue: {legacy}")
		self.assertIn("<PaginationBar", cmd_src)
		self.assertIn("modules.salesActionsError", cmd_src)
		self.assertIn(".domain-filter-tab", base_src)
		self.assertIn(".domain-cmd-head-left", base_src)
		self.assertIn(".domain-cmd-head-right", base_src)
		self.assertIn(".domain-cmd-actions-section", base_src)
		self.assertEqual(COLOR_LITERAL_RE.findall(cmd_src), [])
		self.assertEqual(COLOR_LITERAL_RE.findall(base_src), [])

		# Konversi Penawaran uses compact one-line breakdown labels without ellipsis clipping
		win_src = DOMAIN_WINDOW_VUE.read_text(encoding="utf-8")
		for compact_label in ("Seb.", "Tdk konv.", "Tunggu"):
			self.assertIn(compact_label, win_src)
		bd_css = re.search(r"\.domain-card-breakdown\s*\{[^}]*\}", base_src)
		self.assertIsNotNone(bd_css)
		assert bd_css is not None
		self.assertNotIn("ellipsis", bd_css.group(0))
		self.assertIn("flex-wrap: nowrap", bd_css.group(0))

	def test_shared_pagination_bar_used_everywhere_and_start_menu_and_drafts_table(self) -> None:
		# Shared PaginationBar format "< X / Y >"
		self.assertTrue(PAGINATION_BAR_VUE.exists(), "PaginationBar.vue missing")
		pg_src = PAGINATION_BAR_VUE.read_text(encoding="utf-8")
		self.assertIn("chevron-left", pg_src)
		self.assertIn("chevron-right", pg_src)
		self.assertIn(" / ", pg_src)
		self.assertEqual(COLOR_LITERAL_RE.findall(pg_src), [])

		for comp_name, comp_path in (
			("DomainCommandSection.vue", DOMAIN_COMMAND_SECTION_VUE),
			("ModuleWindow.vue", MODULE_WINDOW_VUE),
			("ChannelFlagsWindow.vue", CHANNEL_FLAGS_WINDOW_VUE),
		):
			src = comp_path.read_text(encoding="utf-8")
			self.assertIn("PaginationBar", src, f"{comp_name} missing PaginationBar")
			self.assertIn("<PaginationBar", src, f"{comp_name} missing <PaginationBar")
			self.assertNotIn("Sebelumnya", src, f"{comp_name} still contains old Sebelumnya pagination")
			self.assertNotIn("Berikutnya", src, f"{comp_name} still contains old Berikutnya pagination")
			self.assertEqual(COLOR_LITERAL_RE.findall(src), [])

		# StartMenu Bidang uses AppIcon synced with DesktopView (not AgentAvatar in mod-grid)
		start_src = START_MENU_VUE.read_text(encoding="utf-8")
		bidang_section = start_src.split('class="mod-grid"')[1].split('<h3 class="sec">AI agents</h3>')[0]
		self.assertIn("<AppIcon", bidang_section)
		self.assertIn("d.icon", bidang_section)
		self.assertNotIn("AgentAvatar", bidang_section)
		self.assertEqual(COLOR_LITERAL_RE.findall(start_src), [])

		# PendingDraftsWindow uses table with required columns and opens documents inside Desk (no /app/ redirect or target=_blank)
		pd_src = PENDING_DRAFTS_WINDOW_VUE.read_text(encoding="utf-8")
		self.assertIn("<table", pd_src)
		for col in ("Tipe", "Nama", "Cabang", "Dibuat", "Kedaluwarsa", "Status"):
			self.assertIn(f"<th>{col}</th>", pd_src, f"PendingDraftsWindow missing table header {col}")
		self.assertIn("doc-table", pd_src)
		self.assertIn("openExecutedDocument", pd_src)
		self.assertIn("modules.openDocument(", pd_src)
		self.assertNotIn("/app/", pd_src)
		self.assertNotIn('target="_blank"', pd_src)
		self.assertEqual(COLOR_LITERAL_RE.findall(pd_src), [])

		# Repo-wide check: zero /app/ Desk document redirect links in frontend/src/components
		for vue_path in (FRONTEND_SRC / "components").rglob("*.vue"):
			content = vue_path.read_text(encoding="utf-8")
			self.assertNotIn("/app/", content, f"Forbidden /app/ redirect found in {vue_path}")


class TestUnifikasiRonde2Guards(unittest.TestCase):
	"""Permanent static pytest guards for Finto Desk UI unification (Ronde 2)."""

	def test_unified_desk_refresh_button_and_refresh_icon(self) -> None:
		base_src = BASE_CSS.read_text(encoding="utf-8")
		self.assertIn(".desk-refresh", base_src)
		self.assertIn(".desk-refresh.is-icon", base_src)
		for legacy_css in (".domain-refresh", ".doc-refresh"):
			self.assertNotIn(legacy_css, base_src, f"Legacy {legacy_css} still in base.css")

		for path, forbidden_cls in (
			(MODULE_WINDOW_VUE, ".mod-refresh"),
			(FRONTEND_SRC / "components" / "windows" / "FilesWindow.vue", ".files-refresh"),
			(SETTINGS_WINDOW_VUE, ".settings-refresh-btn"),
			(CHANNEL_FLAGS_WINDOW_VUE, ".cf-btn {"),
		):
			src = path.read_text(encoding="utf-8")
			self.assertIn("desk-refresh", src, f"{path.name} missing desk-refresh")
			self.assertNotIn(forbidden_cls, src, f"{path.name} still defines {forbidden_cls}")

		for icon_win in (PENDING_DRAFTS_WINDOW_VUE, CHANNEL_FLAGS_WINDOW_VUE):
			src = icon_win.read_text(encoding="utf-8")
			self.assertIn("desk-refresh is-icon", src, f"{icon_win.name} missing desk-refresh is-icon")
			self.assertIn('name="refresh"', src, f"{icon_win.name} must use refresh icon")
			self.assertNotIn('name="history"', src, f"{icon_win.name} still uses history icon")

		cf_src = CHANNEL_FLAGS_WINDOW_VUE.read_text(encoding="utf-8")
		self.assertNotIn('button-class="cf-btn"', cf_src)

	def test_zero_native_select_in_components(self) -> None:
		native_select_re = re.compile(r"<select\b", re.IGNORECASE)
		for vue_path in (FRONTEND_SRC / "components").rglob("*.vue"):
			content = vue_path.read_text(encoding="utf-8")
			self.assertIsNone(
				native_select_re.search(content),
				f"Forbidden native <select> found in {vue_path}",
			)
		settings_src = SETTINGS_WINDOW_VUE.read_text(encoding="utf-8")
		self.assertIn("<FintoSelect", settings_src)
		self.assertIn("newStaffPersona", settings_src)

	def test_artifact_xlsx_uses_thead_like_csv(self) -> None:
		artifact_src = (FRONTEND_SRC / "components" / "windows" / "ArtifactWindow.vue").read_text(
			encoding="utf-8"
		)
		self.assertIn("sheetRows[0]", artifact_src)
		self.assertIn("sheetRows.slice(1)", artifact_src)
		xlsx_section = artifact_src.split("mode === 'xlsx'")[1]
		self.assertIn("<thead>", xlsx_section)
		self.assertIn("<th ", xlsx_section)

	def test_chat_input_aligned_to_780px_thread(self) -> None:
		base_src = BASE_CSS.read_text(encoding="utf-8")
		for selector in (r"\.ap-ctx", r"\.ap-input", r"\.ap-foot"):
			match = re.search(rf"{selector}\s*\{{([^}}]*)\}}", base_src, re.DOTALL)
			self.assertIsNotNone(match, f"Missing CSS rule for {selector}")
			assert match is not None
			body = match.group(1)
			self.assertIn("max-width: 780px", body, f"{selector} missing max-width: 780px")
			self.assertTrue(
				"margin-inline: auto" in body or "margin: 0 auto" in body,
				f"{selector} missing horizontal auto centering",
			)
		prompts_match = re.search(r"\.ap-prompts\s*\{([^}]*)\}", base_src, re.DOTALL)
		assert prompts_match is not None
		self.assertIn("width: 100%", prompts_match.group(1))
		self.assertIn("margin-inline: auto", prompts_match.group(1))

	def test_settings_meta_grid_replaced_with_doc_field(self) -> None:
		settings_src = SETTINGS_WINDOW_VUE.read_text(encoding="utf-8")
		self.assertNotIn("meta-grid", settings_src)
		self.assertNotIn("meta-item", settings_src)
		self.assertIn("doc-fields", settings_src)
		self.assertIn("doc-field", settings_src)

	def test_unified_desk_state_dashed_and_desk_error(self) -> None:
		base_src = BASE_CSS.read_text(encoding="utf-8")
		state_match = re.search(r"\.desk-state\s*\{([^}]*)\}", base_src, re.DOTALL)
		self.assertIsNotNone(state_match, "base.css missing .desk-state rule")
		assert state_match is not None
		self.assertIn("1px dashed var(--line)", state_match.group(1))
		self.assertRegex(base_src, r"\.desk-error\s*\{")

		pd_src = PENDING_DRAFTS_WINDOW_VUE.read_text(encoding="utf-8")
		self.assertNotIn('button-class="pd-retry"', pd_src)
		self.assertNotIn(".pd-retry", pd_src)

		for path, forbidden_tokens in (
			(MODULE_WINDOW_VUE, ("mod-state", "mod-error", "mod-banner")),
			(DOMAIN_WINDOW_VUE, ("domain-state", "domain-error", "domain-banner")),
			(DOMAIN_COMMAND_SECTION_VUE, ("domain-cmd-state", "domain-cmd-empty", "domain-error", "domain-banner")),
			(DOCUMENT_DETAIL_WINDOW_VUE, ("doc-state", "doc-empty", "doc-error", "doc-banner")),
			(PENDING_DRAFTS_WINDOW_VUE, ("pd-empty", "pd-error")),
			(CHANNEL_FLAGS_WINDOW_VUE, ("cf-empty", "cf-error")),
			(FRONTEND_SRC / "components" / "windows" / "FilesWindow.vue", ("files-empty", "files-error")),
			(FRONTEND_SRC / "components" / "windows" / "ArtifactWindow.vue", ("aw-note", "aw-error")),
			(SETTINGS_WINDOW_VUE, ("settings-state", "settings-error")),
		):
			src = path.read_text(encoding="utf-8")
			self.assertTrue("desk-state" in src or "desk-error" in src, f"{path.name} missing desk-state/desk-error")
			for tok in forbidden_tokens:
				self.assertNotIn(tok, src, f"{path.name} still uses {tok}")

		ac_src = (FRONTEND_SRC / "components" / "windows" / "ApprovalCardWindow.vue").read_text(encoding="utf-8")
		self.assertNotIn("ac-empty", ac_src)
		self.assertIn("desk-state", ac_src)
		self.assertIn("desk-error", ac_src)
		self.assertIn('v-else class="ac-note"', ac_src)

	def test_files_window_uses_doc_table(self) -> None:
		files_src = (FRONTEND_SRC / "components" / "windows" / "FilesWindow.vue").read_text(encoding="utf-8")
		self.assertIn("doc-table-wrap", files_src)
		self.assertIn("doc-table", files_src)
		self.assertNotIn("files-list-head", files_src)
		self.assertNotIn("files-row", files_src)

	def test_shell_headings_use_h3_sec_and_permanent_guards(self) -> None:
		start_src = START_MENU_VUE.read_text(encoding="utf-8")
		self.assertIn('<h3 class="sec">Bidang</h3>', start_src)
		self.assertIn('<h3 class="sec">AI agents</h3>', start_src)
		self.assertNotIn("<h4>", start_src)

		search_src = (FRONTEND_SRC / "components" / "shell" / "SearchFlyout.vue").read_text(encoding="utf-8")
		self.assertIn('<h3 class="sec">', search_src)
		self.assertNotIn("<h5>", search_src)

		base_src = BASE_CSS.read_text(encoding="utf-8")
		self.assertNotIn(".fl-head h4", base_src)
		self.assertNotIn(".sr-group h5", base_src)
		self.assertIn(".sr-group .sec", base_src)

		table_tag_re = re.compile(r"<table\b[^>]*>", re.IGNORECASE)
		competing_cls_re = re.compile(
			r"\.(?!doc-table\b|desk-refresh\b|desk-error\b|tg-error\b|persona-error\b|is-error\b)"
			r"[a-z]+-(?:table|dl|refresh|empty|error|section-title)\b"
		)
		for vue_path in (FRONTEND_SRC / "components").rglob("*.vue"):
			content = vue_path.read_text(encoding="utf-8")
			for m in table_tag_re.finditer(content):
				self.assertIn("doc-table", m.group(0), f"Non-doc-table <table> in {vue_path}")
			bad = competing_cls_re.findall(content)
			self.assertEqual(bad, [], f"Competing scoped pattern {bad} found in {vue_path}")


class TestUnifikasiRonde3Guards(unittest.TestCase):
	def test_chat_prompts_aligned_to_780px(self) -> None:
		base_src = BASE_CSS.read_text(encoding="utf-8")
		for selector in (r"\.ap-thread-inner", r"\.ap-prompts", r"\.ap-input"):
			match = re.search(rf"{selector}\s*\{{([^}}]*)\}}", base_src, re.DOTALL)
			self.assertIsNotNone(match, f"Missing CSS rule for {selector}")
			assert match is not None
			body = match.group(1)
			self.assertIn("max-width: 780px", body, f"{selector} missing max-width: 780px")
			self.assertTrue(
				"margin-inline: auto" in body or "margin: 0 auto" in body,
				f"{selector} missing horizontal auto centering",
			)
		prompts_match = re.search(r"\.ap-prompts\s*\{([^}]*)\}", base_src, re.DOTALL)
		assert prompts_match is not None
		self.assertIn("width: 100%", prompts_match.group(1))
		self.assertIn("margin-inline: auto", prompts_match.group(1))

	def test_compact_module_filters_and_400ms_debounce(self) -> None:
		pkg = json.loads(PACKAGE_JSON.read_text(encoding="utf-8"))
		self.assertIn("@vuepic/vue-datepicker", pkg.get("dependencies", {}))

		date_range_vue = FRONTEND_SRC / "components" / "base" / "FintoDateRange.vue"
		self.assertTrue(date_range_vue.exists(), "FintoDateRange.vue missing")
		dr_src = date_range_vue.read_text(encoding="utf-8")
		self.assertIn("@vuepic/vue-datepicker", dr_src)
		self.assertIn("teleport", dr_src)
		self.assertIn(":dark", dr_src)
		self.assertIn("text-input", dr_src)
		self.assertEqual(COLOR_LITERAL_RE.findall(dr_src), [])

		mod_src = MODULE_WINDOW_VUE.read_text(encoding="utf-8")
		self.assertIn("<FintoDateRange", mod_src)
		self.assertIn("<FintoSelect", mod_src)
		self.assertNotIn('type="date"', mod_src)
		self.assertNotIn(":type=\"f.type === 'date'", mod_src)
		self.assertNotIn(">Terapkan<", mod_src)
		self.assertNotIn(">\n            Reset\n", mod_src)
		self.assertIn('name="x"', mod_src)
		self.assertIn("400", mod_src)

		search_src = (FRONTEND_SRC / "components" / "shell" / "SearchFlyout.vue").read_text(encoding="utf-8")
		self.assertIn("400", search_src)
		self.assertNotIn("180", search_src)

		dm_src = (REPO_ROOT / "aios_v1" / "lib" / "desktop_modules.py").read_text(encoding="utf-8")
		self.assertIn('"type": "date_range"', dm_src)
		self.assertIn('"type": "select"', dm_src)
		self.assertIn('"key": "q"', dm_src)
		self.assertIn("frappe.get_meta", dm_src)

		desktop_api_src = (REPO_ROOT / "aios_v1" / "api" / "desktop.py").read_text(encoding="utf-8")
		self.assertIn("or_filters", desktop_api_src)
		self.assertIn('search_fields', desktop_api_src)

	def test_shortened_detector_labels_in_registries_and_mock(self) -> None:
		sp_src = (REPO_ROOT / "aios_v1" / "lib" / "sales_proactive.py").read_text(encoding="utf-8")
		labels_block = sp_src.split("_DETECTOR_LABELS = (")[1].split("\n)\n")[0]
		schedule_block = sp_src.split("_DEFAULT_SCHEDULE = {")[1].split("\n}\n")[0]
		for block in (labels_block, schedule_block):
			self.assertIn("Pengiriman SO", block)
			self.assertIn("Surat Jalan", block)
			self.assertNotIn("Monitor Pengiriman SO", block)
			self.assertNotIn("Surat Jalan Belum Ditagih", block)

		mock_src = MOCK_MODULES_TS.read_text(encoding="utf-8")
		self.assertIn("label: 'Pengiriman SO'", mock_src)
		self.assertIn("label: 'Surat Jalan'", mock_src)
		self.assertNotIn("Monitor Pengiriman SO", mock_src)
		self.assertNotIn("Surat Jalan Belum Ditagih", mock_src)

		cmd_src = DOMAIN_COMMAND_SECTION_VUE.read_text(encoding="utf-8")
		self.assertIn(':title="formatDetectorChipFull(det)"', cmd_src)
		base_src = BASE_CSS.read_text(encoding="utf-8")
		label_match = re.search(r"\.domain-detector-label\s*\{([^}]*)\}", base_src, re.DOTALL)
		self.assertIsNotNone(label_match)
		assert label_match is not None
		self.assertIn("white-space: nowrap", label_match.group(1))
		self.assertIn("text-overflow: ellipsis", label_match.group(1))

	def test_theme_3pos_toggle_moved_to_design_tab(self) -> None:
		settings_src = SETTINGS_WINDOW_VUE.read_text(encoding="utf-8")
		general_section = settings_src.split("<!-- Halaman UMUM -->")[1].split("<!-- Halaman DESAIN -->")[0]
		design_section = settings_src.split("<!-- Halaman DESAIN -->")[1].split("<!-- Halaman PERCAKAPAN -->")[0]

		self.assertNotIn("Tema tampilan", general_section)
		self.assertNotIn("theme-group", general_section)
		self.assertNotIn("theme-opt-btn", settings_src)

		self.assertIn("Tema tampilan", design_section)
		self.assertIn('role="radiogroup"', design_section)
		self.assertIn("theme-tri-toggle", design_section)
		self.assertIn("theme-tri-thumb", design_section)
		self.assertNotIn("tetap diatur terpisah pada halaman Umum", design_section)

	def test_compact_quota_card_without_remaining_or_clock(self) -> None:
		settings_src = SETTINGS_WINDOW_VUE.read_text(encoding="utf-8")
		self.assertNotIn("Sisa kuota site", settings_src)
		self.assertNotIn("Jadwal reset kuota site", settings_src)
		self.assertNotIn("pukul {{ data.reset.at_label }}", settings_src)
		self.assertNotIn(".reset-time", settings_src)

		quota_section = settings_src.split('aria-label="Kuota site"')[1].split("</section>")[0]
		self.assertIn("Terpakai / limit", quota_section)
		self.assertIn("countdownText", quota_section)
		self.assertIn("isResetUnscheduled", quota_section)
		self.assertIn("isWaitingNextReset", quota_section)

	def test_distinct_settings_nav_icons_registered_in_app_icon(self) -> None:
		settings_src = SETTINGS_WINDOW_VUE.read_text(encoding="utf-8")
		self.assertIn("id: 'personalization', label: 'Personalisasi', icon: 'sliders'", settings_src)
		self.assertIn("id: 'proactive',\n  label: 'Insight Proaktif',\n  icon: 'sparkle'", settings_src)
		self.assertIn("id: 'pet',\n  label: 'Pet Fino',\n  icon: 'paw'", settings_src)

		app_icon_src = (FRONTEND_SRC / "components" / "base" / "AppIcon.vue").read_text(encoding="utf-8")
		self.assertIn("sliders:", app_icon_src)
		self.assertIn("paw:", app_icon_src)
		self.assertIn("sparkle:", app_icon_src)


class TestUnifikasiRonde4Guards(unittest.TestCase):
	def test_finto_select_trigger_uses_field_radius(self) -> None:
		select_src = (FRONTEND_SRC / "components" / "base" / "FintoSelect.vue").read_text(encoding="utf-8")
		trigger_block = _extract_brace_block(select_src, r"\.finto-select-trigger\s*\{")
		self.assertIsNotNone(trigger_block, "FintoSelect.vue missing .finto-select-trigger rule")
		assert trigger_block is not None
		self.assertIn("var(--radius-6)", trigger_block)
		self.assertNotIn("var(--radius-pill)", trigger_block)

	def test_accent_ink_token_defined_for_all_themes(self) -> None:
		tokens_src = TOKENS_CSS.read_text(encoding="utf-8")
		matches = re.findall(r"--accent-ink\s*:", tokens_src)
		self.assertGreaterEqual(
			len(matches),
			6,
			f"Expected --accent-ink in all 6 theme blocks in tokens.css, found {len(matches)}",
		)

	def test_finto_date_range_calendar_styled_with_finto_tokens_and_unclipped_width(self) -> None:
		base_src = BASE_CSS.read_text(encoding="utf-8")
		self.assertNotIn("var(--good)", base_src)
		self.assertNotIn("var(--line-2)", base_src)
		for selector in (
			".dp--theme-light",
			".dp--theme-dark",
			".dp--menu",
			".dp--input",
			".dp--cell-inner",
			".dp--active",
			".dp--today",
			".dp--inner-nav",
			".dp--calendar-header-item",
		):
			self.assertIn(selector, base_src, f"base.css missing Finto calendar override for {selector}")

		dr_src = (FRONTEND_SRC / "components" / "base" / "FintoDateRange.vue").read_text(encoding="utf-8")
		self.assertIn("dd/MM/yyyy", dr_src)
		self.assertIn("clearable: false", dr_src)

		sel_src = (FRONTEND_SRC / "components" / "base" / "FintoSelect.vue").read_text(encoding="utf-8")
		self.assertIn("height: 32px;", sel_src)

		mod_src = MODULE_WINDOW_VUE.read_text(encoding="utf-8")
		self.assertIn("is-date-range", mod_src)
		self.assertIn("min-width: 225px", mod_src)
		self.assertIn("height: 32px;", mod_src)


class TestUnifikasiRonde5_6Guards(unittest.TestCase):
	def test_datepicker_uses_action_row_pilih_batal_instead_of_auto_apply(self) -> None:
		dr_src = (FRONTEND_SRC / "components" / "base" / "FintoDateRange.vue").read_text(encoding="utf-8")
		self.assertNotIn("auto-apply", dr_src)
		self.assertIn(':range="{ partialRange: true }"', dr_src)
		self.assertIn("#action-row=", dr_src)
		self.assertIn("Pilih", dr_src)
		self.assertIn("Batal", dr_src)
		self.assertIn("updateInternalModelValue", dr_src)
		self.assertIn("selectDate()", dr_src)

		base_src = BASE_CSS.read_text(encoding="utf-8")
		for selector in (".dp--action-row", ".dp--action-select", ".dp--action-cancel"):
			self.assertIn(selector, base_src, f"base.css missing Finto action-row style for {selector}")

	def test_datepicker_has_compact_preset_dates_inside_calendar(self) -> None:
		dr_src = (FRONTEND_SRC / "components" / "base" / "FintoDateRange.vue").read_text(encoding="utf-8")
		self.assertNotIn(":preset-dates", dr_src)
		self.assertIn("'1 hari'", dr_src)
		self.assertIn("'7 hari'", dr_src)
		self.assertIn("Intl.DateTimeFormat('id-ID', { month: 'short' })", dr_src)

		base_src = BASE_CSS.read_text(encoding="utf-8")
		for selector in (".finto-dp-action-row", ".finto-dp-presets", ".finto-dp-preset"):
			self.assertIn(selector, base_src, f"base.css missing Finto preset style for {selector}")

	def test_datepicker_preserves_manual_ddmmyyyy_and_single_day_normalization(self) -> None:
		dr_src = (FRONTEND_SRC / "components" / "base" / "FintoDateRange.vue").read_text(encoding="utf-8")
		self.assertIn("dd/MM/yyyy", dr_src)
		self.assertIn("enterSubmit: true", dr_src)
		self.assertIn("tabSubmit: true", dr_src)
		self.assertIn("val[1] ?? start", dr_src)

	def test_finto_select_supports_multi_checkbox_mode_with_honest_summary(self) -> None:
		sel_src = (FRONTEND_SRC / "components" / "base" / "FintoSelect.vue").read_text(encoding="utf-8")
		self.assertIn("multi?: boolean", sel_src)
		self.assertIn("emptyLabel?: string", sel_src)
		self.assertIn("finto-select-box", sel_src)
		self.assertIn("popEl", sel_src)
		self.assertIn("aria-multiselectable", sel_src)
		self.assertIn("+${matched.length - 1}", sel_src)
		self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(", sel_src), "FintoSelect.vue contains hardcoded color")

	def test_module_window_uses_multi_finto_select_for_status_without_empty_option(self) -> None:
		mod_src = MODULE_WINDOW_VUE.read_text(encoding="utf-8")
		self.assertIn(":multi=\"f.key === 'status'\"", mod_src)
		self.assertIn('empty-label="Semua status"', mod_src)
		self.assertIn("if (def.key === 'status') return def.options ?? [];", mod_src)

	def test_settings_window_finto_select_remains_single_select(self) -> None:
		settings_src = SETTINGS_WINDOW_VUE.read_text(encoding="utf-8")
		self.assertIn("<FintoSelect", settings_src)
		self.assertNotIn("multi", "\n".join(re.findall(r"<FintoSelect[\s\S]*?/>", settings_src)))


class TestHardcodeAuditFrontendGuards(unittest.TestCase):
	def test_missing_values_render_empty_or_dash_instead_of_zero(self) -> None:
		api_src = (FRONTEND_SRC / "api" / "modules.ts").read_text(encoding="utf-8")
		self.assertNotIn("value: asNumber(raw.value, 0)", api_src)
		self.assertIn("value: parseOptionalFiniteNumber(raw.value)", api_src)

		dw_src = (FRONTEND_SRC / "components" / "domain" / "DomainWindow.vue").read_text(encoding="utf-8")
		self.assertIn("card.value === null", dw_src)

		dcs_src = (FRONTEND_SRC / "components" / "domain" / "DomainCommandSection.vue").read_text(encoding="utf-8")
		self.assertNotIn("fullData.value?.actions_total ?? 0", dcs_src)
		self.assertIn("activeTotal === null ? '—'", dcs_src)

		chart_src = (FRONTEND_SRC / "components" / "domain" / "SalesMonthlyChart.vue").read_text(encoding="utf-8")
		self.assertNotIn("ctx.parsed.y ?? 0", chart_src)
		self.assertIn("ctx.parsed.y == null ? '—'", chart_src)


class TestUnifikasiRonde7Guards(unittest.TestCase):
	def test_module_table_default_pagination_is_20_and_never_25(self) -> None:
		api_src = (FRONTEND_SRC / "api" / "modules.ts").read_text(encoding="utf-8")
		self.assertIn("return { page: 1, page_size: 20, total: 0, total_pages: 0 };", api_src)
		self.assertIn("page_size: Math.max(1, Math.trunc(asNumber(raw.page_size, 20))),", api_src)
		self.assertNotIn("page_size: 25", api_src)
		self.assertNotIn("raw.page_size, 25", api_src)

		mod_src = MODULE_WINDOW_VUE.read_text(encoding="utf-8")
		self.assertIn("page_size: 20", mod_src)
		self.assertNotIn("page_size: 25", mod_src)

		mock_src = (FRONTEND_SRC / "api" / "mock" / "modules.ts").read_text(encoding="utf-8")
		self.assertEqual(mock_src.count("params.pageSize ?? 20"), 2)
		self.assertNotIn("params.pageSize ?? 25", mock_src)


if __name__ == "__main__":
	unittest.main()
