"""Server-owned, read-only catalog for Ekasa Desk Sales and Finance modules."""

from copy import deepcopy
from datetime import date

from aios_v1.lib.sales_command_center import SUPPORTED_CARD_PERIODS, resolve_period_bounds
from aios_v1.permissions import ERP_CLIENT_DOCTYPES

_MODULES = (
    {
        "key": "sales_invoice",
        "label": "Sales Invoice",
        "group": "Sales",
        "icon": "file",
        "doctype": "Sales Invoice",
        "columns": (
            {"key": "name", "label": "Nomor", "field": "name", "format": "text"},
            {"key": "date", "label": "Tanggal", "field": "posting_date", "format": "date"},
            {"key": "party", "label": "Customer", "field": "customer_name", "format": "text"},
            {"key": "status", "label": "Status", "field": "status", "format": "text"},
            {
                "key": "amount",
                "label": "Total",
                "field": "base_grand_total",
                "format": "currency",
            },
        ),
        "filters": (
            {"key": "date_range", "label": "Tanggal", "type": "date_range"},
            {"key": "status", "label": "Status", "type": "select"},
            {"key": "q", "label": "Cari ID / Customer", "type": "text"},
        ),
        "filter_fields": {
            "date_from": {"field": "posting_date", "operator": ">="},
            "date_to": {"field": "posting_date", "operator": "<="},
            "status": {"field": "status", "operator": "="},
            "party": {"field": "customer", "operator": "like"},
            "name": {"field": "name", "operator": "like"},
        },
        "search_fields": ("name", "customer", "customer_name"),
        "order_field": "posting_date",
        "base_filters": {"docstatus": 1},
        "cards": (
            {
                "key": "count",
                "label": "Invoice terbit",
                "aggregate": "count",
                "field": "name",
                "format": "number",
                "scope": "company",
                "filters": {"docstatus": 1},
            },
            {
                "key": "total",
                "label": "Total invoice",
                "aggregate": "sum",
                "field": "base_grand_total",
                "format": "currency",
                "scope": "company",
                "filters": {"docstatus": 1},
            },
        ),
    },
    {
        "key": "sales_order",
        "label": "Sales Order",
        "group": "Sales",
        "icon": "file",
        "doctype": "Sales Order",
        "columns": (
            {"key": "name", "label": "Nomor", "field": "name", "format": "text"},
            {"key": "date", "label": "Tanggal", "field": "transaction_date", "format": "date"},
            {"key": "party", "label": "Customer", "field": "customer_name", "format": "text"},
            {"key": "status", "label": "Status", "field": "status", "format": "text"},
            {
                "key": "amount",
                "label": "Total",
                "field": "base_grand_total",
                "format": "currency",
            },
        ),
        "filters": (
            {"key": "date_range", "label": "Tanggal", "type": "date_range"},
            {"key": "status", "label": "Status", "type": "select"},
            {"key": "q", "label": "Cari ID / Customer", "type": "text"},
        ),
        "filter_fields": {
            "date_from": {"field": "transaction_date", "operator": ">="},
            "date_to": {"field": "transaction_date", "operator": "<="},
            "status": {"field": "status", "operator": "="},
            "party": {"field": "customer", "operator": "like"},
            "name": {"field": "name", "operator": "like"},
        },
        "search_fields": ("name", "customer", "customer_name"),
        "order_field": "transaction_date",
        "base_filters": {"docstatus": 1},
        "cards": (
            {
                "key": "count",
                "label": "Order terbit",
                "aggregate": "count",
                "field": "name",
                "format": "number",
                "scope": "company",
                "filters": {"docstatus": 1},
            },
            {
                "key": "total",
                "label": "Total order",
                "aggregate": "sum",
                "field": "base_grand_total",
                "format": "currency",
                "scope": "company",
                "filters": {"docstatus": 1},
            },
        ),
    },
    {
        "key": "quotation",
        "label": "Quotation",
        "group": "Sales",
        "icon": "file",
        "doctype": "Quotation",
        "columns": (
            {"key": "name", "label": "Nomor", "field": "name", "format": "text"},
            {"key": "date", "label": "Tanggal", "field": "transaction_date", "format": "date"},
            {"key": "party", "label": "Customer", "field": "customer_name", "format": "text"},
            {"key": "status", "label": "Status", "field": "status", "format": "text"},
            {
                "key": "amount",
                "label": "Total",
                "field": "base_grand_total",
                "format": "currency",
            },
        ),
        "filters": (
            {"key": "date_range", "label": "Tanggal", "type": "date_range"},
            {"key": "status", "label": "Status", "type": "select"},
            {"key": "q", "label": "Cari ID / Customer", "type": "text"},
        ),
        "filter_fields": {
            "date_from": {"field": "transaction_date", "operator": ">="},
            "date_to": {"field": "transaction_date", "operator": "<="},
            "status": {"field": "status", "operator": "="},
            "party": {"field": "customer_name", "operator": "like"},
            "name": {"field": "name", "operator": "like"},
        },
        "search_fields": ("name", "party_name", "customer_name"),
        "order_field": "transaction_date",
        "base_filters": {"docstatus": 1},
        "cards": (
            {
                "key": "count",
                "label": "Quotation terbit",
                "aggregate": "count",
                "field": "name",
                "format": "number",
                "scope": "company",
                "filters": {"docstatus": 1},
            },
            {
                "key": "total",
                "label": "Total quotation",
                "aggregate": "sum",
                "field": "base_grand_total",
                "format": "currency",
                "scope": "company",
                "filters": {"docstatus": 1},
            },
        ),
    },
    {
        "key": "delivery_note",
        "label": "Delivery Note",
        "group": "Sales",
        "icon": "file",
        "doctype": "Delivery Note",
        "columns": (
            {"key": "name", "label": "Nomor", "field": "name", "format": "text"},
            {"key": "date", "label": "Tanggal", "field": "posting_date", "format": "date"},
            {"key": "party", "label": "Customer", "field": "customer_name", "format": "text"},
            {"key": "status", "label": "Status", "field": "status", "format": "text"},
            {
                "key": "amount",
                "label": "Total",
                "field": "base_grand_total",
                "format": "currency",
            },
        ),
        "filters": (
            {"key": "date_range", "label": "Tanggal", "type": "date_range"},
            {"key": "status", "label": "Status", "type": "select"},
            {"key": "q", "label": "Cari ID / Customer", "type": "text"},
        ),
        "filter_fields": {
            "date_from": {"field": "posting_date", "operator": ">="},
            "date_to": {"field": "posting_date", "operator": "<="},
            "status": {"field": "status", "operator": "="},
            "party": {"field": "customer", "operator": "like"},
            "name": {"field": "name", "operator": "like"},
        },
        "search_fields": ("name", "customer", "customer_name"),
        "order_field": "posting_date",
        "base_filters": {"docstatus": 1},
        "cards": (
            {
                "key": "count",
                "label": "Surat jalan terbit",
                "aggregate": "count",
                "field": "name",
                "format": "number",
                "scope": "company",
                "filters": {"docstatus": 1},
            },
            {
                "key": "total",
                "label": "Total surat jalan",
                "aggregate": "sum",
                "field": "base_grand_total",
                "format": "currency",
                "scope": "company",
                "filters": {"docstatus": 1},
            },
        ),
    },
    {
        "key": "purchase_invoice",
        "label": "Purchase Invoice",
        "group": "Finance",
        "icon": "file",
        "doctype": "Purchase Invoice",
        "columns": (
            {"key": "name", "label": "Nomor", "field": "name", "format": "text"},
            {"key": "date", "label": "Tanggal", "field": "posting_date", "format": "date"},
            {"key": "party", "label": "Supplier", "field": "supplier_name", "format": "text"},
            {"key": "status", "label": "Status", "field": "status", "format": "text"},
            {
                "key": "amount",
                "label": "Total",
                "field": "base_grand_total",
                "format": "currency",
            },
        ),
        "filters": (
            {"key": "date_range", "label": "Tanggal", "type": "date_range"},
            {"key": "status", "label": "Status", "type": "select"},
            {"key": "q", "label": "Cari ID / Supplier", "type": "text"},
        ),
        "filter_fields": {
            "date_from": {"field": "posting_date", "operator": ">="},
            "date_to": {"field": "posting_date", "operator": "<="},
            "status": {"field": "status", "operator": "="},
            "party": {"field": "supplier", "operator": "like"},
        },
        "search_fields": ("name", "supplier", "supplier_name"),
        "order_field": "posting_date",
        "base_filters": {"docstatus": 1},
        "cards": (
            {
                "key": "count",
                "label": "Invoice pembelian terbit",
                "aggregate": "count",
                "field": "name",
                "format": "number",
                "scope": "company",
                "filters": {"docstatus": 1},
            },
            {
                "key": "total",
                "label": "Total pembelian",
                "aggregate": "sum",
                "field": "base_grand_total",
                "format": "currency",
                "scope": "company",
                "filters": {"docstatus": 1},
            },
        ),
    },
    {
        "key": "payment_entry",
        "label": "Payment Entry",
        "group": "Finance",
        "icon": "file",
        "doctype": "Payment Entry",
        "columns": (
            {"key": "name", "label": "Nomor", "field": "name", "format": "text"},
            {"key": "date", "label": "Tanggal", "field": "posting_date", "format": "date"},
            {"key": "party", "label": "Pihak", "field": "party_name", "format": "text"},
            {"key": "payment_type", "label": "Jenis", "field": "payment_type", "format": "text"},
            {"key": "status", "label": "Status", "field": "status", "format": "text"},
            {
                "key": "paid_amount",
                "label": "Dibayar",
                "field": "base_paid_amount",
                "format": "currency",
            },
            {
                "key": "received_amount",
                "label": "Diterima",
                "field": "base_received_amount",
                "format": "currency",
            },
        ),
        "filters": (
            {"key": "date_range", "label": "Tanggal", "type": "date_range"},
            {"key": "status", "label": "Status", "type": "select"},
            {"key": "q", "label": "Cari ID / Pihak", "type": "text"},
        ),
        "filter_fields": {
            "date_from": {"field": "posting_date", "operator": ">="},
            "date_to": {"field": "posting_date", "operator": "<="},
            "status": {"field": "status", "operator": "="},
            "party": {"field": "party", "operator": "like"},
        },
        "search_fields": ("name", "party", "party_name"),
        "order_field": "posting_date",
        "base_filters": {"docstatus": 1, "payment_type": ["in", ["Receive", "Pay"]]},
        "cards": (
            {
                "key": "count",
                "label": "Pembayaran dan penerimaan",
                "aggregate": "count",
                "field": "name",
                "format": "number",
                "scope": "company",
                "filters": {"docstatus": 1, "payment_type": ["in", ["Receive", "Pay"]]},
            },
            {
                "key": "received",
                "label": "Dana diterima",
                "aggregate": "sum",
                "field": "base_received_amount",
                "format": "currency",
                "scope": "company",
                "filters": {"docstatus": 1, "payment_type": "Receive"},
            },
            {
                "key": "paid",
                "label": "Dana dibayar",
                "aggregate": "sum",
                "field": "base_paid_amount",
                "format": "currency",
                "scope": "company",
                "filters": {"docstatus": 1, "payment_type": "Pay"},
            },
        ),
    },
    {
        "key": "customer",
        "label": "Customer",
        "group": "Sales",
        "icon": "users",
        "doctype": "Customer",
        "columns": (
            {"key": "name", "label": "ID", "field": "name", "format": "text"},
            {"key": "party", "label": "Nama customer", "field": "customer_name", "format": "text"},
            {"key": "status", "label": "Nonaktif", "field": "disabled", "format": "boolean"},
        ),
        "filters": ({"key": "q", "label": "Cari ID / Nama", "type": "text"},),
        "filter_fields": {"name": {"field": "name", "operator": "like"}},
        "search_fields": ("name", "customer_name"),
        "order_field": "customer_name",
        "base_filters": {"disabled": 0},
        "cards": (
            {
                "key": "count",
                "label": "Customer aktif di site",
                "aggregate": "count",
                "field": "name",
                "format": "number",
                "scope": "site",
                "filters": {"disabled": 0},
            },
        ),
    },
    {
        "key": "supplier",
        "label": "Supplier",
        "group": "Finance",
        "icon": "users",
        "doctype": "Supplier",
        "columns": (
            {"key": "name", "label": "ID", "field": "name", "format": "text"},
            {"key": "party", "label": "Nama supplier", "field": "supplier_name", "format": "text"},
            {"key": "status", "label": "Nonaktif", "field": "disabled", "format": "boolean"},
        ),
        "filters": (),
        "filter_fields": {},
        "search_fields": ("name", "supplier_name"),
        "order_field": "supplier_name",
        "base_filters": {"disabled": 0},
        "cards": (
            {
                "key": "count",
                "label": "Supplier aktif di site",
                "aggregate": "count",
                "field": "name",
                "format": "number",
                "scope": "site",
                "filters": {"disabled": 0},
            },
        ),
    },
    {
        "key": "item",
        "label": "Item",
        "group": "Sales",
        "icon": "folder",
        "doctype": "Item",
        "columns": (
            {"key": "name", "label": "ID", "field": "name", "format": "text"},
            {"key": "party", "label": "Nama item", "field": "item_name", "format": "text"},
            {"key": "group", "label": "Grup item", "field": "item_group", "format": "text"},
            {"key": "status", "label": "Nonaktif", "field": "disabled", "format": "boolean"},
        ),
        "filters": ({"key": "q", "label": "Cari ID / Nama", "type": "text"},),
        "filter_fields": {"name": {"field": "name", "operator": "like"}},
        "search_fields": ("name", "item_name", "item_group"),
        "order_field": "item_name",
        "base_filters": {"disabled": 0},
        "cards": (
            {
                "key": "count",
                "label": "Item aktif di site",
                "aggregate": "count",
                "field": "name",
                "format": "number",
                "scope": "site",
                "filters": {"disabled": 0},
            },
        ),
    },
    {
        "key": "item_price",
        "label": "Item Price",
        "group": "Sales",
        "icon": "folder",
        "doctype": "Item Price",
        "columns": (
            {"key": "name", "label": "ID", "field": "name", "format": "text"},
            {"key": "party", "label": "Nama item", "field": "item_name", "format": "text"},
            {"key": "price_list", "label": "Price list", "field": "price_list", "format": "text"},
            {"key": "amount", "label": "Harga", "field": "price_list_rate", "format": "currency"},
            {"key": "valid_from", "label": "Berlaku dari", "field": "valid_from", "format": "date"},
        ),
        "filters": ({"key": "q", "label": "Cari ID / Nama", "type": "text"},),
        "filter_fields": {"name": {"field": "name", "operator": "like"}},
        "search_fields": ("name", "item_code", "item_name", "price_list"),
        "order_field": "item_name",
        "base_filters": {"selling": 1},
        "cards": (
            {
                "key": "count",
                "label": "Harga item di site",
                "aggregate": "count",
                "field": "name",
                "format": "number",
                "scope": "site",
                "filters": {"selling": 1},
            },
        ),
    },
    {
        "key": "journal_entry",
        "label": "Journal Entry",
        "group": "Accounting",
        "icon": "file",
        "doctype": "Journal Entry",
        "columns": (
            {"key": "name", "label": "Nomor", "field": "name", "format": "text"},
            {"key": "date", "label": "Tanggal", "field": "posting_date", "format": "date"},
            {"key": "party", "label": "Pihak", "field": "pay_to_recd_from", "format": "text"},
            {"key": "voucher_type", "label": "Jenis", "field": "voucher_type", "format": "text"},
            {"key": "amount", "label": "Total debit", "field": "total_debit", "format": "currency"},
        ),
        "filters": (
            {"key": "date_range", "label": "Tanggal", "type": "date_range"},
            {"key": "voucher_type", "label": "Jenis", "type": "text"},
            {"key": "q", "label": "Cari ID / Pihak", "type": "text"},
        ),
        "filter_fields": {
            "date_from": {"field": "posting_date", "operator": ">="},
            "date_to": {"field": "posting_date", "operator": "<="},
            "voucher_type": {"field": "voucher_type", "operator": "="},
            "party": {"field": "pay_to_recd_from", "operator": "like"},
        },
        "search_fields": ("name", "title", "voucher_type", "cheque_no", "pay_to_recd_from"),
        "order_field": "posting_date",
        "base_filters": {"docstatus": 1},
        "cards": (
            {
                "key": "count",
                "label": "Jurnal terbit",
                "aggregate": "count",
                "field": "name",
                "format": "number",
                "scope": "company",
                "filters": {"docstatus": 1},
            },
            {
                "key": "total",
                "label": "Total debit jurnal",
                "aggregate": "sum",
                "field": "total_debit",
                "format": "currency",
                "scope": "company",
                "filters": {"docstatus": 1},
            },
        ),
    },
    {
        "key": "gl_entry",
        "label": "GL Entry",
        "group": "Accounting",
        "icon": "file",
        "doctype": "GL Entry",
        "columns": (
            {"key": "name", "label": "Nomor", "field": "name", "format": "text"},
            {"key": "posting_date", "label": "Tanggal", "field": "posting_date", "format": "date"},
            {"key": "account", "label": "Akun", "field": "account", "format": "text"},
            {"key": "party", "label": "Pihak", "field": "party", "format": "text"},
            {"key": "voucher_no", "label": "No. voucher", "field": "voucher_no", "format": "text"},
            {"key": "debit", "label": "Debit", "field": "debit", "format": "currency"},
            {"key": "credit", "label": "Kredit", "field": "credit", "format": "currency"},
        ),
        "filters": (
            {"key": "date_range", "label": "Tanggal", "type": "date_range"},
            {"key": "account", "label": "Akun", "type": "text"},
            {"key": "q", "label": "Cari ID / Pihak", "type": "text"},
        ),
        "filter_fields": {
            "date_from": {"field": "posting_date", "operator": ">="},
            "date_to": {"field": "posting_date", "operator": "<="},
            "account": {"field": "account", "operator": "like"},
            "party": {"field": "party", "operator": "like"},
        },
        "search_fields": ("name", "account", "party", "voucher_no", "remarks"),
        "order_field": "posting_date",
        # GL Entry dibuat oleh posting dan selalu ber-docstatus 1 — pakai is_cancelled 0 untuk mengecualikan entri batal, jangan pakai docstatus 1.
        "base_filters": {"is_cancelled": 0},
        "cards": (
            {
                "key": "count",
                "label": "Entri GL tercatat",
                "aggregate": "count",
                "field": "name",
                "format": "number",
                "scope": "company",
                "filters": {"is_cancelled": 0},
            },
            {
                "key": "debit",
                "label": "Total debit",
                "aggregate": "sum",
                "field": "debit",
                "format": "currency",
                "scope": "company",
                "filters": {"is_cancelled": 0},
            },
            {
                "key": "credit",
                "label": "Total kredit",
                "aggregate": "sum",
                "field": "credit",
                "format": "currency",
                "scope": "company",
                "filters": {"is_cancelled": 0},
            },
        ),
    },
    {
        "key": "account",
        "label": "Account",
        "group": "Accounting",
        "icon": "folder",
        "doctype": "Account",
        "columns": (
            {"key": "name", "label": "ID", "field": "name", "format": "text"},
            {"key": "account_name", "label": "Nama akun", "field": "account_name", "format": "text"},
            {"key": "root_type", "label": "Tipe", "field": "root_type", "format": "text"},
            {"key": "account_type", "label": "Jenis akun", "field": "account_type", "format": "text"},
            {"key": "disabled", "label": "Nonaktif", "field": "disabled", "format": "boolean"},
        ),
        "filters": (),
        "filter_fields": {},
        "search_fields": ("name", "account_name", "account_number"),
        "order_field": "account_name",
        "base_filters": {"disabled": 0},
        "cards": (
            {
                "key": "count",
                "label": "Akun aktif",
                "aggregate": "count",
                "field": "name",
                "format": "number",
                "scope": "site",
                "filters": {"disabled": 0},
            },
        ),
    },
    {
        "key": "company",
        "label": "Company",
        "group": "Accounting",
        "icon": "building",
        "doctype": "Company",
        "columns": (
            {"key": "name", "label": "ID", "field": "name", "format": "text"},
            {"key": "company_name", "label": "Nama company", "field": "company_name", "format": "text"},
            {"key": "abbr", "label": "Singkatan", "field": "abbr", "format": "text"},
            {"key": "default_currency", "label": "Mata uang", "field": "default_currency", "format": "text"},
            {"key": "country", "label": "Negara", "field": "country", "format": "text"},
        ),
        "filters": (),
        "filter_fields": {},
        "search_fields": ("name", "company_name", "abbr"),
        "order_field": "company_name",
        "base_filters": {},
        "cards": (
            {
                "key": "count",
                "label": "Company di site",
                "aggregate": "count",
                "field": "name",
                "format": "number",
                "scope": "site",
                "filters": {},
            },
        ),
    },
    {
        "key": "purchase_order",
        "label": "Purchase Order",
        "group": "Purchasing",
        "icon": "file",
        "doctype": "Purchase Order",
        "columns": (
            {"key": "name", "label": "Nomor", "field": "name", "format": "text"},
            {"key": "date", "label": "Tanggal", "field": "transaction_date", "format": "date"},
            {"key": "party", "label": "Supplier", "field": "supplier_name", "format": "text"},
            {"key": "status", "label": "Status", "field": "status", "format": "text"},
            {
                "key": "amount",
                "label": "Total",
                "field": "base_grand_total",
                "format": "currency",
            },
        ),
        "filters": (
            {"key": "date_range", "label": "Tanggal", "type": "date_range"},
            {"key": "status", "label": "Status", "type": "select"},
            {"key": "q", "label": "Cari ID / Supplier", "type": "text"},
        ),
        "filter_fields": {
            "date_from": {"field": "transaction_date", "operator": ">="},
            "date_to": {"field": "transaction_date", "operator": "<="},
            "status": {"field": "status", "operator": "="},
            "party": {"field": "supplier", "operator": "like"},
        },
        "search_fields": ("name", "supplier", "supplier_name"),
        "order_field": "transaction_date",
        "base_filters": {"docstatus": 1},
        "cards": (
            {
                "key": "count",
                "label": "Order pembelian terbit",
                "aggregate": "count",
                "field": "name",
                "format": "number",
                "scope": "company",
                "filters": {"docstatus": 1},
            },
            {
                "key": "total",
                "label": "Total order pembelian",
                "aggregate": "sum",
                "field": "base_grand_total",
                "format": "currency",
                "scope": "company",
                "filters": {"docstatus": 1},
            },
        ),
    },
    {
        "key": "purchase_receipt",
        "label": "Purchase Receipt",
        "group": "Purchasing",
        "icon": "file",
        "doctype": "Purchase Receipt",
        "columns": (
            {"key": "name", "label": "Nomor", "field": "name", "format": "text"},
            {"key": "date", "label": "Tanggal", "field": "posting_date", "format": "date"},
            {"key": "party", "label": "Supplier", "field": "supplier_name", "format": "text"},
            {"key": "status", "label": "Status", "field": "status", "format": "text"},
            {
                "key": "amount",
                "label": "Total",
                "field": "base_grand_total",
                "format": "currency",
            },
        ),
        "filters": (
            {"key": "date_range", "label": "Tanggal", "type": "date_range"},
            {"key": "status", "label": "Status", "type": "select"},
            {"key": "q", "label": "Cari ID / Supplier", "type": "text"},
        ),
        "filter_fields": {
            "date_from": {"field": "posting_date", "operator": ">="},
            "date_to": {"field": "posting_date", "operator": "<="},
            "status": {"field": "status", "operator": "="},
            "party": {"field": "supplier", "operator": "like"},
        },
        "search_fields": ("name", "supplier", "supplier_name"),
        "order_field": "posting_date",
        "base_filters": {"docstatus": 1},
        "cards": (
            {
                "key": "count",
                "label": "Tanda terima terbit",
                "aggregate": "count",
                "field": "name",
                "format": "number",
                "scope": "company",
                "filters": {"docstatus": 1},
            },
            {
                "key": "total",
                "label": "Total tanda terima",
                "aggregate": "sum",
                "field": "base_grand_total",
                "format": "currency",
                "scope": "company",
                "filters": {"docstatus": 1},
            },
        ),
    },
    {
        "key": "supplier_quotation",
        "label": "Supplier Quotation",
        "group": "Purchasing",
        "icon": "file",
        "doctype": "Supplier Quotation",
        "columns": (
            {"key": "name", "label": "Nomor", "field": "name", "format": "text"},
            {"key": "date", "label": "Tanggal", "field": "transaction_date", "format": "date"},
            {"key": "party", "label": "Supplier", "field": "supplier_name", "format": "text"},
            {"key": "status", "label": "Status", "field": "status", "format": "text"},
            {
                "key": "amount",
                "label": "Total",
                "field": "base_grand_total",
                "format": "currency",
            },
        ),
        "filters": (
            {"key": "date_range", "label": "Tanggal", "type": "date_range"},
            {"key": "status", "label": "Status", "type": "select"},
            {"key": "q", "label": "Cari ID / Supplier", "type": "text"},
        ),
        "filter_fields": {
            "date_from": {"field": "transaction_date", "operator": ">="},
            "date_to": {"field": "transaction_date", "operator": "<="},
            "status": {"field": "status", "operator": "="},
            "party": {"field": "supplier", "operator": "like"},
        },
        "search_fields": ("name", "supplier", "supplier_name"),
        "order_field": "transaction_date",
        "base_filters": {"docstatus": 1},
        "cards": (
            {
                "key": "count",
                "label": "Penawaran supplier terbit",
                "aggregate": "count",
                "field": "name",
                "format": "number",
                "scope": "company",
                "filters": {"docstatus": 1},
            },
            {
                "key": "total",
                "label": "Total penawaran supplier",
                "aggregate": "sum",
                "field": "base_grand_total",
                "format": "currency",
                "scope": "company",
                "filters": {"docstatus": 1},
            },
        ),
    },
)

_MODULES_BY_KEY = {module["key"]: module for module in _MODULES}

if any(module["doctype"] not in ERP_CLIENT_DOCTYPES for module in _MODULES):
    raise RuntimeError("Desktop module catalog contains a DocType outside ERP_CLIENT_DOCTYPES")

MODULE_PRESET_FILTERS = {
    "sales_invoice": {
        "current_month": {
            "label": "Bulan ini",
            "date_field": "posting_date",
            "period": "current_month",
            "filters": {},
        },
        "unpaid": {
            "label": "Belum dibayar",
            "filters": {
                "outstanding_amount": [">", 0],
                "status": ["not in", ["Paid", "Return", "Credit Note Issued", "Submitted", "Internal Transfer"]],
            },
        },
    },
    "quotation": {
        "converted_90d": {
            "label": "Terkonversi (90 hari)",
            "date_field": "transaction_date",
            "period": "rolling_90d",
            "filters": {"status": ["in", ["Ordered", "Partially Ordered"]]},
        },
        "open_pending": {
            "label": "Menunggu tindak lanjut",
            "filters": {"status": ["in", ["Open", "Replied"]]},
        },
    },
    "sales_order": {
        "open_orders": {
            "label": "Order aktif",
            "filters": {"status": ["not in", ["Closed", "Completed"]]},
        },
        "pending_delivery": {
            "label": "Pending kirim",
            "filters": {
                "per_delivered": ["<", 100],
                "status": ["in", ["To Deliver and Bill", "To Deliver"]],
            },
        },
    },
    "delivery_note": {
        "pending_billing": {
            "label": "Pending tagih",
            "filters": {
                "is_return": 0,
                "per_billed": ["<", 100],
                "status": ["not in", ["Closed", "Completed", "Return", "Return Issued"]],
            },
        },
    },
}

DETAIL_SPECS = {
    "sales_invoice": {
        "fields": (
            {"key": "name", "label": "Nomor", "field": "name", "format": "text"},
            {"key": "posting_date", "label": "Tanggal", "field": "posting_date", "format": "date"},
            {"key": "due_date", "label": "Jatuh tempo", "field": "due_date", "format": "date"},
            {"key": "customer", "label": "ID Customer", "field": "customer", "format": "text"},
            {"key": "customer_name", "label": "Customer", "field": "customer_name", "format": "text"},
            {"key": "status", "label": "Status", "field": "status", "format": "text"},
            {"key": "is_return", "label": "Retur / Credit Note", "field": "is_return", "format": "boolean"},
            {"key": "po_no", "label": "No. PO Customer", "field": "po_no", "format": "text"},
            {"key": "base_net_total", "label": "Subtotal", "field": "base_net_total", "format": "currency"},
            {
                "key": "base_total_taxes_and_charges",
                "label": "Pajak",
                "field": "base_total_taxes_and_charges",
                "format": "currency",
            },
            {"key": "base_grand_total", "label": "Total", "field": "base_grand_total", "format": "currency"},
            {
                "key": "outstanding_amount",
                "label": "Sisa tagihan",
                "field": "outstanding_amount",
                "format": "currency",
            },
        ),
        "items_field": "items",
        "items_doctype": "Sales Invoice Item",
        "items_columns": (
            {"key": "item_code", "label": "Kode Item", "field": "item_code", "format": "text"},
            {"key": "item_name", "label": "Nama Item", "field": "item_name", "format": "text"},
            {"key": "qty", "label": "Qty", "field": "qty", "format": "number"},
            {"key": "uom", "label": "Satuan", "field": "uom", "format": "text"},
            {"key": "base_rate", "label": "Harga", "field": "base_rate", "format": "currency"},
            {"key": "base_amount", "label": "Jumlah", "field": "base_amount", "format": "currency"},
            {"key": "warehouse", "label": "Gudang", "field": "warehouse", "format": "text"},
        ),
    },
    "sales_order": {
        "fields": (
            {"key": "name", "label": "Nomor", "field": "name", "format": "text"},
            {"key": "transaction_date", "label": "Tanggal", "field": "transaction_date", "format": "date"},
            {"key": "delivery_date", "label": "Tanggal kirim", "field": "delivery_date", "format": "date"},
            {"key": "customer", "label": "ID Customer", "field": "customer", "format": "text"},
            {"key": "customer_name", "label": "Customer", "field": "customer_name", "format": "text"},
            {"key": "status", "label": "Status", "field": "status", "format": "text"},
            {"key": "per_delivered", "label": "Terkirim", "field": "per_delivered", "format": "percent"},
            {"key": "per_billed", "label": "Tertagih", "field": "per_billed", "format": "percent"},
            {"key": "po_no", "label": "No. PO Customer", "field": "po_no", "format": "text"},
            {"key": "base_net_total", "label": "Subtotal", "field": "base_net_total", "format": "currency"},
            {
                "key": "base_total_taxes_and_charges",
                "label": "Pajak",
                "field": "base_total_taxes_and_charges",
                "format": "currency",
            },
            {"key": "base_grand_total", "label": "Total", "field": "base_grand_total", "format": "currency"},
        ),
        "items_field": "items",
        "items_doctype": "Sales Order Item",
        "items_columns": (
            {"key": "item_code", "label": "Kode Item", "field": "item_code", "format": "text"},
            {"key": "item_name", "label": "Nama Item", "field": "item_name", "format": "text"},
            {"key": "qty", "label": "Qty", "field": "qty", "format": "number"},
            {"key": "uom", "label": "Satuan", "field": "uom", "format": "text"},
            {"key": "base_rate", "label": "Harga", "field": "base_rate", "format": "currency"},
            {"key": "base_amount", "label": "Jumlah", "field": "base_amount", "format": "currency"},
            {"key": "delivered_qty", "label": "Terkirim", "field": "delivered_qty", "format": "number"},
            {"key": "warehouse", "label": "Gudang", "field": "warehouse", "format": "text"},
        ),
    },
    "quotation": {
        "fields": (
            {"key": "name", "label": "Nomor", "field": "name", "format": "text"},
            {"key": "transaction_date", "label": "Tanggal", "field": "transaction_date", "format": "date"},
            {"key": "valid_till", "label": "Berlaku sampai", "field": "valid_till", "format": "date"},
            {"key": "quotation_to", "label": "Ditujukan ke", "field": "quotation_to", "format": "text"},
            {"key": "party_name", "label": "ID Pihak", "field": "party_name", "format": "text"},
            {"key": "customer_name", "label": "Customer", "field": "customer_name", "format": "text"},
            {"key": "status", "label": "Status", "field": "status", "format": "text"},
            {"key": "base_net_total", "label": "Subtotal", "field": "base_net_total", "format": "currency"},
            {
                "key": "base_total_taxes_and_charges",
                "label": "Pajak",
                "field": "base_total_taxes_and_charges",
                "format": "currency",
            },
            {"key": "base_grand_total", "label": "Total", "field": "base_grand_total", "format": "currency"},
        ),
        "items_field": "items",
        "items_doctype": "Quotation Item",
        "items_columns": (
            {"key": "item_code", "label": "Kode Item", "field": "item_code", "format": "text"},
            {"key": "item_name", "label": "Nama Item", "field": "item_name", "format": "text"},
            {"key": "qty", "label": "Qty", "field": "qty", "format": "number"},
            {"key": "uom", "label": "Satuan", "field": "uom", "format": "text"},
            {"key": "base_rate", "label": "Harga", "field": "base_rate", "format": "currency"},
            {"key": "base_amount", "label": "Jumlah", "field": "base_amount", "format": "currency"},
            {"key": "warehouse", "label": "Gudang", "field": "warehouse", "format": "text"},
        ),
    },
    "delivery_note": {
        "fields": (
            {"key": "name", "label": "Nomor", "field": "name", "format": "text"},
            {"key": "posting_date", "label": "Tanggal", "field": "posting_date", "format": "date"},
            {"key": "customer", "label": "ID Customer", "field": "customer", "format": "text"},
            {"key": "customer_name", "label": "Customer", "field": "customer_name", "format": "text"},
            {"key": "status", "label": "Status", "field": "status", "format": "text"},
            {"key": "is_return", "label": "Retur", "field": "is_return", "format": "boolean"},
            {"key": "per_billed", "label": "Tertagih", "field": "per_billed", "format": "percent"},
            {"key": "po_no", "label": "No. PO Customer", "field": "po_no", "format": "text"},
            {"key": "base_net_total", "label": "Subtotal", "field": "base_net_total", "format": "currency"},
            {
                "key": "base_total_taxes_and_charges",
                "label": "Pajak",
                "field": "base_total_taxes_and_charges",
                "format": "currency",
            },
            {"key": "base_grand_total", "label": "Total", "field": "base_grand_total", "format": "currency"},
        ),
        "items_field": "items",
        "items_doctype": "Delivery Note Item",
        "items_columns": (
            {"key": "item_code", "label": "Kode Item", "field": "item_code", "format": "text"},
            {"key": "item_name", "label": "Nama Item", "field": "item_name", "format": "text"},
            {"key": "qty", "label": "Qty", "field": "qty", "format": "number"},
            {"key": "uom", "label": "Satuan", "field": "uom", "format": "text"},
            {"key": "base_rate", "label": "Harga", "field": "base_rate", "format": "currency"},
            {"key": "base_amount", "label": "Jumlah", "field": "base_amount", "format": "currency"},
            {"key": "warehouse", "label": "Gudang", "field": "warehouse", "format": "text"},
        ),
    },
    "customer": {
        "fields": (
            {"key": "name", "label": "ID", "field": "name", "format": "text"},
            {"key": "customer_name", "label": "Nama customer", "field": "customer_name", "format": "text"},
            {"key": "customer_group", "label": "Grup customer", "field": "customer_group", "format": "text"},
            {"key": "territory", "label": "Wilayah", "field": "territory", "format": "text"},
            {"key": "mobile_no", "label": "No. HP", "field": "mobile_no", "format": "text"},
            {"key": "email_id", "label": "Email", "field": "email_id", "format": "text"},
            {"key": "disabled", "label": "Nonaktif", "field": "disabled", "format": "boolean"},
        ),
        "items_field": None,
        "items_doctype": None,
        "items_columns": (),
    },
    "item": {
        "fields": (
            {"key": "name", "label": "ID", "field": "name", "format": "text"},
            {"key": "item_code", "label": "Kode item", "field": "item_code", "format": "text"},
            {"key": "item_name", "label": "Nama item", "field": "item_name", "format": "text"},
            {"key": "item_group", "label": "Grup item", "field": "item_group", "format": "text"},
            {"key": "stock_uom", "label": "Satuan stok", "field": "stock_uom", "format": "text"},
            {"key": "is_stock_item", "label": "Item stok", "field": "is_stock_item", "format": "boolean"},
            {"key": "is_sales_item", "label": "Dijual", "field": "is_sales_item", "format": "boolean"},
            {"key": "standard_rate", "label": "Harga standar", "field": "standard_rate", "format": "currency"},
            {"key": "disabled", "label": "Nonaktif", "field": "disabled", "format": "boolean"},
        ),
        "items_field": None,
        "items_doctype": None,
        "items_columns": (),
    },
    "item_price": {
        "fields": (
            {"key": "name", "label": "ID", "field": "name", "format": "text"},
            {"key": "item_code", "label": "Kode item", "field": "item_code", "format": "text"},
            {"key": "item_name", "label": "Nama item", "field": "item_name", "format": "text"},
            {"key": "price_list", "label": "Price list", "field": "price_list", "format": "text"},
            {"key": "uom", "label": "Satuan", "field": "uom", "format": "text"},
            {"key": "customer", "label": "Customer", "field": "customer", "format": "text"},
            {"key": "price_list_rate", "label": "Harga", "field": "price_list_rate", "format": "currency"},
            {"key": "valid_from", "label": "Berlaku dari", "field": "valid_from", "format": "date"},
            {"key": "valid_upto", "label": "Berlaku sampai", "field": "valid_upto", "format": "date"},
            {"key": "selling", "label": "Harga jual", "field": "selling", "format": "boolean"},
        ),
        "items_field": None,
        "items_doctype": None,
        "items_columns": (),
    },
}


def _validate_module_extensions() -> None:
    for mod_key, presets in MODULE_PRESET_FILTERS.items():
        if mod_key not in _MODULES_BY_KEY:
            raise RuntimeError(f"Preset module {mod_key!r} is not in desktop module catalog")
        for preset_key, spec in presets.items():
            if not isinstance(spec.get("label"), str) or not spec["label"].strip():
                raise RuntimeError(f"Preset {mod_key}.{preset_key} must define a label")
            period = spec.get("period")
            if period is not None and (period not in SUPPORTED_CARD_PERIODS or not spec.get("date_field")):
                raise RuntimeError(f"Preset {mod_key}.{preset_key} has invalid period config")

    for mod_key, spec in DETAIL_SPECS.items():
        if mod_key not in _MODULES_BY_KEY:
            raise RuntimeError(f"Detail spec module {mod_key!r} is not in desktop module catalog")
        if not spec.get("fields"):
            raise RuntimeError(f"Detail spec for {mod_key!r} must define header fields")
        if spec.get("items_field") and (not spec.get("items_doctype") or not spec.get("items_columns")):
            raise RuntimeError(f"Detail spec for {mod_key!r} has incomplete items configuration")


_validate_module_extensions()

# D8 (Batch B): pemetaan eksplisit modul -> cabang, 1:1 dengan domain yang
# memuatnya di `desktop_domains.DOMAIN_BRANCH_MAP`. Katalog modul statis tidak
# menyimpan cabang, jadi peta ini satu-satunya sumber gerbang aktivasi: modul
# hanya tampil di katalog/pencarian dan bisa dibuka bila cabangnya aktif untuk
# site ini. Konsistensi peta dengan domain divalidasi saat import di
# `_validate_domain_catalog` agar tidak ada dua sumber yang berbeda.
MODULE_BRANCH_MAP = {
    "sales_invoice": "sales",
    "sales_order": "sales",
    "quotation": "sales",
    "delivery_note": "sales",
    "customer": "sales",
    "item": "sales",
    "item_price": "sales",
    "purchase_invoice": "finance",
    "payment_entry": "finance",
    "supplier": "finance",
    "journal_entry": "accounting",
    "gl_entry": "accounting",
    "account": "accounting",
    "company": "accounting",
    "purchase_order": "purchasing",
    "purchase_receipt": "purchasing",
    "supplier_quotation": "purchasing",
}

if any(module["key"] not in MODULE_BRANCH_MAP for module in _MODULES):
    raise RuntimeError("Desktop module catalog contains a module without a branch mapping")

# Peta DocType -> cabang, diturunkan dari katalog (Batch C memakai ini untuk
# menjaga peta DocType draft tetap sepakat dengan katalog desktop).
_DOCTYPE_BRANCH_MAP = {module["doctype"]: MODULE_BRANCH_MAP[module["key"]] for module in _MODULES}


def get_branch_for_doctype(doctype: str) -> str | None:
    """Cabang pemilik sebuah DocType menurut katalog desktop; None bila di luar katalog."""
    return _DOCTYPE_BRANCH_MAP.get(doctype)


def get_module_branch(module_key: str) -> str | None:
    """Return the branch that owns one module, or None for unknown keys."""
    if not isinstance(module_key, str):
        return None
    return MODULE_BRANCH_MAP.get(module_key)


def _active_branch_keys() -> frozenset[str]:
    """Cabang aktif untuk site ini; lazy import agar bebas circular import.

    `desktop_domains` sudah mengimpor modul ini di level modul, jadi impor balik
    ke `branch_activation` (yang tanpa dependensi katalog) dilakukan di sini
    saat pemanggilan, mengikuti pola `desktop_domains._branch_active`.
    """
    from aios_v1.lib.branch_activation import get_active_branches

    return get_active_branches()


def get_module_keys() -> list[str]:
    """Return the catalog keys used to validate API and agent requests (D9: statis)."""
    return list(_MODULES_BY_KEY)


def get_module_definition(module_key: str) -> dict | None:
    """Return a copy of one server-owned module definition (cabang aktif saja).

    Modul yang cabangnya tidak aktif diperlakukan tidak ada (Gap 2), sehingga
    semua konsumen definisi ikut tergerbang tanpa cek terpisah. Key yang tidak
    dikenal dan key yang cabangnya mati sama-sama mengembalikan None; pembeda
    pesannya tersedia lewat `get_module_branch`.
    """
    module = _MODULES_BY_KEY.get(module_key)
    if not module or MODULE_BRANCH_MAP.get(module_key) not in _active_branch_keys():
        return None
    return deepcopy(module)


def get_module_presets(module_key: str) -> dict:
    """Return a copy of server-owned preset filter definitions for an active module."""
    if not get_module_definition(module_key):
        return {}
    return deepcopy(MODULE_PRESET_FILTERS.get(module_key, {}))


def resolve_preset_to_module_filters(
    module_key: str,
    preset_key: str,
    today: date | None = None,
) -> dict[str, str]:
    """Convert a server-owned preset definition into regular UI module filters (`date_from`, `date_to`, `status`)."""
    presets = get_module_presets(module_key)
    preset_spec = presets.get(preset_key)
    if not preset_spec:
        raise ValueError(f"Preset {preset_key!r} tidak tersedia untuk modul {module_key!r}.")

    resolved: dict[str, str] = {}
    if preset_spec.get("period") and preset_spec.get("date_field"):
        start_dt, end_dt = resolve_period_bounds(preset_spec["period"], today=today)
        resolved["date_from"] = str(start_dt)
        resolved["date_to"] = str(end_dt)

    raw_status = (preset_spec.get("filters") or {}).get("status")
    if isinstance(raw_status, (list, tuple)) and len(raw_status) == 2:
        op, target = raw_status
        op_norm = str(op).strip().lower()
        if op_norm == "in" and isinstance(target, (list, tuple)):
            resolved["status"] = ", ".join(str(s) for s in target if str(s).strip())
        elif op_norm == "not in" and isinstance(target, (list, tuple)):
            excluded = {str(s).strip() for s in target if str(s).strip()}
            module = _MODULES_BY_KEY.get(module_key)
            if module:
                opts = [
                    opt["value"]
                    for opt in _status_filter_options(module)
                    if opt["value"] not in excluded
                ]
                if opts:
                    resolved["status"] = ", ".join(opts)
    elif isinstance(raw_status, str) and raw_status.strip():
        resolved["status"] = raw_status.strip()

    return resolved


def get_module_detail_spec(module_key: str) -> dict | None:
    """Return a copy of the read-only detail field specification for an active module."""
    if not get_module_definition(module_key):
        return None
    spec = DETAIL_SPECS.get(module_key)
    return deepcopy(spec) if spec else None


def _status_filter_options(module: dict) -> list[dict]:
    """Read status options dynamically from ERPNext DocType metadata."""
    import frappe

    meta = frappe.get_meta(module["doctype"])
    field = meta.get_field("status")
    raw_options = (field.options if field else "") or ""
    options = [line.strip() for line in raw_options.splitlines() if line.strip()]
    if module.get("base_filters", {}).get("docstatus") == 1:
        options = [opt for opt in options if opt not in {"Draft", "Cancelled"}]
    return [{"value": opt, "label": opt} for opt in options]


def _serialize_filters(module: dict) -> list[dict]:
    serialized = []
    for item in module["filters"]:
        entry = deepcopy(item)
        if entry.get("key") == "status" and entry.get("type") == "select":
            entry["options"] = _status_filter_options(module)
        serialized.append(entry)
    return serialized


def get_module_catalog() -> list[dict]:
    """Return metadata for branch-active modules only; omit query internals."""
    active = _active_branch_keys()
    return [
        {
            "key": module["key"],
            "label": module["label"],
            "group": module["group"],
            "icon": module["icon"],
            "doctype": module["doctype"],
            "columns": [
                {key: column[key] for key in ("key", "label", "field", "format")}
                for column in module["columns"]
            ],
            "filters": _serialize_filters(module),
            "preset_labels": [
                {"key": preset_key, "label": preset["label"]}
                for preset_key, preset in MODULE_PRESET_FILTERS.get(module["key"], {}).items()
            ],
            "cards": [
                {key: card[key] for key in ("key", "label", "format", "scope")}
                for card in module["cards"]
            ],
            "has_detail": module["key"] in DETAIL_SPECS,
        }
        for module in _MODULES
        if MODULE_BRANCH_MAP.get(module["key"]) in active
    ]
